"""OWO DROP for PC: the engine. Finds phones running OWO DROP on the same Wi-Fi, takes files they offer
(only after you say yes) and sends files to them (their person says yes too). Nothing here can be read from the Wi-Fi."""
import hashlib, hmac, http.client, ipaddress, json, os, platform, re, secrets, socket, subprocess, sys, threading, time, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from history import History

UDP, PORT = 48080, 48081
VERSION = "1.1.1"


CONF = os.path.join(os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "owo-drop-pc", "settings.json")
_conf_lock = threading.Lock()


def settings():
    try:
        with open(CONF) as f: return json.load(f)
    except (OSError, ValueError): return {}


def save_setting(k, v):
    """settings.json holds trust keys too, so only this user can read it"""
    with _conf_lock:
        s = settings(); s[k] = v
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        fd = os.open(CONF + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(s, f)
        os.replace(CONF + ".part", CONF)


def files_digest(files):
    """the exact files an offer names: a trusted phone's signature covers these, so it can't be reused for other files"""
    h = hashlib.sha256()
    for f in files: h.update(f"{f.get('name', '')}\0{int(f.get('size', -1))}\n".encode())
    return h.hexdigest()


def text_digest(text):
    return hashlib.sha256(text.encode()).hexdigest() if text else ""


def device_name():
    n = socket.gethostname().split(".")[0] or "Computer"
    return n[:40]


def downloads():
    """the folder caught files land in: the one the user picked in Settings, else Downloads › OWO DROP"""
    mine = settings().get("folder")
    if mine and os.path.isdir(mine) and os.access(mine, os.W_OK): return mine
    d = None
    if sys.platform.startswith("linux"):
        try: d = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception: d = None
    d = d or os.path.join(os.path.expanduser("~"), "Downloads")
    return os.path.join(d, "OWO DROP")


def my_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(("10.255.255.255", 1)); return s.getsockname()[0]   # no packet is sent: this just asks which address we'd use
    except Exception: return ""
    finally: s.close()


def local(ip):
    try: a = ipaddress.ip_address(ip); return a.is_private or a.is_link_local
    except ValueError: return False


def clean(name):
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", os.path.basename(str(name))).strip(" .")
    return (n or "file")[:150]


def unique(folder, name):
    base, ext = os.path.splitext(name); p = os.path.join(folder, name); i = 1
    while os.path.exists(p) or os.path.exists(p + ".part"): p = os.path.join(folder, f"{base} ({i}){ext}"); i += 1
    return p


class Core:
    def __init__(self):
        self.name, self.folder = device_name(), downloads()
        self.peers, self.offers, self.xfers, self.jobs, self.lanes = {}, {}, [], {}, {}
        self.lock = threading.Lock()
        self.ip, self.sock, self.http = "", None, None
        self.on_show = lambda: None       # the window sets this
        self.on_drop = None               # a drop finished (sent or caught): the love tracker counts it
        self.ver = 0                      # bumps on every change, so the screen redraws only when needed
        conf = settings()
        self.id = conf.get("id") or uuid.uuid4().hex
        if not conf.get("id"): save_setting("id", self.id)
        self.trusted = conf.get("trusted") or {}   # phone id -> {name, key, since}
        self.nonces = {}                  # signatures already used (no replays)
        self.auto = None                  # the last offer caught without asking, for the screen's note
        self.history = History(os.path.join(os.path.dirname(CONF), "history.json"))
        self.held = []                    # files in hand, waiting for someone on the radar to be picked
        self.wins = 0                     # whole drops (or notes) that landed: OWO's victory roll
        self.online = True                # on some network right now; without one the radar is blind
        self.share = None                 # "Drop to any device": {key, files, t}; only a browser with the key's link gets in

    def changed(self): self.ver += 1

    def won(self): self.wins += 1; self.changed()

    # ------------------------------------------------------------ hellos on the Wi-Fi
    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind(("", UDP)); self.sock = s
        self.http = ThreadingHTTPServer(("", PORT), self._handler()); self.http.daemon_threads = True
        for f in (self._listen, self._hello_loop, self.http.serve_forever): threading.Thread(target=f, daemon=True).start()

    def _me(self): return json.dumps({"owo": "drop", "v": 1, "kind": "pc", "id": self.id, "name": self.name, "port": PORT, "caps": ["text"]}).encode()

    def _hello(self, to=None):
        ip = my_ip()
        if bool(ip) != self.online: self.online = bool(ip); self.changed()
        self.ip = ip or self.ip
        targets = [to] if to else ["255.255.255.255"] + ([self.ip.rsplit(".", 1)[0] + ".255"] if self.ip else [])
        for t in targets:
            try: self.sock.sendto(self._me(), (t, UDP))
            except OSError: pass

    def _hello_loop(self):
        while True:
            self._hello()
            now = time.time()
            with self.lock:
                gone = [ip for ip, p in self.peers.items() if now - p["seen"] > 12]
                for ip in gone: del self.peers[ip]
                old = [ip for ip, j in self.jobs.items() if j["end"] and now - j["at"] > (600 if j["left"] else 60)]     # said and done: clear the line
                for ip in old: del self.jobs[ip]
            if gone or old: self.changed()
            time.sleep(3)

    def _listen(self):
        while True:
            try: data, (ip, _) = self.sock.recvfrom(2048)
            except OSError: continue
            if ip == self.ip or not local(ip): continue
            try: j = json.loads(data.decode())
            except Exception: continue
            kind = j.get("kind")   # phones, and other computers running OWO DROP for PC
            if j.get("owo") != "drop" or kind not in ("phone", "pc") or (kind == "pc" and j.get("id") == self.id): continue
            name = str(j.get("name") or ("A computer" if kind == "pc" else "A phone"))[:40]
            with self.lock:
                old = self.peers.get(ip); new = old is None or old["name"] != name
                self.peers[ip] = {"ip": ip, "name": name, "kind": kind, "id": str(j.get("id") or "")[:64], "caps": [str(c) for c in (j.get("caps") or [])][:20], "port": int(j.get("port") or PORT), "seen": time.time()}
            if new: self._hello(ip); self.changed()

    # ------------------------------------------------------------ drop to any device (a browser, no app needed)
    def share_start(self, paths):
        import mimetypes
        files = []
        for p in paths:
            try: files.append({"name": os.path.basename(p), "size": os.path.getsize(p), "path": p, "mime": mimetypes.guess_type(p)[0] or "application/octet-stream"})
            except OSError: pass
        if not files: return None
        key = (self.share or {}).get("key") or secrets.token_hex(4)     # adding files keeps the same link
        self.share = {"key": key, "files": files, "t": time.time()}
        self.changed(); return self.share_view()

    def share_stop(self): self.share = None; self.changed()

    def share_url(self): return f"http://{self.ip or '127.0.0.1'}:{PORT}/?k={self.share['key']}" if self.share else ""

    def share_view(self):
        sh = self.share
        if not sh: return None
        url = self.share_url()
        if sh.get("qr_for") != url:          # a new link (or a new Wi-Fi address): draw its code once
            try:
                import qrcode, qrcode.image.svg
                sh["qr"] = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=1).to_string(encoding="unicode")
            except Exception: sh["qr"] = ""
            sh["qr_for"] = url
        return {"url": url, "short": url.split("//", 1)[1], "qr": sh["qr"], "files": [{"name": f["name"], "size": f["size"]} for f in sh["files"]]}

    @staticmethod
    def who_is(ua, ip):
        return ("an iPhone" if "iPhone" in ua else "an iPad" if "iPad" in ua else "an Android phone" if "Android" in ua
                else "a laptop" if any(w in ua for w in ("Macintosh", "Windows", "Linux", "CrOS")) else f"a device ({ip})")

    # ------------------------------------------------------------ the inbox (phones send here)
    def _handler(core):
        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"
            def log_message(self, *a): pass
            def _send(self, code, obj):
                b = json.dumps(obj).encode()
                self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return True
            def _page(self, code, html, cookie=""):
                b = html.encode()
                self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b)))
                self.send_header("Cache-Control", "no-store")
                if cookie: self.send_header("Set-Cookie", cookie)
                self.end_headers(); self.wfile.write(b); return True
            def _browser(self):
                """the drop page and its files, for a browser that opened the full link (its key); None = not a browser request"""
                from urllib.parse import urlsplit, parse_qs
                sh, u = core.share, urlsplit(self.path)
                qk = (parse_qs(u.query).get("k") or [""])[0]
                ck = next((c.split("=", 1)[1] for c in (self.headers.get("Cookie") or "").replace(" ", "").split(";") if c.startswith("owo=")), "")
                ok = bool(sh) and sh["key"] in (qk, ck)
                p = u.path
                if p == "/":
                    if not ok:
                        msg = ("This link has ended. Ask them to drop again." if qk else "Almost! Type the whole link shown on the computer, including the bit after ?k=") if sh or qk else "Nothing being dropped here right now."
                        return self._page(403, "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='font:18px sans-serif;padding:24px;color:#14324A;background:#F4F8FB'><b>OWO DROP</b><p>" + msg + "</p>") or True
                    return self._page(200, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "browser.html"), encoding="utf-8").read(),
                                      f"owo={sh['key']}; Path=/; SameSite=Strict" if qk == sh["key"] else "")
                if not ok: return None
                files = sh["files"]
                if p == "/api/info":
                    return self._send(200, {"app": "owo-drop", "v": 1, "kind": "pc", "name": core.name, "mode": "drop",
                                            "files": [{"name": f["name"], "size": f["size"], "mime": f["mime"]} for f in files]}) or True
                if p == "/owo-drop.apk":
                    self.send_response(302); self.send_header("Location", "https://github.com/StarScientist7/owo-drop/releases/latest/download/owo-drop.apk"); self.end_headers(); return True
                if p.startswith(("/f/", "/t/")):
                    try: f = files[int(p[3:])]
                    except (ValueError, IndexError): return self._send(404, {}) or True
                    if p.startswith("/t/") and not f["mime"].startswith("image/"): return self._send(404, {}) or True   # small pictures only; others get a plain tile
                    return self._file(f, p.startswith("/f/"))
                if p == "/all.zip": return self._zip(files)
                return None
            def _file(self, f, count):
                try: size = os.path.getsize(f["path"]); fh = open(f["path"], "rb")
                except OSError: return self._send(404, {}) or True
                start, end = 0, size - 1
                m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
                if m and (m.group(1) or m.group(2)):          # carry on where a broken download stopped
                    if m.group(1): start = int(m.group(1)); end = int(m.group(2)) if m.group(2) else size - 1
                    else: start = max(0, size - int(m.group(2)))
                    end = min(end, size - 1)
                    if start > end: fh.close(); return self._send(416, {}) or True
                    self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else: self.send_response(200)
                n = end - start + 1
                self.send_header("Content-Type", f["mime"]); self.send_header("Content-Length", str(n)); self.send_header("Accept-Ranges", "bytes")
                if count:
                    from urllib.parse import quote
                    self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(f['name'])}")
                self.end_headers()
                x = core._xfer(f["name"], n, core.who_is(self.headers.get("User-Agent") or "", self.client_address[0]), False) if count else None
                try:
                    with fh:
                        fh.seek(start); left = n
                        while left > 0:
                            b = fh.read(min(256 * 1024, left))
                            if not b: break
                            self.wfile.write(b); left -= len(b)
                            if x: x["done"] = n - left; core.changed()
                    if x: x["state"] = "ok" if left == 0 else "fail"; core.changed()
                    if x and left == 0 and end == size - 1: core.history.add(f["path"], f["name"], size, x["peer"], True)     # the last piece went: the whole file is theirs
                    if x and left == 0:
                        core.won()
                        if core.on_drop: core.on_drop()
                except OSError:
                    if x: x["state"] = "fail"; core.changed()
                return True
            def _zip(self, files):
                import zipfile
                self.send_response(200); self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", 'attachment; filename="OWO DROP.zip"'); self.end_headers()
                total = sum(f["size"] for f in files)
                x = core._xfer(f"{len(files)} files (zip)", total, core.who_is(self.headers.get("User-Agent") or "", self.client_address[0]), False)
                class W:                                  # zipfile writes straight to the browser, counting as it goes
                    def __init__(s): s.n = 0
                    def write(s, b): self.wfile.write(b); s.n += len(b); x["done"] = min(total, s.n); core.changed(); return len(b)
                    def flush(s): pass
                try:
                    with zipfile.ZipFile(W(), "w", zipfile.ZIP_STORED, allowZip64=True) as z:
                        names = set()
                        for f in files:
                            nm, i = f["name"], 1
                            while nm in names: i += 1; b, e = os.path.splitext(f["name"]); nm = f"{b} ({i}){e}"
                            names.add(nm); z.write(f["path"], nm)
                    x["state"] = "ok"; x["done"] = total
                    for f in files: core.history.add(f["path"], f["name"], f["size"], x["peer"], True)
                    core.won()
                    if core.on_drop: core.on_drop()
                except OSError: x["state"] = "fail"; core.changed()
                return True
            def do_GET(self):
                if not local(self.client_address[0]): return self._send(403, {})
                if self._browser(): return
                if self.path == "/api/show" and self.client_address[0] == "127.0.0.1": core.on_show(); return self._send(200, {})   # opened a second time: bring the window up
                if self.path == "/api/info": return self._send(200, {"app": "owo-drop", "v": 1, "kind": "pc", "id": core.id, "name": core.name, "mode": "inbox"})
                if self.path.startswith("/api/offer/"):
                    o = core.offers.get(self.path.rsplit("/", 1)[1])
                    if not o or o["ip"] != self.client_address[0]: return self._send(404, {"state": "gone"})
                    r = {"state": o["state"]}
                    if o.get("trust"): r["trust"] = o.pop("trust")    # the new key goes to this phone once, in its own answer
                    return self._send(200, r)
                self._send(404, {})
            def do_POST(self):
                if not local(self.client_address[0]) or self.path != "/api/offer": return self._send(404, {})
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n < 200_000: return self._send(411, {})
                try: j = json.loads(self.rfile.read(n))
                except Exception: return self._send(400, {})
                files = [{"name": clean(f.get("name", "file")), "size": int(f.get("size", -1))} for f in (j.get("files") or [])[:2000]]
                text = str(j.get("text") or "")[:100_000]
                if not files and not text: return self._send(400, {})
                ip = self.client_address[0]
                frm = str(j.get("from") or core.peers.get(ip, {}).get("name") or "A phone")[:40]
                pid = str(j.get("id") or "")[:64]
                o = {"id": uuid.uuid4().hex[:12], "from": frm, "ip": ip, "pid": pid, "files": files, "text": text, "state": "wait", "t": time.time()}
                if core.signed(pid, j):                  # a trusted phone, and the signature is real: no question
                    o["state"] = "yes"; core.auto = {"id": o["id"], "from": frm, "n": len(files), "note": bool(text)}
                    core.trusted[pid]["name"] = frm; save_setting("trusted", core.trusted)
                core.offers[o["id"]] = o
                if text and o["state"] == "yes": core._note(o)
                core.changed()
                threading.Timer(120, lambda: o["state"] == "wait" and (o.update(state="late"), core.changed())).start()   # unanswered: the phone says "didn't answer"
                self._send(200, {"id": o["id"]})
            def do_PUT(self):
                parts = self.path.split("/")             # /up/<offer>/<n>
                o = core.offers.get(parts[2]) if len(parts) == 4 and parts[1] == "up" else None
                if not o or not local(self.client_address[0]): return self._send(404, {})
                if o["state"] != "yes": return self._send(403, {})
                try: f = o["files"][int(parts[3])]
                except (ValueError, IndexError): return self._send(404, {})
                n = int(self.headers.get("Content-Length") or -1)
                if n < 0: return self._send(411, {})
                os.makedirs(core.folder, exist_ok=True)
                path = unique(core.folder, f["name"])
                x = core._xfer(os.path.basename(path), n, o["from"], True)
                got = 0
                try:
                    with open(path + ".part", "wb") as out:
                        while got < n:
                            b = self.rfile.read(min(256 * 1024, n - got))
                            if not b: break
                            out.write(b); got += len(b); x["done"] = got; core.changed()
                except OSError: pass
                if got == n:
                    os.replace(path + ".part", path); x.update(state="ok", path=path); core.history.add(path, os.path.basename(path), n, o["from"], False); core.changed()
                    o["got"] = o.get("got", 0) + 1
                    if o["got"] == len(o["files"]):     # the whole drop landed here
                        core.won()
                        if core.on_drop: core.on_drop()
                    return self._send(200, {"ok": True})
                try: os.remove(path + ".part")
                except OSError: pass
                x["state"] = "fail"; core.changed(); self._send(500, {})
        return H

    def _xfer(self, name, size, peer, incoming):
        x = {"id": uuid.uuid4().hex[:8], "name": name, "size": size, "done": 0, "state": "go", "peer": peer, "in": incoming, "path": "", "t": time.time()}
        with self.lock: self.xfers.insert(0, x); del self.xfers[60:]
        self.changed(); return x

    def answer(self, oid, yes, trust=False):
        o = self.offers.get(oid)
        if not o or o["state"] != "wait": return
        if yes and trust and o.get("pid"):
            key = secrets.token_hex(32)
            self.trusted[o["pid"]] = {"name": o["from"], "key": key, "since": int(time.time())}
            save_setting("trusted", self.trusted)
            o["trust"] = {"pc": self.id, "key": key}
        o["state"] = "yes" if yes else "no"
        if yes and o.get("text"): self._note(o)
        self.changed()

    def _note(self, o):
        """a note landed: it goes in the list with Copy (and Open, for a link)"""
        x = self._xfer("Note", len(o["text"].encode()), o["from"], True)
        x.update(state="ok", done=x["size"], note=o["text"]); self.won()

    # ------------------------------------------------------------ trusted phones
    def signed(self, pid, j):
        """True only for a trusted phone whose offer carries a fresh, unused signature over these exact files"""
        t = self.trusted.get(pid)
        if not t: return False
        try: ts, nonce, proof = int(j.get("ts")), str(j.get("nonce"))[:64], str(j.get("proof"))
        except (TypeError, ValueError): return False
        now = time.time()
        if abs(now - ts / 1000) > 300 or len(nonce) < 16: return False
        self.nonces = {n: t0 for n, t0 in self.nonces.items() if now - t0 < 600}
        if nonce in self.nonces: return False
        text = str(j.get("text") or "")
        msg = (f"{pid}|{ts}|{nonce}|{files_digest(j.get('files') or [])}" + (f"|{text_digest(text)}" if text else "")).encode()
        good = hmac.new(t["key"].encode(), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good, proof): return False
        self.nonces[nonce] = now
        return True

    def untrust(self, pid):
        if self.trusted.pop(pid, None) is not None: save_setting("trusted", self.trusted); self.changed()

    # ------------------------------------------------------------ sending to a phone
    def hold(self, paths):
        """files in hand: the radar asks who gets them. Returns how many are really there"""
        self.held = [p for p in paths if p and os.path.isfile(p)]
        self.changed(); return len(self.held)

    def held_view(self):
        if not self.held: return None
        size = 0
        for p in self.held:
            try: size += os.path.getsize(p)
            except OSError: pass
        return {"n": len(self.held), "size": size}

    def send(self, ip, paths):
        p = self.peers.get(ip)
        paths = [q for q in paths if q and os.path.isfile(q)]
        if not p or not paths: return False
        self._start(p, self._send_job, paths); return True

    def _start(self, p, job, what):
        """one line per device: a second drop to the same device waits its turn behind the first"""
        lock = self.lanes.setdefault(p["ip"], threading.Lock())
        def go():
            with lock: job(p, what)
        threading.Thread(target=go, daemon=True).start()

    def send_text(self, ip, text):
        """a note to a phone. Phones that know notes show it with Copy; older ones get it as a little .txt file"""
        p = self.peers.get(ip); text = str(text or "").strip()[:100_000]
        if not p or not text: return
        if "text" in p.get("caps", []): return self._start(p, self._text_job, text)
        import tempfile
        d = tempfile.mkdtemp(prefix="owo-note-"); f = os.path.join(d, clean(f"Note from {self.name} {time.strftime('%Y-%m-%d %H.%M')}.txt"))
        with open(f, "w", encoding="utf-8") as out: out.write(text + "\n")
        def job(p, paths):
            try: self._send_job(p, paths, note=True)
            finally:
                try: os.remove(f); os.rmdir(d)
                except OSError: pass
        self._start(p, job, [f])

    def _ask(self, p, offer):
        """asks their person first. "yes", or a line saying why not"""
        to = p["name"]; ip = p["ip"]
        _, j = self._req(p, "POST", "/api/offer", json.dumps(offer).encode())
        oid = j["id"]; self._job(ip, f"Waiting for {to} to {'click' if p.get('kind') == 'pc' else 'tap'} yes…"); t0 = time.time()
        while True:
            for _ in range(5):
                time.sleep(0.2)
                if self.jobs[ip]["stop"]: return oid, "Stopped."
            _, s = self._req(p, "GET", f"/api/offer/{oid}")
            if s.get("state") == "yes": return oid, "yes"
            if s.get("state") == "no": return oid, f"{to} said no thanks."
            if s.get("state") != "wait" or time.time() - t0 > 180: return oid, f"{to} didn't answer."

    def _text_job(self, p, text):
        to, ip = p["name"], p["ip"]; self._job(ip, f"Asking {to}…", new=True)
        try:
            _, a = self._ask(p, {"from": self.name, "files": [], "text": text})
            if a != "yes": return self._job(ip, a, end=True)
            x = self._xfer("Note", len(text.encode()), to, False); x.update(state="ok", done=x["size"], note=text); self.won()
            self._job(ip, f"Note delivered to {to}.", end=True)
        except Exception:
            self._job(ip, f"That didn't go through. Is OWO DROP still open on {to}?", end=True)

    def _job(self, ip, text, end=False, left=(), new=False):
        """how a drop to this device is going. end = nothing more will happen; left = files that didn't make it, kept for Try again"""
        with self.lock:
            stop = False if new else self.jobs.get(ip, {}).get("stop", False)
            self.jobs[ip] = {"text": text, "end": end, "at": time.time(), "left": list(left), "stop": stop}
        self.changed()

    def stop_send(self, ip):
        with self.lock:
            j = self.jobs.get(ip)
            if j and not j["end"]: j["stop"] = True
        self.changed()

    def again(self, ip):
        """Try again: what didn't make it goes back in hand"""
        with self.lock: j = self.jobs.pop(ip, None) if self.jobs.get(ip, {}).get("end") else None
        return self.hold(j["left"]) if j else 0

    def _req(self, p, method, path, body=None, timeout=10):
        c = http.client.HTTPConnection(p["ip"], p["port"], timeout=timeout)
        c.request(method, path, body=body, headers={"Content-Type": "application/json", "User-Agent": f"OWO-DROP-PC/{VERSION} {self.name}"})
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, (json.loads(data) if data else {})

    def _send_job(self, p, paths, note=False):
        to, ip = p["name"], p["ip"]; left = [] if note else list(paths); self._job(ip, f"Asking {to}…", new=True)
        try:
            files = [{"name": os.path.basename(q), "size": os.path.getsize(q)} for q in paths]
            oid, a = self._ask(p, {"from": self.name, "files": files})
            if a != "yes": return self._job(ip, a, end=True, left=left)
            self._job(ip, f"Dropping to {to}…")
            job = self.jobs[ip]; ok = 0
            for i, q in enumerate(paths):
                if job["stop"]: break
                try: size = os.path.getsize(q)
                except OSError: continue                 # deleted or moved meanwhile: the others still go
                x = self._xfer(os.path.basename(q), size, to, False); c = None
                try:
                    c = http.client.HTTPConnection(p["ip"], p["port"], timeout=30)
                    c.putrequest("PUT", f"/up/{oid}/{i}"); c.putheader("Content-Length", str(size)); c.putheader("User-Agent", f"OWO-DROP-PC/{VERSION} {self.name}"); c.endheaders()
                    with open(q, "rb") as f:
                        while not job["stop"]:
                            b = f.read(256 * 1024)
                            if not b: break
                            c.send(b); x["done"] += len(b); self.changed()
                    if job["stop"] and x["done"] < size: raise OSError("stopped")
                    r = c.getresponse(); r.read()
                    x["state"] = "ok" if r.status == 200 else "fail"
                except (OSError, http.client.HTTPException): x["state"] = "fail"
                finally:
                    if c: c.close()
                if x["state"] == "ok":
                    ok += 1
                    if not note: left.remove(q); self.history.add(q, os.path.basename(q), size, to, True)
                self.changed()
            n = len(paths)
            if ok and self.on_drop: self.on_drop()
            if ok == n: self.won(); return self._job(ip, f"Landed! {n} {'file' if n == 1 else 'files'} dropped to {to}.", end=True)
            self._job(ip, ("Stopped. " if job["stop"] else "") + f"{ok} of {n} landed on {to}.", end=True, left=left)
        except Exception:
            self._job(ip, f"That didn't go through. Is OWO DROP still open on {to}?", end=True, left=left)

    # ------------------------------------------------------------ for the screen
    def state(self):
        now = time.time()
        with self.lock:
            peers = sorted(self.peers.values(), key=lambda p: p["name"].lower())
            xfers = [dict(x) for x in self.xfers[:30]]
        waiting = [o for o in self.offers.values() if o["state"] == "wait"]
        peers = [dict(p, trusted=p.get("id") in self.trusted) for p in peers]
        trusted = sorted(({"id": k, "name": v["name"]} for k, v in self.trusted.items()), key=lambda t: t["name"].lower())
        offer = {k: v for k, v in waiting[0].items() if k != "trust"} if waiting else None
        return {"ver": self.ver, "version": VERSION, "name": self.name, "folder": self.folder, "ip": self.ip, "peers": peers, "online": self.online, "held": self.held_view(), "wins": self.wins, "hist": {"v": self.history.v, "line": self.history.line()},
                "jobs": {ip: {"text": j["text"], "end": j["end"], "stop": j["stop"], "left": len(j["left"])} for ip, j in list(self.jobs.items())},
                "offer": offer, "xfers": xfers, "moving": any(x["state"] == "go" for x in xfers), "trusted": trusted, "auto": self.auto,
                "share": self.share_view()}

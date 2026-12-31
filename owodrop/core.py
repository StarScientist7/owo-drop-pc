"""OWO DROP for PC: the engine. Finds phones running OWO DROP on the same Wi-Fi, takes files they offer
(only after you say yes) and sends files to them (their person says yes too). Nothing here can be read from the Wi-Fi."""
import math, hashlib, hmac, http.client, ipaddress, json, os, platform, re, secrets, socket, subprocess, sys, threading, time, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from history import History
import road

LANES, PIECE = 3, 8 << 20          # files on the way at once, and the size big ones are cut into. Only with a DROP that says it can
HOP_MIN = 50 << 20                 # smaller drops land sooner than two changes of Wi-Fi take. A phone catches slower than it sends on its own network
                                   # (3 against 15 MB/s on a TECNO, 2026-12-31: one radio, two networks), so a phone offers it from 20 MB

UDP, PORT = 48080, 48081
VERSION = "1.2.1"
SILENT = 30                           # seconds without a single byte before a phone that is sending counts as gone


CONF = os.path.join(os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "owo-drop-pc", "settings.json")
_conf_lock = threading.Lock()


def _patient(job):
    """Windows refuses a file that another part of DROP (or an antivirus) has open right now: a moment later it's free"""
    for i in range(80):
        try: return job()
        except PermissionError:
            if not sys.platform.startswith("win") or i == 79: raise
            time.sleep(.025)


def _read():
    try:
        with _patient(lambda: open(CONF)) as f: return json.load(f)
    except (FileNotFoundError, ValueError): return {}


def settings():
    try: return _read()
    except OSError: return {}


def save_setting(k, v):
    """settings.json holds trust keys too, so only this user can read it"""
    with _conf_lock:
        s = _read(); s[k] = v               # can't be read = stop here, never save over everything else
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        fd = os.open(CONF + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(s, f)
        _patient(lambda: os.replace(CONF + ".part", CONF))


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


class Pace:
    """how fast files move, and when they will all be there (the phone's Meter.kt says it in the same words)"""
    def __init__(self): self.seen, self.sum, self.log, self.t0, self.calm, self.at, self.last = {}, 0, [], None, 0.0, 0, 0

    def look(self, xfers, behind, now):
        """behind = bytes waiting their turn after the files on the way. Gives (bytes a second, the time left in words)"""
        step = sum(max(0, x["done"] - self.seen.get(x["id"], 0)) for x in xfers); self.seen = {x["id"]: x["done"] for x in xfers}
        go = [x for x in xfers if x["state"] == "go"]
        if not go: self.sum, self.log, self.t0, self.calm = 0, [], None, 0.0; return 0, ""
        if self.t0 is None: self.t0 = self.last = self.at = now; step = 0
        self.sum += step
        if step: self.last = now
        self.log = [p for p in self.log if now - p[0] <= 2.5][-60:] + [(now, self.sum)]
        t, b = self.log[0]; live = (self.sum - b) / (now - t) if now - t >= .3 else 0
        if live: self.calm = self.calm + (live - self.calm) * (1 - math.exp((self.at - now) / 6)) if self.calm else live; self.at = now
        if now - self.t0 < 3: return live, ""
        if now - self.last > 5: return live, "Not moving…"
        return live, words((sum(max(0, x["size"] - x["done"]) for x in go) + behind) / self.calm) if self.calm >= 512 else ""


def words(s):
    s -= .5      # 30.01 s is 30 s, not 35
    m = math.ceil(s / 60)
    if s < 5: return "Almost there"
    if s <= 55: return f"{math.ceil(s / 5) * 5} s left"
    if m < 60: return f"{m} min left"
    return f"{m // 60} h{f' {m % 60} min' if m % 60 else ''} left" if m < 1440 else "Over a day left"


class Core:
    def __init__(self):
        self.pace, self.trip = Pace(), time.time()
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
        self.way_back = conf.get("hop_back") or ""      # the Wi-Fi to return to after the fast lane
        self.fast = conf.get("hop")       # the fast lane: None = ask, True, False = never
        self.hop = ""                     # "", joining, on, back
        self.hop_ask = None               # the first time, the person is asked: {"to": name, "yes": None}
        self.lines = {}                   # drops on their way out, by address: what is picked meanwhile joins the queue
        self.sinks = {}                   # files being put together from pieces: (offer, n) -> sink
        self.landing = {}                 # connections with a file coming in right now -> that file, open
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
        if self.way_back: threading.Thread(target=self._hop_home, daemon=True).start()      # closed in the middle of a fast lane last time

    # ------------------------------------------------------------ the fast lane (road.py)
    def _keep_way(self, old): self.way_back = old; save_setting("hop_back", old)
    def _hop_home(self):
        if self.way_back:
            self.hop = "back"; self.changed(); road.back(self.way_back, self._keep_way)
            with self.lock:
                self.peers.pop(road.PHONE, None)
                for p in self.peers.values(): p["seen"] = time.time()      # nobody was heard meanwhile: everyone gets a fresh 12 s
            self._hello()
        self.hop = ""; self.changed()
    def _hop_to(self, net):
        """onto the phone's own Wi-Fi. True = there, and the phone has heard from us"""
        self.hop = "joining"; self.changed()
        if not road.join(str(net.get("ssid") or ""), str(net.get("pass") or ""), self._keep_way): self.hop = ""; self.changed(); return False
        self.hop = "on"; self.changed()
        for _ in range(12):
            self._hello(road.PHONE)
            try: socket.create_connection((road.PHONE, PORT), 1).close(); return True
            except OSError: time.sleep(0.5)
        self._hop_home(); return False
    def _hop_in(self, o, net):
        """a phone is sending: go and get it there. Home when all of it landed, or nothing came for 20 s"""
        if not self._hop_to(net): return
        n, quiet = -1, time.time()
        while o["state"] == "yes" and o.get("got", 0) < len(o["files"]) and time.time() - quiet < 20:
            m = sum(x["done"] for x in self.xfers if x["in"]) + o.get("got", 0)
            if m != n: n, quiet = m, time.time()
            time.sleep(0.5)
        time.sleep(1); self._hop_home()              # a second for the last "got it" to reach the phone
    def _may_hop(self, to):
        """is it worth it here, and is this person fine with it? Asked once, then remembered (Settings can change it)"""
        if self.fast is False or self.hop or not road.look(): return False
        if self.fast: return True
        a = self.hop_ask = {"to": to, "yes": None}; self.changed(); t = time.time()
        while a["yes"] is None and time.time() - t < 60: time.sleep(0.2)
        self.hop_ask = None; self.changed(); return bool(a["yes"])
    def hop_set(self, v): self.fast = v; save_setting("hop", v); self.changed()
    def hop_answer(self, yes): self.hop_set(bool(yes)); (self.hop_ask or {}).update(yes=bool(yes)); self.changed()

    def hang_up(self):
        """the window closed: cut off whatever is still coming in, so each file clears its own .part away"""
        for k in list(self.landing):
            try: k.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        t = time.time()
        while self.landing and time.time() - t < 0.5: time.sleep(0.05)
        for out in list(self.landing.values()):                         # Windows: the cut wakes nobody, and an open file can't be removed
            try: out.close(); os.remove(out.name)
            except (OSError, AttributeError): pass
        for k in list(self.sinks): self._drop_sink(k)
        if self.way_back: road.back(self.way_back, self._keep_way)      # never leave them on a phone's Wi-Fi

    def _me(self): return json.dumps({"owo": "drop", "v": 1, "kind": "pc", "id": self.id, "name": self.name, "port": PORT, "caps": ["text", "more", "hop"] if sys.platform.startswith("linux") else ["text", "more"]}).encode()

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
                gone = [] if self.hop else [ip for ip, p in self.peers.items() if now - p["seen"] > 12]      # on the fast lane the home Wi-Fi is out of earshot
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
            if ip == road.PHONE:      # the fast lane: it is the phone we know, at its other address. It keeps its place on the radar
                known = next((p for p in list(self.peers.values()) if p["ip"] != ip and p["id"] and p["id"] == j.get("id")), None)
                if known: known["seen"] = time.time(); continue
            with self.lock:
                old = self.peers.get(ip); new = old is None or old["name"] != name
                self.peers[ip] = {"ip": ip, "name": name, "kind": kind, "id": str(j.get("id") or "")[:64], "caps": [str(c) for c in (j.get("caps") or [])][:20], "port": int(j.get("port") or PORT), "seen": time.time()}
            if new or kind == "phone": self._hello(ip)      # straight back, every time: a phone that was just reopened must not wait for the next round (computers only once, or two would never stop)
            if new: self.changed()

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
                    if o["state"] == "yes" and o.get("hopok"): r["hop"] = True       # "open your network, I'm coming"
                    if o.get("trust"): r["trust"] = o.pop("trust")    # the new key goes to this phone once, in its own answer
                    return self._send(200, r)
                self._send(404, {})
            def do_POST(self):
                hop = core.offers.get(self.path[9:]) if self.path.startswith("/api/hop/") else None
                m = re.fullmatch(r"/api/offer/(\w{12})/more", self.path); grow = m and core.offers.get(m[1])
                if not local(self.client_address[0]) or self.path != "/api/offer" and not hop and not grow: return self._send(404, {})
                n = int(self.headers.get("Content-Length") or 0)
                if grow:
                    if not 0 < n <= 200_000: return self._send(411, {})
                    try: new = [{"name": clean(f.get("name", "file")), "size": int(f.get("size") or -1)} for f in json.loads(self.rfile.read(n))["files"][:2000]]
                    except Exception: return self._send(400, {})
                    first = core._more(grow, new)
                    return self._send(200, {"first": first}) if first is not None else self._send(410, {})
                if hop:
                    if hop["ip"] != self.client_address[0] or hop["state"] != "yes" or not hop.pop("hopok", None) or not 0 < n < 1000: return self._send(403, {})
                    try: net = json.loads(self.rfile.read(n))
                    except Exception: return self._send(400, {})
                    if not isinstance(net, dict) or not road.good(net.get("ssid"), net.get("pass")): return self._send(400, {})
                    self._send(200, {}); threading.Thread(target=core._hop_in, args=(hop, net), daemon=True).start(); return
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
                o["hop"] = bool(j.get("hop")) and core.fast is not False and not core.hop and bool(files) and bool(road.look())      # the question shows a tick for it
                if core.signed(pid, j):                  # a trusted phone, and the signature is real: no question
                    o["hopok"] = o["hop"] and core.fast is True
                    o["at"] = time.time(); o["state"] = "yes"; core.auto = {"id": o["id"], "from": frm, "n": len(files), "note": bool(text)}
                    core.trusted[pid]["name"] = frm; save_setting("trusted", core.trusted)
                core.offers[o["id"]] = o
                if text and o["state"] == "yes": core._note(o)
                core.changed()
                threading.Timer(120, lambda: o["state"] == "wait" and (o.update(state="late"), core.changed())).start()   # unanswered: the phone says "didn't answer"
                self._send(200, {"id": o["id"], "lanes": LANES, "more": True})
            def do_DELETE(self):                         # the sender gave up on this one
                parts = self.path.split("/"); o = core.offers.get(parts[2]) if len(parts) == 4 and parts[1] == "up" else None
                if o and local(self.client_address[0]) and parts[3].isdigit(): core._drop_sink((o["id"], int(parts[3])))
                self._send(200, {})
            def _piece(self, o, i, f, n, spec):
                """one piece of a big file, "where it starts/size of the whole": three of them come at once"""
                m = re.fullmatch(r"(\d{1,15})/(\d{1,15})", spec); a, size = (int(m[1]), int(m[2])) if m else (0, 0)
                if not m or n < 1 or a + n > size or size != f["size"]: self.close_connection = True; return self._send(400, {})
                try: s = core._sink(o, i, f, size)
                except OSError: s = None
                if not s: self.close_connection = True; return self._send(410, {})
                got = 0; self.connection.settimeout(SILENT); core.landing[self.connection] = None
                try:
                    with open(s["path"] + ".part", "r+b") as out:
                        core.landing[self.connection] = out
                        out.seek(a)
                        while got < n and not s["over"]:
                            b = self.rfile.read(min(256 * 1024, n - got))
                            if not b: break
                            out.write(b); got += len(b); s["t"] = time.time()
                            with core.lock: s["x"]["done"] += len(b)
                            core.changed()
                except (OSError, ValueError): pass      # ValueError: the window closed and took the file away
                finally: core.landing.pop(self.connection, None)
                if got < n or s["over"] or not core._piece_in(s, a, n):
                    with core.lock: s["x"]["done"] -= got          # it comes again, whole
                    self.close_connection = True
                    try: return self._send(500, {})
                    except OSError: return
                self._send(200, {"ok": True})
            def do_PUT(self):
                parts = self.path.split("/")             # /up/<offer>/<n>
                o = core.offers.get(parts[2]) if len(parts) == 4 and parts[1] == "up" else None
                if not o or not local(self.client_address[0]): return self._send(404, {})
                if o["state"] != "yes": return self._send(403, {})
                try: f = o["files"][int(parts[3])]
                except (ValueError, IndexError): return self._send(404, {})
                n = int(self.headers.get("Content-Length") or -1)
                if n < 0: return self._send(411, {})
                o.setdefault("begun", set()).add(int(parts[3])); o["at"] = time.time()
                if self.headers.get("X-OWO-Keep"): self.protocol_version = "HTTP/1.1"; self.close_connection = False      # the next file comes down the same line
                if self.headers.get("X-OWO-Piece"): return self._piece(o, int(parts[3]), f, n, self.headers["X-OWO-Piece"])
                os.makedirs(core.folder, exist_ok=True)
                path = unique(core.folder, f["name"])
                x = core._xfer(os.path.basename(path), n, o["from"], True)
                got = 0
                self.connection.settimeout(SILENT); core.landing[self.connection] = None
                try:
                    with open(path + ".part", "wb") as out:
                        core.landing[self.connection] = out
                        while got < n:
                            b = self.rfile.read(min(256 * 1024, n - got))
                            if not b: break
                            out.write(b); got += len(b); x["done"] = got; core.changed()
                except (OSError, ValueError): pass      # ValueError: the window closed and took the file away
                if got == n:
                    os.replace(path + ".part", path); core.landing.pop(self.connection, None); x.update(state="ok", path=path); core.history.add(path, os.path.basename(path), n, o["from"], False); core.changed()
                    core._whole(o)
                    return self._send(200, {"ok": True})
                try: os.remove(path + ".part")
                except OSError: pass
                core.landing.pop(self.connection, None); self.close_connection = True
                x["state"] = "fail"; core.changed()
                try: self._send(500, {})
                except OSError: pass                    # that phone is gone, nobody to tell
        return H

    # ------------------------------------------------------------ a big file, put together from its pieces
    def _sink(self, o, i, f, size):
        k = (o["id"], i)
        with self.lock:
            s = self.sinks.get(k)
            if s: return None if s["over"] else s
            if i in o.setdefault("ended", set()): return None
            os.makedirs(self.folder, exist_ok=True); path = unique(self.folder, f["name"])
            open(path + ".part", "wb").close()
            s = self.sinks[k] = {"k": k, "o": o, "path": path, "size": size, "in": {}, "t": time.time(), "over": False}
            s["x"] = {"id": uuid.uuid4().hex[:8], "name": os.path.basename(path), "size": size, "done": 0, "state": "go", "peer": o["from"], "in": True, "path": "", "src": "", "t": time.time()}
            self.xfers.insert(0, s["x"]); del self.xfers[60:]
        def watch():                                     # the phone left without a word
            while not s["over"]:
                if time.time() - s["t"] > SILENT: self._drop_sink(k)
                time.sleep(1)
        threading.Thread(target=watch, daemon=True).start(); self.changed(); return s

    def _piece_in(self, s, a, n):
        """True = kept. The last one makes the file whole"""
        with self.lock:
            if s["over"]: return False
            if a in s["in"]: s["x"]["done"] -= n         # came twice (its "got it" was lost on the way)
            s["in"][a] = n
            if sum(s["in"].values()) < s["size"]: return True
            s["over"] = True; self.sinks.pop(s["k"], None); o = s["o"]; o["ended"].add(s["k"][1])
        x, path = s["x"], s["path"]; os.replace(path + ".part", path); x.update(state="ok", done=s["size"], path=path)
        self.history.add(path, os.path.basename(path), s["size"], o["from"], False); self._whole(o); self.changed(); return True

    def _drop_sink(self, k):
        with self.lock:
            s = self.sinks.pop(k, None)
            if not s or s["over"]: return
            s["over"] = True; s["o"]["ended"].add(k[1])
        s["x"]["state"] = "fail"
        try: os.remove(s["path"] + ".part")
        except OSError: pass                             # Windows: a piece still holds it open. Tried again in a moment
        if os.path.exists(s["path"] + ".part"): threading.Timer(2, lambda: os.path.exists(s["path"] + ".part") and os.remove(s["path"] + ".part")).start()
        self.changed()

    def _more(self, o, new):
        """their person picked more while the drop flies: same drop, same yes. Only while it really is flying. The number of the first new file, or None"""
        with self.lock:
            if o["state"] != "yes" or o["text"] or not new or len(o["files"]) + len(new) > 5000: return None
            if time.time() - o.get("at", 0) > (60 if o.get("got", 0) < len(o["files"]) else 5): return None
            first = len(o["files"]); o["files"] += new; o["at"] = time.time()
        self.changed(); return first

    def _whole(self, o):
        """one more file of this drop is in; was it the last?"""
        with self.lock: o["at"] = time.time(); o["got"] = o.get("got", 0) + 1; last = o["got"] == len(o["files"])
        if last:
            self.won()
            if self.on_drop: self.on_drop()

    def _xfer(self, name, size, peer, incoming, src=""):
        x = {"id": uuid.uuid4().hex[:8], "name": name, "size": size, "done": 0, "state": "go", "peer": peer, "in": incoming, "path": "", "src": src, "t": time.time()}
        with self.lock: self.xfers.insert(0, x); del self.xfers[60:]
        self.changed(); return x

    def answer(self, oid, yes, trust=False, hop=False):
        o = self.offers.get(oid)
        if not o or o["state"] != "wait": return
        if yes and trust and o.get("pid"):
            key = secrets.token_hex(32)
            self.trusted[o["pid"]] = {"name": o["from"], "key": key, "since": int(time.time())}
            save_setting("trusted", self.trusted)
            o["trust"] = {"pc": self.id, "key": key}
        if yes and o.get("hop"): o["hopok"] = bool(hop); self.hop_set(True if hop else None)      # ticked: next time the tick is there already
        o["at"] = time.time(); o["state"] = "yes" if yes else "no"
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
        with self.lock:
            q = self.lines.get(ip); joined = bool(q and q["open"] and not self.jobs.get(ip, {}).get("stop"))
            if joined: q["more"].append([{"path": x, "name": os.path.basename(x), "size": os.path.getsize(x)} for x in paths])
        if joined: self.changed(); threading.Thread(target=self._grow, args=(q,), daemon=True).start(); return True
        self._start(p, self._send_job, paths); return True

    def _grow(self, q):
        """what was picked while a drop flies joins it: no second question. If their DROP can't do that (older), or it is just over, it stays in q["more"] and goes next"""
        with q["busy"]:
            while q["ready"] and q["more"]:
                fs = q["more"][0]
                try: st, j = self._req(q["p"], "POST", f"/api/offer/{q['oid']}/more", json.dumps({"files": [{"name": f["name"], "size": f["size"]} for f in fs]}).encode())
                except Exception: st, j = 0, {}
                if st != 200 or not isinstance(j.get("first"), int): q["ready"] = False; return
                with self.lock: q["next"].append((j["first"], fs)); q["more"].pop(0)
                self.changed()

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

    def _ask(self, p, offer, said=None):
        """asks their person first. "yes", or a line saying why not"""
        to = p["name"]; ip = p["ip"]
        _, j = self._req(p, "POST", "/api/offer", json.dumps(offer).encode())
        oid = j["id"]; (said if said is not None else {}).update(j); self._job(ip, f"Waiting for {to} to {'click' if p.get('kind') == 'pc' else 'tap'} yes…"); t0 = time.time()
        while True:
            for _ in range(5):
                time.sleep(0.2)
                if self.jobs[ip]["stop"]: return oid, "Stopped."
            _, s = self._req(p, "GET", f"/api/offer/{oid}")
            if s.get("state") == "yes": (said if said is not None else {}).update(s); return oid, "yes"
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
        to, ip = p["name"], p["ip"]; home = p; left = [] if note else list(paths); self._job(ip, f"Asking {to}…", new=True); said = {}
        q = {"p": p, "oid": "", "open": not note, "ready": False, "more": [], "next": [], "busy": threading.Lock()}
        with self.lock: self.lines[ip] = q
        try:
            files = [{"name": os.path.basename(f), "size": os.path.getsize(f)} for f in paths]
            hop = not note and sum(f["size"] for f in files) >= HOP_MIN and "hop" in p.get("caps", []) and self._may_hop(to)
            if hop: self._job(ip, f"Asking {to}…")
            oid, a = self._ask(p, {"from": self.name, "files": files, **({"hop": True} if hop else {})}, said)
            if a != "yes": return self._job(ip, a, end=True, left=left)
            if hop and isinstance(said.get("hop"), dict):
                self._job(ip, f"Taking the fast lane to {to}…")
                if self._hop_to(said["hop"]): p = dict(p, ip=road.PHONE)
                else:                                    # no luck: the Wi-Fi we both know, once we're back on it
                    for _ in range(20):
                        try: socket.create_connection((p["ip"], p["port"]), 2).close(); break
                        except OSError: time.sleep(1)
            self._job(ip, f"Dropping to {to}…")
            job = self.jobs[ip]; lanes = max(1, min(LANES, int(said.get("lanes") or 1))); q.update(p=p, oid=oid, ready=bool(said.get("more")))
            first, ok, n = 0, 0, 0
            while True:
                n += len(paths); ok += self._send_files(p, oid, paths, first, job, to, note, left, lanes)
                self._grow(q)
                with self.lock:
                    if job["stop"] or not q["next"] and not (q["more"] and q["ready"]): q["open"] = False; break
                    if not q["next"]: paths = []; continue
                    first, fs = q["next"].pop(0)
                paths = [f["path"] for f in fs]; left += paths
            for _, fs in q["next"]: n += len(fs); left += [f["path"] for f in fs]       # stopped before their turn
            if ok and self.on_drop: self.on_drop()
            if ok == n: self.won(); return self._job(ip, f"Landed! {n} {'file' if n == 1 else 'files'} dropped to {to}.", end=True)
            self._job(ip, ("Stopped. " if job["stop"] else "") + f"{ok} of {n} landed on {to}.", end=True, left=left)
        except Exception:
            self._job(ip, f"That didn't go through. Is OWO DROP still open on {to}?", end=True, left=left)
        finally:
            with self.lock:
                q["open"] = False; wait = [f["path"] for fs in q["more"] for f in fs]; j = self.jobs[ip]
                # an older DROP can't take them into the same drop: they go right after it, with a question of their own. Stopped or refused: they stay for Try again
                again = bool(wait) and said.get("state") == "yes" and not j["stop"] and "didn't go" not in j["text"]
                if wait and not again: j["left"] = j["left"] + wait
            if p["ip"] == road.PHONE: self._hop_home()
            if again: self._start(home, self._send_job, wait)
            self.changed()

    def _send_files(self, p, oid, paths, first, job, to, note, left, lanes):
        """the files themselves; how many landed. One at a time to an older DROP, three at once (big ones in pieces) to one that says it can"""
        import queue
        todo, need, xs, bad, ok = queue.Queue(), {}, {}, set(), []
        for i, q in enumerate(paths, first):
            try: size = os.path.getsize(q)
            except OSError: continue                     # deleted or moved meanwhile: the others still go
            cut = lanes > 1 and size > 2 * PIECE
            ps = [(a, min(PIECE, size - a)) for a in range(0, size, PIECE)] if cut else [(0, size)]; need[i] = len(ps)
            for a, n in ps: todo.put((i, q, size, a, n, cut))
        rest = [sum(os.path.getsize(paths[i - first]) for i in need)]; job["behind"] = rest[0]; job["todo"] = len(need)

        def put(c, i, q, size, a, n, cut, x):
            """one file or piece down line c. Whether it landed"""
            sent = 0
            try:
                c.putrequest("PUT", f"/up/{oid}/{i}"); c.putheader("Content-Length", str(n)); c.putheader("User-Agent", f"OWO-DROP-PC/{VERSION} {self.name}")
                if lanes > 1: c.putheader("X-OWO-Keep", "1")
                if cut: c.putheader("X-OWO-Piece", f"{a}/{size}")
                c.endheaders()
                with open(q, "rb") as f:
                    f.seek(a)
                    while sent < n and not job["stop"]:
                        b = f.read(min(256 * 1024, n - sent))
                        if not b: raise OSError("shorter than it was")
                        c.send(b); sent += len(b)
                        with self.lock: x["done"] += len(b)
                        self.changed()
                if sent < n: raise OSError("stopped")
                r = c.getresponse(); r.read()
                if r.will_close: c.close()
                if r.status == 200: return True
                raise OSError(r.status)
            except (OSError, http.client.HTTPException):
                c.close()
                with self.lock: x["done"] -= sent
                return False

        def lane():
            c = http.client.HTTPConnection(p["ip"], p["port"], timeout=30)
            while not job["stop"]:
                try: i, q, size, a, n, cut = todo.get_nowait()
                except queue.Empty: break
                if i in bad: continue
                with self.lock:
                    new = i not in xs
                    if new: xs[i] = None; rest[0] -= size; job["behind"] = rest[0]
                if new: xs[i] = self._xfer(os.path.basename(q), size, to, False, q)
                while xs[i] is None: time.sleep(0.01)      # another lane is just writing its line
                x = xs[i]; good = False
                for t in range(3 if lanes > 1 else 1):   # a blip costs one piece, not the whole file
                    if t: time.sleep(t)
                    if job["stop"] or i in bad: break
                    good = put(c, i, q, size, a, n, cut, x)
                    if good: break
                with self.lock: need[i] -= good; whole = need[i] == 0
                if not good:
                    with self.lock: first = i not in bad; bad.add(i); job["todo"] -= first
                    x["state"] = "fail"
                    if cut and first:
                        try: self._req(p, "DELETE", f"/up/{oid}/{i}", timeout=3)
                        except Exception: pass
                elif whole:
                    with self.lock: x["state"] = "ok"; ok.append(i); job["todo"] -= 1
                    if not note: left.remove(q); self.history.add(q, os.path.basename(q), size, to, True)
                self.changed()
            c.close()
        T = [threading.Thread(target=lane, daemon=True) for _ in range(lanes)]; [t.start() for t in T]; [t.join() for t in T]
        for x in xs.values():
            if x and x["state"] == "go": x["state"] = "fail"       # stopped between two pieces
        job["behind"] = job["todo"] = 0; self.changed(); return len(ok)

    # ------------------------------------------------------------ for the screen
    def state(self):
        now = time.time()
        with self.lock:
            peers = sorted(self.peers.values(), key=lambda p: p["name"].lower())
            xfers = [dict(x) for x in self.xfers[:30]]
            going = {(x["peer"], x["in"]) for x in self.xfers if x["state"] == "go"}
            behind = sum(j.get("behind", 0) for ip, j in self.jobs.items() if not j["end"]) + sum(f["size"] for q in self.lines.values() if q["open"] for fs in q["more"] + [x[1] for x in q["next"]] for f in fs) + sum(
                max(0, f["size"]) for o in self.offers.values() if o["state"] == "yes" and (o["from"], True) in going for i, f in enumerate(o["files"]) if i not in o.get("begun", ()))
            on = [x for x in self.xfers if x["state"] == "go"]; done = sum(x["done"] for x in on) + sum(x["size"] for x in self.xfers if x["state"] == "ok" and on and (x["peer"], x["in"]) in going and x["t"] >= self.trip)
            if not on: self.trip = time.time()
            todo = sum(max(0, x["size"] - x["done"]) for x in on) + behind; part = done / (done + todo) if on and done + todo else 0      # how much of the whole trip is behind them
            speed, left = self.pace.look(self.xfers, behind, time.monotonic())
        waiting = [o for o in self.offers.values() if o["state"] == "wait"]
        peers = [dict(p, trusted=p.get("id") in self.trusted) for p in peers]
        trusted = sorted(({"id": k, "name": v["name"]} for k, v in self.trusted.items()), key=lambda t: t["name"].lower())
        offer = {k: v for k, v in waiting[0].items() if k != "trust"} if waiting else None
        return {"ver": self.ver, "version": VERSION, "name": self.name, "folder": self.folder, "ip": self.ip, "peers": peers, "online": self.online or bool(self.hop), "held": self.held_view(), "wins": self.wins, "hist": {"v": self.history.v, "line": self.history.line()},
                "jobs": {ip: {"text": j["text"], "end": j["end"], "stop": j["stop"], "left": len(j["left"]), "next": (nx := sum(len(fs) for fs in q["more"] + [x[1] for x in q["next"]]) if (q := self.lines.get(ip)) and q["open"] else 0), "wait": j.get("todo", 0) + nx} for ip, j in list(self.jobs.items())},
                "offer": offer, "xfers": xfers, "moving": bool(going), "speed": speed, "left": left, "part": part, "hop": self.hop, "hopAsk": self.hop_ask and self.hop_ask["to"], "fast": self.fast, "canHop": sys.platform.startswith("linux"), "trusted": trusted, "auto": self.auto,
                "share": self.share_view()}

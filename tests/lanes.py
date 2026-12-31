"""Checks the fast ways: three files at once, big files in pieces, and the fast lane (with a pretend nmcli: the real Wi-Fi is never touched).
python3 tests/lanes.py   (OWO DROP itself must be closed: it uses the same ports)"""
import hashlib, http.client, json, os, shutil, sys, tempfile, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__)); W = tempfile.mkdtemp(prefix="drop-lanes-")
os.environ.update(HOME=W, APPDATA=W + "/conf", XDG_CONFIG_HOME=W + "/conf", XDG_CACHE_HOME=W + "/cache", OWO_LOVE_OFF="1", FAKE=W + "/nm")
# a pretend NetworkManager: remembers what it was told. A file "nm-refuse" = the phone's network can't be joined
os.makedirs(W + "/bin"); open(W + "/bin/nmcli", "w").write('''#!/bin/sh
echo "$*" >> "$FAKE.log"
case "$*" in
  *"DEVICE,TYPE,STATE dev"*) echo "wlan9:wifi:connected"; echo "lo:loopback:unmanaged";;
  *5GHZ*) echo "WIFI-PROPERTIES.5GHZ:yes";;
  *IN-USE*) echo "*:$(cat $FAKE.freq 2>/dev/null || echo 2422) MHz:Home\\\\:1";;
  *"con show --active"*) echo "old-uuid:802-11-wireless:wlan9";;
  *"con up id"*) [ -e "$FAKE-refuse" ] && exit 4;;
esac
exit 0
'''); os.chmod(W + "/bin/nmcli", 0o755); os.environ["PATH"] = W + "/bin:" + os.environ["PATH"]
sys.path[:0] = [os.path.join(HERE, "..", "owodrop"), HERE]
import core as C, road
from pretend_phone import Phone
road.PHONE = "127.0.0.1"; C.SILENT = 3; C.HOP_MIN = 20 << 20
os.makedirs(W + "/land"); C.save_setting("folder", W + "/land"); c = C.Core(); c.start(); bad = 0
def ok(what, v, more=""):
    global bad; bad += not v; print("PASS" if v else "FAIL", what, more if not v else "", flush=True)
def until(f, s=20):
    t = time.time()
    while time.time() - t < s:
        if f(): return True
        time.sleep(0.03)
    return False
def mk(n, size): p = f"{W}/{n}"; open(p, "wb").write(os.urandom(size)); return p
sha = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: c.jobs.get(p.ip, {}); nm = lambda: open(W + "/nm.log").read() if os.path.exists(W + "/nm.log") else ""

class Fast(Phone):
    """a pretend 1.6.0: keeps lines open, takes pieces. trip = {file: how many pieces break halfway}"""
    def __init__(s, n, name, trip=(), slow=0, **k):
        super().__init__(n, name, **k); s.srv.shutdown(); s.srv.server_close(); s.trip, s.now, s.most, s.lines, s.parts, s.quit, s.net, s.grew = dict(trip), 0, 0, set(), {}, [], None, 0; L = threading.Lock()
        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def j(self, code, o): b = json.dumps(o).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_POST(self):
                o = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path.endswith("/more"):
                    f = s.offers[self.path.split("/")[3]]["files"]; n = len(f); f += o["files"]; s.grew += 1; return self.j(200, {"first": n})
                i = str(len(s.offers)); s.offers[i] = o; self.j(200, {"id": i, "lanes": 3, "more": True})
            def do_GET(self): self.j(200, {"state": "yes", **({"hop": s.net} if s.net else {})})
            def do_DELETE(self): s.quit.append(self.path); self.j(200, {})
            def do_PUT(self):
                _, _, oid, k = self.path.split("/"); f = s.offers[oid]["files"][int(k)]; n = int(self.headers["Content-Length"]); a, size = map(int, (self.headers.get("X-OWO-Piece") or f"0/{n}").split("/"))
                with L: s.now += 1; s.most = max(s.most, s.now); s.lines.add(self.client_address); t = s.trip.get(f["name"], 0); s.trip[f["name"]] = t - 1
                try:
                    b = self.rfile.read(n // 2 if t > 0 else n); time.sleep(slow)
                    if t > 0 or len(b) < n: self.close_connection = True; self.connection.close(); return
                    with L: s.parts.setdefault(f["name"], {})[a] = b
                    self.j(200, {})
                finally:
                    with L: s.now -= 1
        s.srv = ThreadingHTTPServer((s.ip, s.port), H); threading.Thread(target=s.srv.serve_forever, daemon=True).start()
    def whole(s, n): d = s.parts.get(n, {}); return b"".join(d[a] for a in sorted(d))

A = Fast(2, "Bright", slow=.02); T = Fast(3, "Trips", {"big.bin": 2, "s1.jpg": 1}); D = Fast(4, "Dead", {"big.bin": 99}); S = Fast(5, "Slow", slow=.3); O = Phone(6, "Older")
until(lambda: len(c.peers) == 5)
small = [mk(f"s{i}.jpg", 90_000 + i) for i in range(12)]; big = mk("big.bin", 40_000_123); alls = small + [big]; same = lambda P, l=alls: all(P.whole(os.path.basename(p)) == open(p, "rb").read() for p in l)
c.send(A.ip, alls); ok("13 files, all landed", until(lambda: J(A).get("end")) and J(A)["text"].startswith("Landed! 13"), J(A)); ok("every byte right", same(A)); ok("three at once", A.most == 3, A.most)
ok("lines stay open: 3 for 17 sends", len(A.lines) == 3, len(A.lines)); ok("the big one came in 5 pieces", len(A.parts["big.bin"]) == 5); ok("one line per file on screen, all whole", len(c.xfers) == 13 and all(x["done"] == x["size"] and x["state"] == "ok" for x in c.xfers)); ok("one cheer", c.wins == 1)
c.xfers.clear(); c.send(T.ip, alls); ok("broken pieces are sent again", until(lambda: J(T).get("end"), 30) and J(T)["text"].startswith("Landed! 13") and same(T), J(T)); ok("and counted once", all(x["done"] == x["size"] for x in c.xfers), [(x["name"], x["done"], x["size"]) for x in c.xfers if x["done"] != x["size"]])
c.xfers.clear(); c.send(D.ip, alls); ok("a file that never makes it: 12 of 13, kept for Try again", until(lambda: J(D).get("end"), 40) and J(D)["text"] == "12 of 13 landed on Dead." and J(D)["left"] == [big], J(D)); ok("the phone is told to let go of it", D.quit == ["/up/0/12"], D.quit)
c.send(S.ip, alls); until(lambda: J(S).get("text", "").startswith("Dropping") and S.parts); t = time.time(); c.stop_send(S.ip); ok("Stop ends all three", until(lambda: J(S).get("end"), 3) and J(S)["text"].startswith("Stopped."), J(S)); ok("nothing left hanging on screen", all(x["state"] != "go" for x in c.xfers))
c.send(O.ip, alls); ok("an older DROP: one by one, as before", until(lambda: J(O).get("end"), 30) and J(O)["text"].startswith("Landed! 13") and all(O.got[os.path.basename(p)] == sha(open(p, "rb").read()) for p in alls), J(O))

# the queue: picked while a drop flies
S.parts.clear(); w = c.wins; e1, e2 = mk("extra1.txt", 11), mk("extra2.bin", 20_000_000); n0 = len(S.offers); c.send(S.ip, small); until(lambda: S.parts); c.send(S.ip, [e1]); c.send(S.ip, [e2])
ok("the queue shows", until(lambda: c.state()["jobs"][S.ip]["next"] == 2, 3), c.state()["jobs"]); ok("extra files join the drop: one question, one ending", until(lambda: J(S).get("end"), 30) and J(S)["text"] == "Landed! 14 files dropped to Slow." and len(S.offers) == n0 + 1 and S.grew == 2 and same(S, small + [e1, e2]), (J(S), len(S.offers) - n0, S.grew)); ok("one cheer for all", c.wins == w + 1, c.wins - w)
S.parts.clear(); c.send(S.ip, small); until(lambda: S.parts); c.send(S.ip, [e1]); until(lambda: S.grew == 3); c.stop_send(S.ip); ok("Stop stops the queue too, all kept for Try again", until(lambda: J(S).get("end"), 4) and e1 in J(S)["left"], J(S))
O.got.clear(); n0 = len(O.offers); O.mode = "slow"; c.send(O.ip, [e2]); until(lambda: any(x["name"] == "extra2.bin" and x["state"] == "go" and x["peer"] == "Older" for x in c.xfers)); c.send(O.ip, [e1]); ok("an older DROP: they go right after, by themselves", until(lambda: "extra1.txt" in O.got and J(O).get("end"), 30) and len(O.offers) == n0 + 2, (J(O), list(O.got)))
Q = Phone(8, "Quiet", "quiet"); until(lambda: Q.ip in c.peers); c.send(Q.ip, [e1]); until(lambda: "Waiting" in J(Q).get("text", "")); c.send(Q.ip, [small[0]]); Q.mode = "no"; ok("picked while they decide, then no: both kept", until(lambda: J(Q).get("end")) and J(Q)["left"] == [e1, small[0]], J(Q))

# catching pieces
w = c.wins
def yes(hop=False, seen=None): until(lambda: c.state()["offer"]); o = c.state()["offer"]; (seen if seen is not None else []).append(o); c.answer(o["id"], True, False, hop)
def offer(P, files, **k):
    seen = []; th = threading.Thread(target=yes, args=(k.pop("tick", False), seen)); th.start(); _, r = P.req("POST", "/api/offer", json.dumps({"from": P.name, "id": P.id, "files": [{"name": n, "size": z} for n, z in files], **k}).encode()); th.join(); return r, seen[0]
def put(P, oid, i, b, a=None, size=0, k=None):
    k = k or http.client.HTTPConnection("127.0.0.1", 48081, timeout=9, source_address=(P.ip, 0)); 
    try: k.request("PUT", f"/up/{oid}/{i}", b, {"X-OWO-Keep": "1", **({"X-OWO-Piece": f"{a}/{size}"} if a is not None else {})}); r = k.getresponse(); r.read(); return r.status, k, r.will_close
    except (BrokenPipeError, ConnectionResetError): return "refused", k, True      # it hangs up on what it doesn't want
land = lambda: sorted(os.listdir(W + "/land")); body = open(big, "rb").read(); N = len(body); P = 8 << 20
r, _ = offer(A, [("big.bin", N), ("a.txt", 5)]); oid = r["id"]; ok("this PC says it can", r["lanes"] == 3)
th = [threading.Thread(target=put, args=(A, oid, 0, body[a:a + P], a, N)) for a in range(0, N, P)][::-1]; [x.start() for x in th]; [x.join() for x in th]
ok("pieces in any order: whole", until(lambda: "big.bin" in land(), 5) and open(W + "/land/big.bin", "rb").read() == body, land()); ok("no .part left", not any(n.endswith(".part") for n in land())); ok("not cheered before the last file", c.wins == w, c.wins - w)
st, k, closed = put(A, oid, 1, b"hello"); ok("the line stays open", st == 200 and not closed); ok("then cheered", c.wins == w + 1, c.wins - w); ok("a piece after the end is refused", put(A, oid, 0, body[:P], 0, N)[0] in (410, "refused"))
r, _ = offer(A, [("x.bin", N)]); oid = r["id"]; st, k, _ = put(A, oid, 0, body[:P], 0, N); ok("the same piece twice counts once", put(A, oid, 0, body[:P], 0, N, k)[0] == 200 and c.xfers[0]["done"] == P, c.xfers[0])
ok("nonsense refused", [put(A, oid, 0, b"abc", *z)[0] for z in ((N - 1, N), (0, N + 5), (-1, N))] == [400] * 3)
ok("sender vanished: given up on, nothing left behind", until(lambda: c.xfers[0]["state"] == "fail" and "x.bin.part" not in land(), 8), (c.xfers[0], land()))
r, _ = offer(A, [("y.bin", N)]); put(A, r["id"], 0, body[:P], 0, N); A.req("DELETE", f"/up/{r['id']}/0"); ok("told to let go: gone at once", c.xfers[0]["state"] == "fail" and "y.bin.part" not in land(), land())
r, _ = offer(A, [("z.bin", N)]); put(A, r["id"], 0, body[:P], 0, N); c.hang_up(); ok("window closed: no .part", not any(n.endswith(".part") for n in land()), land())

r, _ = offer(A, [("q1.txt", 5)]); oid = r["id"]; more = lambda P, n: P.req("POST", f"/api/offer/{oid}/more", json.dumps({"files": [{"name": n, "size": 5}]}).encode()); st, j = more(A, "../q2.txt"); ok("this PC lets more files join", (st, j) == (200, {"first": 1}) and r["more"], (st, j))
ok("both land, in the folder", [put(A, oid, i, b"hello")[0] for i in (0, 1)] == [200, 200] and {"q1.txt", "q2.txt"} <= set(land()), land()); c.offers[oid]["at"] -= 6; ok("a drop that is over can't be reopened", more(A, "late.txt")[0] == 410)
A.req("POST", "/api/offer", json.dumps({"from": "Bright", "files": [{"name": "w.txt", "size": 5}]}).encode()); oid = next(reversed(c.offers)); ok("nor one nobody said yes to", more(A, "sneak.txt")[0] == 410); c.answer(oid, False)

if sys.platform.startswith("win"): print("FAILED" if bad else "ALL PASS", bad, flush=True); os._exit(bool(bad))      # the fast lane is Linux only for now

# the fast lane
NET = {"ssid": "DIRECT-ab-OWO Bright", "pass": "k3k3k3k3k3"}
ok("names that aren't a DROP network are refused", road.good(**{"ssid": NET["ssid"], "key": NET["pass"]}) and not any(road.good(a, b) for a, b in (("Home", "k3k3k3k3"), ("DIRECT-ab-OWO x\ny", "k3k3k3k3"), (NET["ssid"], "a b c d e f"), (None, None))))
r, o = offer(A, [("fast.txt", 5)], hop=True, tick=True); ok("the question has the tick", o["hop"] is True); g = A.req("GET", "/api/offer/" + r["id"])[1]; ok("ticked: 'I'm coming'", g.get("hop") is True, g)
ok("only the phone that asked may call", S.req("POST", "/api/hop/" + r["id"], json.dumps(NET).encode())[0] == 403); ok("it calls", A.req("POST", "/api/hop/" + r["id"], json.dumps(NET).encode())[0] == 200)
ok("joined, and the way back is written down first", until(lambda: c.hop == "on") and C.settings().get("hop_back") == "old-uuid" and "save no" in nm(), (c.hop, nm())); put(A, r["id"], 0, b"hello")
ok("landed: home again", until(lambda: c.hop == "" and "con up uuid old-uuid" in nm(), 10) and C.settings().get("hop_back") == "" and "con delete id OWO DROP fast lane" in nm().split("con up id")[1], nm()); ok("called once, used once", A.req("POST", "/api/hop/" + r["id"], json.dumps(NET).encode())[0] == 403)
c.hop_set(None); r, o = offer(A, [("n.txt", 5)], hop=True); ok("not ticked: stays here", "hop" not in A.req("GET", "/api/offer/" + r["id"])[1]); put(A, r["id"], 0, b"hello")
open(W + "/nm.freq", "w").write("5180"); r, o = offer(A, [("n.txt", 5)], hop=True, tick=True); ok("already on 5 GHz: no detour offered", not o["hop"]); os.remove(W + "/nm.freq")
F = Fast(7, "Flyer", caps=("text", "hop")); F.net = NET; until(lambda: F.ip in c.peers); os.remove(W + "/nm.log"); c.hop_set(None); port = c.peers[F.ip]["port"]
F2 = ThreadingHTTPServer(("127.0.0.1", port), F.srv.RequestHandlerClass); threading.Thread(target=F2.serve_forever, daemon=True).start()      # the same phone at its other address
c.send(F.ip, [big]); ok("a big send asks the first time", until(lambda: c.state()["hopAsk"] == "Flyer")); c.hop_answer(True); ok("sent over the fast lane, home after", until(lambda: J(F).get("end") and c.hop == "", 30) and J(F)["text"].startswith("Landed!") and same(F, [big]) and "con up uuid old-uuid" in nm(), (J(F), nm()))
import socket; u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(("127.0.0.1", 0)); F.on = False; time.sleep(1.2); c.peers[F.ip]["seen"] = 0; u.sendto(json.dumps({"owo": "drop", "kind": "phone", "id": F.id, "name": "Flyer", "port": port}).encode(), ("127.0.0.1", 48080)); time.sleep(.3)
ok("on the fast lane it keeps its one place on the radar", "127.0.0.1" not in c.peers and (F.ip not in c.peers or c.peers[F.ip]["seen"] > 0), list(c.peers)); F.on = True; until(lambda: F.ip in c.peers)
open(W + "/nm-refuse", "w").close(); F.parts.clear(); os.remove(W + "/nm.log"); c.send(F.ip, [big]); ok("can't join: lands over the router anyway", until(lambda: J(F).get("end"), 40) and J(F)["text"].startswith("Landed!") and same(F, [big]) and "con up uuid old-uuid" in nm() and C.settings()["hop_back"] == "", (J(F), nm()))
n = len(nm()); c.send(F.ip, small); until(lambda: J(F).get("end")); ok("small drops never bother", "con add" not in nm()[n:])
os.remove(W + "/nm-refuse"); C.save_setting("hop_back", "old-uuid"); os.remove(W + "/nm.log"); c.way_back = "old-uuid"; c._hop_home(); ok("closed halfway last time: brought home at the next start", "con up uuid old-uuid" in nm() and C.settings()["hop_back"] == "")
json.dumps(c.state()); print("FAILED" if bad else "ALL PASS", bad, flush=True); shutil.rmtree(W, ignore_errors=True); os._exit(bool(bad))

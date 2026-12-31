"""Checks DROP's engine with pretend phones: sending, Stop, Try again, catching, notes, History. Uses a throwaway folder.
python3 tests/engine.py   (OWO DROP itself must be closed: it uses the same ports)"""
import hashlib, http.client, json, os, shutil, stat, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); WIN = sys.platform.startswith("win")
W = tempfile.mkdtemp(prefix="drop-test-"); os.environ.update(HOME=W, APPDATA=W + "/conf", XDG_CONFIG_HOME=W + "/conf", XDG_CACHE_HOME=W + "/cache", OWO_LOVE_OFF="1")
sys.path[:0] = [os.path.join(HERE, "..", "owodrop"), HERE]
import core as C, history as Hi
from pretend_phone import Phone
os.makedirs(W + "/land"); C.save_setting("folder", W + "/land"); c = C.Core(); c.start(); bad = 0
def ok(what, v, more=""):
    global bad; bad += not v; print("PASS" if v else "FAIL", what, more if not v else "", flush=True)
def until(f, s=15):
    t = time.time()
    while time.time() - t < s:
        if f(): return True
        time.sleep(0.05)
    return False
def mk(n, size): p = f"{W}/{n}"; open(p, "wb").write(os.urandom(size)); return p
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
A, N, Q, S, F = Phone(2, "Bright"), Phone(3, "Nope", "no"), Phone(4, "Quiet", "quiet"), Phone(5, "Slowpoke", "slow"), Phone(6, "Half", fail=("b.bin",))
ok("five devices heard", until(lambda: len(c.peers) == 5), list(c.peers))
f = [mk("a.jpg", 700_000), mk("b.bin", 300_000), mk("Ünï & é.mp4" if WIN else "Ünï & <b>.mp4", 5)]; J = lambda ip: c.jobs.get(ip, {})
c.send(A.ip, f); ok("sent, all landed", until(lambda: J(A.ip).get("text", "").startswith("Landed! 3 files")), J(A.ip))
ok("OWO cheers once for a whole drop", c.wins == 1, c.wins); ok("checksums match", all(A.got.get(os.path.basename(p)) == sha(p) for p in f)); ok("history has 3 sent", [(i["n"], i["f"], i["o"]) for i in c.history.items][:1] == [(os.path.basename(f[2]), "Bright", 1)] and len(c.history.items) == 3)
c.send(N.ip, f); ok("no thanks", until(lambda: J(N.ip).get("end")) and "no thanks" in J(N.ip)["text"] and len(J(N.ip)["left"]) == 3, J(N.ip)); ok("nothing recorded for a no", len(c.history.items) == 3)
ok("Try again puts 3 in hand", c.again(N.ip) == 3 and N.ip not in c.jobs and c.state()["held"]["n"] == 3); c.hold([])
c.send(Q.ip, f); until(lambda: "Waiting" in J(Q.ip).get("text", "")); t = time.time(); c.stop_send(Q.ip); ok("Stop while waiting", until(lambda: J(Q.ip).get("end"), 3) and J(Q.ip)["text"] == "Stopped.", J(Q.ip)); print("   took %.1f s" % (time.time() - t))
c.again(Q.ip); c.hold([])
big = mk("big.bin", 30_000_000); c.send(S.ip, [f[2], big, f[0]]); until(lambda: any(x["name"] == "big.bin" and x["done"] > 500_000 for x in c.xfers)); t = time.time(); c.stop_send(S.ip)
ok("Stop halfway through a file", until(lambda: J(S.ip).get("end"), 5) and J(S.ip)["text"] == "Stopped. 1 of 3 landed on Slowpoke." and J(S.ip)["left"] == [big, f[0]], J(S.ip)); print("   took %.1f s" % (time.time() - t))
ok("the phone saw the cut, nothing half recorded", until(lambda: S.cut == 1) and not any(i["n"] == "big.bin" for i in c.history.items))
c.send(F.ip, f); ok("one file refused: 2 of 3, the right one left", until(lambda: J(F.ip).get("end")) and J(F.ip)["text"] == "2 of 3 landed on Half." and J(F.ip)["left"] == [f[1]], J(F.ip))
A.on = False; A.srv.shutdown(); A.srv.server_close(); c.send(A.ip, f[:1]); ok("no cheer for no, Stop or half a drop", c.wins == 1, c.wins); ok("phone gone: says so, file kept", until(lambda: J(A.ip).get("end")) and "didn't go through" in J(A.ip)["text"] and len(J(A.ip)["left"]) == 1, J(A.ip))
ok("the line outlives the device", until(lambda: A.ip not in c.peers, 20) and A.ip in c.jobs)
tmp = mk("gone.txt", 9); N.mode = "yes"; c.send(N.ip, [tmp, f[1]]); 
ok("two drops to one device take turns", c.send(N.ip, [f[0]]) and until(lambda: J(N.ip).get("text", "").startswith("Landed! 1 file")) and set(N.got) == {"gone.txt", "b.bin", "a.jpg"}, (J(N.ip), list(N.got)))
# an older phone that doesn't know notes
O = Phone(7, "Oldie", caps=()); until(lambda: O.ip in c.peers); n0 = len(c.history.items); c.send_text(O.ip, "hello"); ok("note to an old phone: a .txt lands, no dead line in History", until(lambda: J(O.ip).get("end")) and len(O.got) == 1 and len(c.history.items) == n0, J(O.ip))
c.send_text(N.ip, "hi"); ok("note delivered", until(lambda: J(N.ip).get("text") == "Note delivered to Nope."), J(N.ip))
# catching
import threading
def yes(): until(lambda: c.state()["offer"]); c.answer(c.state()["offer"]["id"], True)
threading.Thread(target=yes).start(); b1, b2 = os.urandom(400_000), os.urandom(50); r = N.drop([("pic.png", b1), ("../../evil.sh", b2)])
ok("caught 2, checksum, no escape from the folder", r == [200, 200] and open(W + "/land/pic.png", "rb").read() == b1 and sorted(os.listdir(W + "/land")) == ["evil.sh", "pic.png"], (r, os.listdir(W + "/land")))
ok("history has both, from Nope", [(i["n"], i["f"], i["o"]) for i in c.history.items[:2]] == [("evil.sh", "Nope", 0), ("pic.png", "Nope", 0)])
# a phone that goes silent halfway: given up on, nothing left behind
import socket
def half(name, size, body):     # an accepted drop whose file has only partly arrived; the line stays open
    threading.Thread(target=yes).start(); oid = N.req("POST", "/api/offer", json.dumps({"from": "Nope", "id": N.id, "files": [{"name": name, "size": size}]}).encode())[1]["id"]
    until(lambda: c.offers[oid]["state"] == "yes"); k = socket.create_connection(("127.0.0.1", 48081), source_address=(N.ip, 0)); k.sendall(f"PUT /up/{oid}/0 HTTP/1.1\r\nContent-Length: {size}\r\n\r\n".encode() + body)
    ok(name + " started", until(lambda: name + ".part" in os.listdir(W + "/land"), 3)); return k
X = lambda n: next(x["state"] for x in c.xfers if x["name"] == n); parts = lambda: [n for n in os.listdir(W + "/land") if n.endswith(".part")]
ok("the limit is 30 s", getattr(C, "SILENT", None) == 30); C.SILENT = 2
k = half("silent.mp4", 5_000_000, b"x" * 600_000); t = time.time(); ok("silent phone: given up on, no .part", until(lambda: X("silent.mp4") == "fail" and not parts(), 6), (X("silent.mp4"), parts())); print("   took %.1f s" % (time.time() - t)); k.close()
k = half("slow.bin", 60, b"y" * 10); [(time.sleep(1), k.sendall(b"y" * 10)) for _ in range(5)]; ok("slow but alive for 5 s: lands", until(lambda: X("slow.bin") == "ok", 3) and os.path.getsize(W + "/land/slow.bin") == 60, X("slow.bin")); k.close()
C.SILENT = 30; k = half("closing.mp4", 5_000_000, b"x" * 600_000); t = time.time(); getattr(c, "hang_up", lambda: 0)(); ok("window closed halfway: no .part", not parts() and time.time() - t < 3, parts()); k.close()
k = half("closing2.mp4", 5_000_000, b"x" * 600_000); how = C.socket.SHUT_RDWR; C.socket.SHUT_RDWR = 99; t = time.time(); c.hang_up(); C.socket.SHUT_RDWR = how; ok("the same when the cut wakes nobody (Windows)", not parts() and time.time() - t < 3, parts()); k.close()
# a browser takes a shared file: whole, in two pieces, half only, and as a zip
v = c.share_start([f[0], f[1]]); k = c.share["key"]
def get(p, **h): x = http.client.HTTPConnection("127.0.0.1", 48081, source_address=("127.0.0.9", 0)); x.request("GET", p, headers={"Cookie": "owo=" + k, "User-Agent": "iPhone", **h}); r = x.getresponse(); d = r.read(); x.close(); return r.status, d
sent = lambda: [i["n"] for i in c.history.items if i["f"] == "an iPhone"]
get("/f/0", Range="bytes=0-999"); time.sleep(.2); ok("a first piece alone is not 'sent'", sent() == []); get("/f/0", Range="bytes=1000-"); ok("the last piece is", until(lambda: sent() == ["a.jpg"], 3), sent())
get("/f/0"); time.sleep(.3); ok("fetched twice = one line", sent() == ["a.jpg"], sent()); s, d = get("/all.zip"); ok("zip records every file", s == 200 and until(lambda: sorted(sent()) == ["a.jpg", "b.bin"], 3), sent())
x = http.client.HTTPConnection("127.0.0.1", 48081, source_address=("127.0.0.9", 0)); x.request("GET", "/history.json"); ok("nobody on the Wi-Fi can read the history", x.getresponse().status == 404)
# the file
time.sleep(1.2); P = W + "/conf/owo-drop-pc/history.json"; ok("saved, private to this user", (WIN or stat.S_IMODE(os.stat(P).st_mode) == 0o600) and len(json.load(open(P))) == len(c.history.items))
ok("read back the same", Hi.History(P).items == c.history.items)
open(W + "/bad.json", "w").write('[{"i": "x"'); h = Hi.History(W + "/bad.json"); ok("damaged file: set aside, not overwritten", h.items == [] and os.path.exists(W + "/bad.json.bad"))
h = Hi.History(W + "/big.json"); t = time.time(); [h.add(f"/x/{i}.jpg", f"{i}.jpg", 5, "Bright", i % 2) for i in range(5200)]; t1 = time.time() - t; h.save(); ok("5,200 files: capped at 5,000, newest first", len(h.items) == 5000 and h.items[0]["n"] == "5199.jpg", len(h.items)); print("   added in %.1f s, one line in %.4f s" % (t1, (lambda a: (h.line(), time.time() - a)[1])(time.time())))
ok("line", h.line() == "5199.jpg from Bright"or h.line().endswith("from Bright") or "to Bright" in h.line(), h.line())
z = Hi.History(W + "/z.json"); [z.add(f"/x/{n}", n, 5, "Bright", False) for n in ("Wh+a.apk", "Wh.apk", "Wh+b.apk")]; ok("app parts are one app", z.line() == "Wh from Bright", z.line()); z.clear(); ok("cleared: file gone", not os.path.exists(W + "/z.json") and z.line() == "")
# speed and time left, on a clock of our own: 100 files of 1 MB at 2 MB/s
p, MB = C.Pace(), 1 << 20; f = lambda d, s="go", i="a", n=100: {"id": i, "done": d * MB, "size": n * MB, "state": s}
r = [p.look([f(k)], 0, k / 2) for k in range(41)]; ok("speed is right", abs(r[-1][0] - 2 * MB) < 1, r[-1]); ok("quiet for the first 3 s", all(not x[1] for x in r[:6])); ok("time left: 60 MB at 2 MB/s", r[-1][1] == "30 s left", r[-1])
ok("files waiting their turn count", p.look([f(41)], 599 * MB, 20.5)[1].startswith("6 min"), p.calm); ok("...in minutes", C.Pace.look(p, [f(42)], 662 * MB, 21)[1] == "6 min left", p.calm)
ok("stuck says so", p.look([f(42)], 0, 28)[1] == "Not moving…"); ok("nothing moving, nothing said", p.look([f(100, "ok")], 0, 40) == (0, ""))
ok("time in words", [C.words(s) for s in (2, 12, 55, 56, 61, 3600, 5400, 9e4)] == ["Almost there", "15 s left", "55 s left", "1 min left", "2 min left", "1 h left", "1 h 30 min left", "Over a day left"])
# settings.json busy for a moment, as Windows does: nothing else in it may get lost
import builtins
real_open, real_replace, real_platform = builtins.open, os.replace, sys.platform; busy = [0, 0]
def o2(f, *a, **k):
    if f == C.CONF and busy[0]: busy[0] -= 1; raise PermissionError(13, "Permission denied")
    return real_open(f, *a, **k)
def r2(a, b):
    if b == C.CONF and busy[1]: busy[1] -= 1; raise PermissionError(13, "Access is denied")
    return real_replace(a, b)
C.save_setting("trusted", {"p": {"key": "k"}}); C.save_setting("share", False); before = C.settings(); builtins.open, os.replace, sys.platform = o2, r2, "win32"
busy[:] = [3, 3]; C.save_setting("probe", 1); ok("busy settings file: waits, then saves, keeps the rest", C.settings() == {**before, "probe": 1}, C.settings().keys())
busy[:] = [10**6, 0]
try: C.save_setting("probe", 2); r = "saved"
except PermissionError: r = "refused"
busy[:] = [0, 0]; builtins.open, os.replace, sys.platform = real_open, real_replace, real_platform
ok("file that stays blocked: left alone, nothing wiped", r == "refused" and C.settings() == {**before, "probe": 1}, (r, C.settings().keys()))
import base64, io, thumbs
try:
    from PIL import Image
    im = Image.new("RGB", (400, 300), "orange"); ex = im.getexif(); ex[274] = 6; im.save(W + "/turned.jpg", exif=ex); t = thumbs.thumb(W + "/turned.jpg")
    ok("a sideways photo gets an upright little picture", t and Image.open(io.BytesIO(base64.b64decode(t.split(",")[1]))).size == (144, 192)); open(W + "/bad.jpg", "w").write("no"); ok("a broken photo: no picture, no crash", thumbs.thumb(W + "/bad.jpg") is None)
except ImportError: ok("Pillow is here", not WIN)
real = C.my_ip; C.my_ip = lambda: ""; ok("offline is noticed", until(lambda: c.state()["online"] is False, 5)); C.my_ip = real; ok("and online again", until(lambda: c.state()["online"], 5))
json.dumps(c.state()); print("FAILED" if bad else "ALL PASS", bad, flush=True); shutil.rmtree(W, ignore_errors=True); os._exit(bool(bad))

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
import base64, io, thumbs
try:
    from PIL import Image
    im = Image.new("RGB", (400, 300), "orange"); ex = im.getexif(); ex[274] = 6; im.save(W + "/turned.jpg", exif=ex); t = thumbs.thumb(W + "/turned.jpg")
    ok("a sideways photo gets an upright little picture", t and Image.open(io.BytesIO(base64.b64decode(t.split(",")[1]))).size == (144, 192)); open(W + "/bad.jpg", "w").write("no"); ok("a broken photo: no picture, no crash", thumbs.thumb(W + "/bad.jpg") is None)
except ImportError: ok("Pillow is here", not WIN)
real = C.my_ip; C.my_ip = lambda: ""; ok("offline is noticed", until(lambda: c.state()["online"] is False, 5)); C.my_ip = real; ok("and online again", until(lambda: c.state()["online"], 5))
json.dumps(c.state()); print("FAILED" if bad else "ALL PASS", bad, flush=True); shutil.rmtree(W, ignore_errors=True); os._exit(bool(bad))

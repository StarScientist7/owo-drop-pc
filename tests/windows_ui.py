"""Uses the installed Windows app like a person: real mouse, real keys, real file drags, with pretend phones around it.
python tests/windows_ui.py "C:/Program Files/OWO DROP/OWO DROP.exe" dist     Only for a throwaway machine: it resets the app's settings."""
import ctypes, ctypes.wintypes as wt, json, os, subprocess, sys, tempfile, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "..", "owodrop"), HERE]
import websocket
from PIL import Image, ImageGrab
from core import VERSION
from pretend_phone import Phone
EXE, OUT = sys.argv[1], sys.argv[2]; U = ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(2)
W = tempfile.mkdtemp(prefix="drop-ui-"); LAND = os.path.join(W, "land"); os.makedirs(LAND); bad = 0

def ok(what, v, more=""):
    global bad; bad += not v; print("PASS" if v else "FAIL", what, more if not v else "", flush=True)
def until(f, s=10):
    t = time.time()
    while time.time() - t < s:
        try:
            if f(): return True
        except Exception as e: until.last = e
        time.sleep(0.1)
    return False

conf = os.path.join(os.environ["APPDATA"], "owo-drop-pc"); os.makedirs(conf, exist_ok=True)
for f in os.listdir(conf): os.remove(os.path.join(conf, f))
json.dump({"welcomed": True, "whatsnew_seen": VERSION, "sharing": False, "share_nudges": 99, "share_nudge_at": time.time(), "folder": LAND, "sky": "day"}, open(os.path.join(conf, "settings.json"), "w"))
P = {n: Phone(i, n, m, k) for i, n, m, k in ((2, "Bright", "yes", "phone"), (3, "Aisha's Galaxy", "yes", "phone"), (4, "Office PC", "yes", "pc"))}
# run as administrator, WebView2 only takes this from the machine's own settings, not from the environment
subprocess.run(["reg", "add", r"HKLM\SOFTWARE\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments", "/v", os.path.basename(EXE), "/d", "--remote-debugging-port=9377", "/f"], capture_output=True)
ENV = dict(os.environ, OWO_LOVE_OFF="1", WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS="--remote-debugging-port=9377")
def stop(): subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], capture_output=True)
app = subprocess.Popen([EXE], env=ENV)

# the page, to ask where things are (every click and key below is a real one)
ws, n = None, 0
def link():
    global ws
    t = [t for t in json.load(urllib.request.urlopen("http://127.0.0.1:9377/json", timeout=3)) if t["type"] == "page"][0]
    ws = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=10, suppress_origin=True); return True
def js(x):
    global n; n += 1; ws.send(json.dumps({"id": n, "method": "Runtime.evaluate", "params": {"expression": x, "returnByValue": True, "awaitPromise": True}}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == n: return m["result"]["result"].get("value")
def text(q): return js(f"document.querySelector({json.dumps(q)})?.innerText || ''")

hwnd = 0
def window():
    global hwnd; hwnd = U.FindWindowW(None, "OWO DROP"); return hwnd
def at(q):
    r = js(f"(()=>{{const r=document.querySelector({json.dumps(q)}).getBoundingClientRect(); return [r.left+r.width/2, r.top+r.height/2, devicePixelRatio]}})()")
    p = wt.POINT(0, 0); U.ClientToScreen(hwnd, ctypes.byref(p)); return int(p.x + r[0] * r[2]), int(p.y + r[1] * r[2])
def mouse(flag): U.mouse_event(flag, 0, 0, 0, 0)
def glide(a, b, steps, gap):
    for i in range(1, steps + 1): U.SetCursorPos(a[0] + (b[0] - a[0]) * i // steps, a[1] + (b[1] - a[1]) * i // steps); mouse(1); time.sleep(gap)
def click(q): U.SetCursorPos(*at(q)); time.sleep(0.1); mouse(2); time.sleep(0.05); mouse(4); time.sleep(0.3)
def key(*vk):
    for k in vk: U.keybd_event(k, 0, 0, 0)
    for k in reversed(vk): U.keybd_event(k, 0, 2, 0)
    time.sleep(0.05)
def write(s):
    for c in s: key(0x20 if c == " " else ord(c.upper()))
def shot(name): ImageGrab.grab().save(os.path.join(OUT, name + ".png"))
blip = lambda who: '.blip[aria-label="Drop to %s"] .disc' % who

im = Image.new("RGB", (1200, 900), "#3a7"); ex = im.getexif(); ex[274] = 6; im.save(os.path.join(W, "Sideways photo.jpg"), exif=ex); photo = open(os.path.join(W, "Sideways photo.jpg"), "rb").read()
src = None
try:
    ok("the app opens", until(window, 40))
    if not until(link, 25):      # no way into the installed copy's page: the same code, started from source
        print("NOTE the installed app's page could not be read, so the rest runs from source:", getattr(until, "last", ""), flush=True); shot("win-0-installed"); stop(); time.sleep(2)
        app = subprocess.Popen([sys.executable, "-c", "import sys, webview; sys.path.insert(0, 'owodrop'); webview.settings['REMOTE_DEBUGGING_PORT'] = 9377; import app; app.main()"], env=ENV); until(window, 40)
    ok("its page answers", ws or until(link, 40), getattr(until, "last", "")); window()
    U.SetWindowPos(hwnd, 0, 0, 0, 880, 640, 0x40); U.SetForegroundWindow(hwnd)
    ok("three devices on the radar", until(lambda: js("document.querySelectorAll('.blip').length") == 3, 15), text("#who")); time.sleep(1); shot("win-1-radar")

    # catching, answered with a real Enter
    click("#radarT")
    threading.Thread(target=P["Bright"].drop, args=([("Sideways photo.jpg", photo), ("Paper.pdf", b"x" * 5000)],), daemon=True).start()
    ok("the question shows", until(lambda: js("document.querySelector('#ask').classList.contains('on')"))); time.sleep(0.4); shot("win-2-question"); key(0x0D)
    ok("Enter catches them", until(lambda: len(os.listdir(LAND)) == 2), os.listdir(LAND)); ok("the same bytes", open(os.path.join(LAND, "Sideways photo.jpg"), "rb").read() == photo)
    ok("History row on the first screen", until(lambda: text("#histLine") == "2 files from Bright"), text("#histLine"))

    # a note; a drop that comes in while it is being written must wait
    click("#noteAim"); click(blip("Bright")); time.sleep(0.4); write("line one")
    threading.Thread(target=P["Office PC"].drop, args=([("Surprise.pdf", b"y" * 900)],), daemon=True).start()
    until(lambda: js("document.querySelector('#ask').classList.contains('on')")); time.sleep(0.4); key(0x0D); write("line two"); time.sleep(1)
    ok("Enter in a note accepts nothing", not os.path.exists(os.path.join(LAND, "Surprise.pdf")) and js("document.querySelector('#composeX').value") == "line one\nline two", js("document.querySelector('#composeX').value"))
    js("document.querySelector('#ask button').click()"); time.sleep(0.4); key(0x11, 0x0D)
    ok("the note arrives", until(lambda: [o["text"] for o in P["Bright"].offers.values() if o.get("text")] == ["line one\nline two"]), P["Bright"].offers)

    # real file drags from another window
    drag = os.path.join(W, "Dragged & dropped.txt"); open(drag, "w").write("hello from Windows")
    ps = os.path.join(W, "src.ps1"); open(ps, "w").write(f"""Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$f = New-Object Windows.Forms.Form; $f.FormBorderStyle = 'None'; $f.TopMost = $true; $f.StartPosition = 'Manual'; $f.Location = '890,20'; $f.Size = '110,110'; $f.BackColor = 'Orange'; $f.Text = 'drag source'
$f.Add_MouseDown({{ $c = New-Object Collections.Specialized.StringCollection; [void]$c.Add('{drag}'); $d = New-Object Windows.Forms.DataObject; $d.SetFileDropList($c); [void]$f.DoDragDrop($d, 'Copy') }})
[Windows.Forms.Application]::Run($f)""")
    src = subprocess.Popen(["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", ps]); ok("drag source is up", until(lambda: U.FindWindowW(None, "drag source"), 20)); time.sleep(1)
    start = (945, 75); files = lambda who: sum(len(o.get("files", [])) for o in P[who].offers.values())
    def pull(*stops, rest=0.15):
        U.SetCursorPos(*start); time.sleep(0.15); mouse(2); time.sleep(0.15); a = start
        for b in stops: glide(a, b, 5, 0.03); a = b
        time.sleep(rest); mouse(4); time.sleep(0.8)
    was = files("Bright"); pull(at(blip("Bright")), rest=0.5); ok("dragged onto Bright, it lands on Bright", until(lambda: files("Bright") == was + 1 and "Dragged & dropped.txt" in P["Bright"].got), P["Bright"].offers); shot("win-3-dragged")
    was, other = files("Bright"), files("Office PC")
    for i in range(12): pull(at(blip("Office PC")), at(blip("Bright")), rest=0.02 * (i % 4))
    until(lambda: files("Bright") == was + 12, 25); ok("12 quick drags past Office PC: all to Bright, none to Office PC", (files("Bright") - was, files("Office PC") - other) == (12, 0), (files("Bright") - was, files("Office PC") - other))
    was = files("Bright"), files("Office PC"), files("Aisha's Galaxy"); x, y = at("#radarT")
    for i in range(3): pull(at(blip("Office PC")), (x, y - 70), rest=0.02 * i)
    ok("dropped beside everyone: kept in hand, sent to nobody", until(lambda: text("#heldT").startswith("1 file in hand")) and was == (files("Bright"), files("Office PC"), files("Aisha's Galaxy")), text("#heldT")); shot("win-4-in-hand")
    click(blip("Office PC")); ok("a click gives them to Office PC", until(lambda: "Dragged & dropped.txt" in P["Office PC"].got))
    src.kill(); src = None

    # History
    js("document.querySelector('#histRow').scrollIntoView({block:'center'})"); time.sleep(0.3); click("#histRow"); ok("History opens", until(lambda: js("document.querySelector('#hist').classList.contains('on') && document.querySelectorAll('.h').length") >= 4), js("document.querySelectorAll('.h').length"))
    ok("the photo has its picture, upright", until(lambda: js("(()=>{const c=[...document.querySelectorAll('.h')].find(h=>h.title==='Sideways photo.jpg'), m=c.innerHTML.match(/data:image[^\"')&]*/); if(!m) return 0; const i=new Image; i.src=m[0]; return i.decode().then(()=>i.height>i.width)})()"))); shot("win-5-history")
    time.sleep(1); ok("History is saved", len(json.load(open(os.path.join(conf, "history.json"), encoding="utf-8"))) >= 4); ok("still running", app.poll() is None)
except Exception as e:
    import traceback; traceback.print_exc(); bad += 1; shot("win-error")
finally:
    if src: src.kill()
    stop()
print("FAILED" if bad else "ALL PASS", bad, flush=True); os._exit(bool(bad))

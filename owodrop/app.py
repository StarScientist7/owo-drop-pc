"""OWO DROP for PC: the window. A web page in a native window (pywebview); the engine lives in core.py."""
import os, subprocess, sys
import webview
from webview.dom import DOMEventHandler
from core import Core, settings, save_setting
import love, thumbs, updater

HERE = os.path.dirname(os.path.abspath(__file__))
class Api:
    def __init__(self, core): self._core, self._win, self._to = core, None, None
    def state(self): return self._core.state()
    def answer(self, oid, yes, trust=False, hop=False): self._core.answer(oid, bool(yes), bool(trust), bool(hop))
    def hop_answer(self, yes): self._core.hop_answer(bool(yes))      # also the switch in Settings
    def untrust(self, pid): self._core.untrust(str(pid))
    def whatsnew_due(self):
        """once per new version, never on a fresh install (the welcome and tour do that job); OWO_WHATSNEW=1 always shows it"""
        from core import VERSION
        if os.environ.get("OWO_WHATSNEW") == "1": return VERSION
        s = settings()
        if s.get("whatsnew_seen") == VERSION: return None
        save_setting("whatsnew_seen", VERSION)
        return VERSION if s.get("welcomed") else None
    def welcomed(self): return bool(settings().get("welcomed"))
    def crash_js(self, error, where, stack): love.crash(f"JS {error}", where, stack)     # an error in the page
    def crashed(self): return love.crashed_last_time()   # the thank-you + tour was offered once
    def set_welcomed(self): save_setting("welcomed", True)
    def beat(self): love.beat()             # the window is in front
    def invite(self): love.refresh_invites(); return dict(love.invite_state(), new=love.new_keepsake())
    def redeem(self, code):
        r = love.redeem(code); love.refresh_invites(force=True); return r
    def update(self): return updater.view()
    def update_check(self): updater.check(force=True)
    def update_later(self): updater.later()
    def update_install(self): updater.install(lambda: self._win.destroy())
    def letter(self, m, reach=""): return love.letter(m, reach)
    def replies(self): return love.replies()
    def reply_read(self, rid): love.reply_read(rid)
    def save_card(self, data_url):
        """the keepsake brag card (PNG from the page) lands in the files folder, then the folder opens"""
        import base64
        b = base64.b64decode(str(data_url).split(",", 1)[1])
        os.makedirs(self._core.folder, exist_ok=True)
        p = os.path.join(self._core.folder, "OWO DROP keepsake.png")
        with open(p, "wb") as f: f.write(b)
        self._open(p); return p
    def send_text(self, ip, text): self._core.send_text(ip, text)
    def open_link(self, url):
        url = str(url).strip()
        if url.startswith(("https://", "http://")) and " " not in url: self._open(url)
    def target(self, ips): self._to = [ips] if isinstance(ips, str) else list(ips or [])   # where a drop goes: one phone, or all the ticked ones
    def sharing(self): return love.sharing()
    def set_sharing(self, on): love.set_sharing(on)
    def share_nudge(self): return love.share_nudge()
    def sky(self): return settings().get("sky", "auto")          # auto (follow the computer), day or night
    def set_sky(self, v):
        if v in ("auto", "day", "night"): save_setting("sky", v)
    def pick_and_send(self, ips):
        paths = self._win.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        if paths:
            for ip in ([ips] if isinstance(ips, str) else ips): self._core.send(ip, list(paths))
    # ---- the radar: files in hand, and drops that didn't make it
    def send_held(self, ips):
        """files in hand go to whoever was clicked"""
        paths, went = list(self._core.held), False
        for ip in ([ips] if isinstance(ips, str) else ips): went = self._core.send(ip, paths) or went
        if went: self._core.hold([])
        return went
    def drop_held(self): self._core.hold([])
    def stop_send(self, ip): self._core.stop_send(ip)
    def again(self, ip): return self._core.again(ip)
    # ---- History
    def history(self): return self._core.history.view()
    def history_look(self, ids):
        """for the lines on screen: is the file still there, and a small picture of it"""
        out = {}
        for i in list(ids)[:60]:
            h = self._core.history.get(i)
            if h: ok = os.path.isfile(h["p"]); out[i] = [ok, thumbs.thumb(h["p"]) if ok else None]
        return out
    def pic(self, xid):
        """a small picture of a file on the move: ours, or theirs once it has landed"""
        x = next((x for x in self._core.xfers if x["id"] == xid), None); p = x and (x["src"] or (x["state"] == "ok" and x["path"]))
        return thumbs.thumb(p) if p and os.path.isfile(p) else None
    def history_open(self, iid):
        h = self._core.history.get(iid)
        if not h or not os.path.isfile(h["p"]): return False
        self._open(h["p"]); return True
    def history_drop(self, ids):
        """ticked in History: they go in hand, and the radar asks who gets them. The same file twice is one file"""
        got = [self._core.history.get(i) for i in ids]
        return self._core.hold(list(dict.fromkeys(h["p"] for h in got if h)))
    def history_clear(self): self._core.history.clear(); self._core.changed()
    def share_pick(self):
        """Drop to any device: pick files, get a link + QR any browser on this Wi-Fi can open (no app needed)"""
        if self._core.held: v = self._core.share_start(list(self._core.held)); self._core.hold([]); return v      # files already in hand
        paths = self._win.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True)
        return self._core.share_start(list(paths)) if paths else None
    def share_stop(self): self._core.share_stop()
    def pick_folder(self):
        """Settings › Change: the system's own folder picker; new catches land there from now on"""
        got = self._win.create_file_dialog(webview.FileDialog.FOLDER, directory=self._core.folder if os.path.isdir(self._core.folder) else "")
        p = got[0] if isinstance(got, (list, tuple)) and got else got
        if not p: return None
        if not (os.path.isdir(p) and os.access(p, os.W_OK)): return "no"
        self._seen = getattr(self, "_seen", set()) | {os.path.abspath(self._core.folder)}
        save_setting("folder", os.path.abspath(p)); self._core.folder = os.path.abspath(p); self._core.changed(); return self._core.folder
    def reset_folder(self):
        self._seen = getattr(self, "_seen", set()) | {os.path.abspath(self._core.folder)}
        save_setting("folder", None)
        from core import downloads
        self._core.folder = downloads(); self._core.changed(); return self._core.folder
    def folder_picked(self): return bool(settings().get("folder"))
    def open_folder(self): os.makedirs(self._core.folder, exist_ok=True); self._open(self._core.folder)
    def open_file(self, path):
        # files caught before a folder change still open (only from folders DROP has saved into)
        seen = getattr(self, "_seen", set()) | {os.path.abspath(self._core.folder)}
        if path and os.path.exists(path) and os.path.dirname(os.path.abspath(path)) in seen: self._open(path)
    def _open(self, p):
        if sys.platform.startswith("win"): os.startfile(p)
        elif sys.platform == "darwin": subprocess.Popen(["open", p])
        else: subprocess.Popen(["xdg-open", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def already_running():
    """OWO DROP for PC is already open: ask it to show its window, then bow out"""
    import http.client
    try:
        c = http.client.HTTPConnection("127.0.0.1", 48081, timeout=2); c.request("GET", "/api/show"); ok = c.getresponse().status == 200; c.close(); return ok
    except OSError: return False


def main():
    if getattr(sys, "frozen", False):   # the Windows build has no console: keep what it says in a small log
        try:
            d = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "owo-drop-pc"); os.makedirs(d, exist_ok=True)
            sys.stdout = sys.stderr = open(os.path.join(d, "log.txt"), "w", encoding="utf-8", buffering=1)
            import faulthandler; faulthandler.enable(sys.stderr)
        except OSError: pass
    love.install_crash_catcher()
    if already_running(): return
    core = Core()
    try: core.start()
    except OSError:
        print("OWO DROP for PC: ports 48080/48081 are busy (another copy, or another app)."); return
    api = Api(core)
    win = webview.create_window("OWO DROP", os.path.join(HERE, "ui", "index.html"), js_api=api, width=880, height=640, min_size=(560, 460))
    api._win = win
    core.on_show = lambda: (win.restore(), win.show())
    core.on_drop = love.dropped
    love.opened()
    updater.tidy(); updater.check()
    def every_hour():
        import time
        while True: time.sleep(3600); updater.check()
    import threading; threading.Thread(target=every_hour, daemon=True).start()

    let_go = []       # "x,y" of the mouse in the page when it let go. On Linux a drop is reported where the drag was last seen, which can be the device before
    def watch_mouse():
        if not sys.platform.startswith("linux"): return
        from gi.repository import Gdk, GLib
        from webview.platforms.gtk import BrowserView
        def note(w, *_):                 # GTK says "drag-leave" right before every drop
            try: let_go[:] = ["%d,%d" % tuple(w.get_window().get_device_position(Gdk.Display.get_default().get_default_seat().get_pointer())[1:3])]
            except Exception: let_go.clear()
        GLib.idle_add(lambda: BrowserView.instances[win.uid].webview.connect("drag-leave", note) and False)

    def on_drop(e):   # files dragged onto a phone card: the page says which card, the window gives the real paths
        files = [f.get("pywebviewFullPath") for f in (e.get("dataTransfer", {}).get("files") or [])]
        if not any(files):   # Linux file managers often send only file:// links: use the paths GTK caught
            try:
                from urllib.parse import unquote
                from webview.dom import _dnd_state
                files = [unquote(p) for _, p in _dnd_state["paths"]]
            except Exception: files = []     # Windows always gives full paths; nothing to fall back on
        try:
            from webview.dom import _dnd_state; _dnd_state["paths"].clear()
        except Exception: pass
        try: api._to = win.evaluate_js("dropTo(%s)" % "".join(let_go)) or []     # beside everyone: nobody, so they are kept in hand
        except Exception: api._to = []
        to = api._to or ([core.state()["peers"][0]["ip"]] if len(core.state()["peers"]) == 1 else [])
        api._to = None                    # used once: the next drop says again where it goes
        files = [f for f in files if f]
        for ip in to: core.send(ip, files)
        if files and not to: core.hold(files)       # dropped beside everyone: keep them in hand and ask who gets them

    def ready():
        win.dom.document.events.dragover += DOMEventHandler(lambda e: None, True, True)
        win.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
        try: watch_mouse()
        except Exception as e: print("mouse check off:", e)      # drops still work, aimed by the page alone

    icon = os.path.join(HERE, "ui", "icon.ico" if sys.platform.startswith("win") else "icon.png")   # Windows only takes .ico
    webview.start(ready, private_mode=True, icon=icon if os.path.exists(icon) else None)
    core.hang_up(); core.history.close()


if __name__ == "__main__":
    main()

"""History: every file this computer caught and dropped, by who and when (the phone app's History, on a computer).
The list lives only in this user's settings folder and is never sent anywhere. Clearing it never touches the files."""
import json, os, threading, time, uuid

MAX = 5000
SAME = 600_000      # ms: fetched or sent again within ten minutes is still one line
EXT = {
    "Apps": "apk",
    "Photos": "jpg jpeg png webp heic heif gif bmp avif tif tiff svg",
    "Videos": "mp4 mkv mov 3gp webm avi m4v mpg mpeg ts",
    "Music": "mp3 m4a aac ogg wav flac opus amr mid wma",
}
KINDS = {e: k for k, v in EXT.items() for e in v.split()}


def kind(name): return KINDS.get(os.path.splitext(name)[1][1:].lower(), "Files")


def app(name):
    """an app's parts ("WhatsApp+config.arm64.apk") share this name"""
    n = name.split("+")[0]
    return n[:-4] if n.lower().endswith(".apk") else n


class History:
    def __init__(self, path):
        self.path, self.lock, self.pen, self.owed = path, threading.RLock(), threading.Lock(), None
        self._line = (-1, "")
        self.v = 0                       # bumps on every change, so an open list knows to look again
        self.items = self._read()

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f: got = json.load(f)
            return [i for i in got if isinstance(i, dict) and isinstance(i.get("p"), str) and isinstance(i.get("n"), str) and isinstance(i.get("t"), int) and i.get("i")][:MAX]
        except FileNotFoundError: return []
        except (OSError, ValueError):
            try: os.replace(self.path, self.path + ".bad")      # unreadable: keep it aside instead of writing over it
            except OSError: pass
            return []

    def add(self, path, name, size, who, out):
        path, who, now = os.path.abspath(path), str(who or "Someone"), int(time.time() * 1000)
        with self.lock:
            self.items = ([{"i": uuid.uuid4().hex[:12], "p": path, "n": name, "b": int(size), "f": who, "t": now, "o": 1 if out else 0}] +
                          [i for i in self.items if not (i["p"] == path and bool(i.get("o")) == bool(out) and (not out or i["f"] == who and now - i["t"] < SAME))])[:MAX]
            self.v += 1
            if self.owed: return
            self.owed = threading.Timer(0.7, self.save); self.owed.daemon = True; self.owed.start()      # once per burst, not once per file

    def save(self):
        with self.pen:
            with self.lock: self.owed, items = None, list(self.items)
            try:
                if not items:
                    if os.path.exists(self.path): os.remove(self.path)
                    return
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                fd = os.open(self.path + ".part", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # who you share with is nobody else's business
                with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(items, f, ensure_ascii=False)
                os.replace(self.path + ".part", self.path)                                            # whole or not at all
            except OSError: pass

    def close(self):
        """the window is closing: don't lose the last second"""
        if self.owed: self.owed.cancel(); self.save()

    def clear(self):
        with self.lock: self.items = []; self.v += 1
        self.save()

    def get(self, iid):
        with self.lock: return next((i for i in self.items if i["i"] == iid), None)

    def view(self):
        with self.lock: items = list(self.items)
        return [{"i": i["i"], "n": i["n"], "b": i["b"], "f": i["f"], "t": i["t"], "o": i.get("o", 0), "k": kind(i["n"]), "a": app(i["n"]) if kind(i["n"]) == "Apps" else ""} for i in items]

    def line(self):
        """the newest batch in a few words, for the window: "3 photos to Bright" """
        if self._line[0] == self.v: return self._line[1]          # asked twice a second: worked out once per change
        with self.lock: items, v = list(self.items), self.v
        self._line = (v, self._say(items)); return self._line[1]

    @staticmethod
    def _say(items):
        if not items: return ""
        z, b = items[0], []
        for i in items:
            if z["t"] - i["t"] >= SAME: break
            if i["f"] == z["f"] and i.get("o") == z.get("o"): b.append(i)          # a drop to two devices at once lands in turns
        ks = {kind(i["n"]) for i in b}; k = ks.pop() if len(ks) == 1 else "Files"
        n = len({app(i["n"]) if kind(i["n"]) == "Apps" else i["i"] for i in b})          # an app and its parts are one thing
        what = (app(z["n"]) if k == "Apps" else z["n"]) if n == 1 else f"{n} " + {"Apps": "apps", "Photos": "photos", "Videos": "videos", "Music": "songs"}.get(k, "files")
        return what + (" to " if z.get("o") else " from ") + z["f"]

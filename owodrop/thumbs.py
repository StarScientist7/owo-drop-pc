"""Small pictures for the History list. Linux: the system's own picture loader (and thumbnails the file manager already made,
videos too). Windows: Pillow. Neither there, or a file they can't read: None, and the list shows a coloured badge."""
import base64, hashlib, os, sys, threading
from collections import OrderedDict
from history import kind

SIDE, BIG = 96, 80 * 1048576
_got, _lock = OrderedDict(), threading.Lock()


def _made(path):
    """a thumbnail the file manager already made, if it is still about this version of the file"""
    if not sys.platform.startswith("linux"): return None
    from gi.repository import GLib
    name = hashlib.md5(GLib.filename_to_uri(path, None).encode()).hexdigest() + ".png"
    root = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "thumbnails")
    for size in ("normal", "large"):
        p = os.path.join(root, size, name)
        if os.path.exists(p) and os.path.getmtime(p) >= os.path.getmtime(path): return p
    return None


def _draw(path):
    k = kind(path)
    if k not in ("Photos", "Videos"): return None
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
    except (ImportError, ValueError): GdkPixbuf = None
    if GdkPixbuf:
        src = _made(path)
        if not src:
            if k == "Videos" or os.path.getsize(path) > BIG: return None
            src = path
        b = GdkPixbuf.Pixbuf.new_from_file_at_scale(src, SIDE * 2, SIDE * 2, True)
        b = b.apply_embedded_orientation() or b
        ok, data = b.save_to_bufferv("png" if b.get_has_alpha() else "jpeg", [], [])
        return ("data:image/%s;base64," % ("png" if b.get_has_alpha() else "jpeg")) + base64.b64encode(data).decode() if ok else None
    if k == "Videos" or os.path.getsize(path) > BIG: return None
    try: from PIL import Image, ImageOps
    except ImportError: return None
    import io
    with Image.open(path) as im:
        im.draft("RGB", (SIDE * 2, SIDE * 2)); im = ImageOps.exif_transpose(im).convert("RGB"); im.thumbnail((SIDE * 2, SIDE * 2))
        out = io.BytesIO(); im.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


def thumb(path):
    try: key = (path, os.path.getmtime(path))
    except OSError: return None
    with _lock:
        if key in _got: _got.move_to_end(key); return _got[key]
    try: t = _draw(path)
    except Exception: t = None                # a broken or odd picture is no reason to break the list
    with _lock:
        _got[key] = t
        while len(_got) > 600: _got.popitem(last=False)
    return t

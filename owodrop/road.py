"""The fast lane: for one big drop this computer hops onto the phone's own 5 GHz Wi-Fi, then comes back to its own.
Through a router every file crosses the air twice; straight from the phone it doesn't (60 MB in 5 s against minutes, measured 2026-12).
Linux: NetworkManager. The way back is written down before leaving, so even after a crash the next start brings the old Wi-Fi back."""
import os, re, shutil, subprocess, sys, threading, time

NAME = "OWO DROP fast lane"
PHONE = "192.168.49.1"            # every Android phone has this address on its own network
_lock = threading.Lock()


def _nm(*a, wait=20):
    r = subprocess.run(["nmcli", *a], capture_output=True, text=True, timeout=wait + 10, env={**os.environ, "LC_ALL": "C"})
    return r.stdout if r.returncode == 0 else None


def _cells(line): return [c.replace("\\:", ":").replace("\\\\", "\\") for c in re.split(r"(?<!\\):", line)]


def look():
    """(Wi-Fi device, uuid of the Wi-Fi it is on or "") when the fast lane is worth it here, else None"""
    # shortcut: Linux only. Windows (netsh) needs a real Windows PC with Wi-Fi to test on, until then it uses the router as before
    if not sys.platform.startswith("linux") or not shutil.which("nmcli"): return None
    try:
        for l in (_nm("-t", "-f", "DEVICE,TYPE,STATE", "dev") or "").splitlines():
            c = _cells(l)
            if len(c) < 3 or c[1] != "wifi" or c[2] in ("unavailable", "unmanaged"): continue
            if "yes" not in (_nm("-t", "-f", "WIFI-PROPERTIES.5GHZ", "dev", "show", c[0]) or ""): return None
            on = [_cells(x) for x in (_nm("-t", "-f", "IN-USE,FREQ,SSID", "dev", "wifi", "list", "ifname", c[0], "--rescan", "no") or "").splitlines()]
            if any(x[0] == "*" and int(re.sub(r"\D", "", x[1]) or 0) >= 4900 for x in on if len(x) > 1): return None     # already on 5 GHz: the detour costs more than it gives
            up = [_cells(x) for x in (_nm("-t", "-f", "UUID,TYPE,DEVICE", "con", "show", "--active") or "").splitlines()]
            return c[0], next((x[0] for x in up if len(x) > 2 and "wireless" in x[1] and x[2] == c[0]), "")
    except (OSError, subprocess.SubprocessError, ValueError): pass
    return None


def good(ssid, key): return bool(re.fullmatch(r"DIRECT-[a-z]{2}-OWO [A-Za-z0-9 '._-]{1,14}", ssid or "") and re.fullmatch(r"[a-z0-9]{8,63}", key or ""))


def join(ssid, key, keep):
    """onto the phone's network. keep(uuid) remembers the way back first. True = in; False = back where we were"""
    if not good(ssid, key): return False
    with _lock:
        at = look()
        if not at: return False
        dev, old = at; keep(old or "-")
        try:
            _nm("con", "delete", "id", NAME)
            # "save no": it lives in memory only, a restart of the computer forgets it. never-default: a cable keeps carrying the internet
            if _nm("con", "add", "save", "no", "type", "wifi", "ifname", dev, "con-name", NAME, "ssid", ssid, "autoconnect", "no",
                   "wifi.powersave", "2", "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", key, "ipv4.never-default", "yes", "ipv6.method", "disabled") is not None:
                for _ in range(3):
                    _nm("dev", "wifi", "rescan", "ifname", dev, "ssid", ssid); time.sleep(1.5)
                    if _nm("-w", "12", "con", "up", "id", NAME, "ifname", dev) is not None: return True
        except (OSError, subprocess.SubprocessError): pass
    back(old, keep); return False


def back(old, keep):
    """home again; safe to call twice"""
    with _lock:
        try:
            _nm("con", "delete", "id", NAME)            # also leaves it
            if old and old != "-":
                for _ in range(3):
                    if _nm("-w", "20", "con", "up", "uuid", old) is not None: break
                    time.sleep(2)
        except (OSError, subprocess.SubprocessError): pass
        keep("")

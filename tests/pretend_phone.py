"""a pretend phone on 127.0.0.N: says hello, answers offers, takes files. mode: yes|no|quiet|slow"""
import hashlib, json, os, socket, threading, time, http.client
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
class Phone:
    def __init__(s, n, name, mode="yes", kind="phone", caps=("text",), fail=()):
        s.ip = f"127.0.0.{n}"; s.name, s.mode, s.kind, s.caps, s.fail = name, mode, kind, caps, set(fail); s.id = hashlib.md5(name.encode()).hexdigest(); s.got, s.offers, s.on = {}, {}, True; s.cut = 0
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def j(self, c, o): b = json.dumps(o).encode(); self.send_response(c); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_POST(self): o = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); i = str(len(s.offers)); s.offers[i] = o; self.j(200, {"id": i})
            def do_GET(self): self.j(200, {"state": {"yes": "yes", "slow": "yes", "no": "no", "quiet": "wait"}[s.mode]})
            def do_PUT(self):
                _, _, oid, k = self.path.split("/"); n = int(self.headers["Content-Length"]); f = s.offers[oid]["files"][int(k)]; h = hashlib.sha256(); g = 0
                if f["name"] in s.fail: return self.j(500, {})
                while g < n:
                    b = self.rfile.read(min(65536, n - g))
                    if not b: s.cut += 1; return
                    h.update(b); g += len(b)
                    if s.mode == "slow": time.sleep(0.03)
                s.got[f["name"]] = h.hexdigest(); self.j(200, {})
        s.srv = ThreadingHTTPServer((s.ip, 0), H); s.port = s.srv.server_address[1]; threading.Thread(target=s.srv.serve_forever, daemon=True).start()
        s.u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.u.bind((s.ip, 0)); threading.Thread(target=s.hello, daemon=True).start()
    def hello(s):
        while True:
            if s.on: s.u.sendto(json.dumps({"owo": "drop", "v": 1, "kind": s.kind, "id": s.id, "name": s.name, "port": s.port, "caps": list(s.caps)}).encode(), ("127.0.0.1", 48080))
            time.sleep(1)
    def req(s, m, p, b=None):
        c = http.client.HTTPConnection("127.0.0.1", 48081, timeout=20, source_address=(s.ip, 0)); c.request(m, p, body=b); r = c.getresponse(); d = r.read(); c.close(); return r.status, json.loads(d or b"{}")
    def drop(s, files):
        """files: [(name, bytes)]"""
        _, j = s.req("POST", "/api/offer", json.dumps({"from": s.name, "id": s.id, "files": [{"name": n, "size": len(b)} for n, b in files]}).encode()); s.oid = j["id"]
        for _ in range(100):
            st = s.req("GET", "/api/offer/" + s.oid)[1]["state"]
            if st != "wait": break
            time.sleep(0.1)
        return [s.req("PUT", f"/up/{s.oid}/{i}", b)[0] for i, (_, b) in enumerate(files)] if st == "yes" else st

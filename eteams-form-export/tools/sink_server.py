# -*- coding: utf-8 -*-
"""Local-only file sink for eteams form export. Listens on 127.0.0.1 only.
Writes under ../raw relative to this file. Endpoints: GET /ping, GET /get?path=, POST /save?name=, POST /append?name=
"""
import os, sys, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "raw")
os.makedirs(BASE, exist_ok=True)


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")

    def log_message(self, *a):
        pass

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def _safe(self, name):
        safe = os.path.normpath(name).replace("..", "_").lstrip("/\\")
        return os.path.join(BASE, safe)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/ping":
            self.send_response(200); self._cors(); self.send_header("Content-Type", "text/plain"); self.end_headers()
            self.wfile.write(b"pong"); return
        if u.path == "/get":
            p = self._safe(q.get("path", [""])[0])
            if os.path.isfile(p):
                data = open(p, "rb").read()
                self.send_response(200); self._cors(); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
                self.wfile.write(data); return
            self.send_response(404); self._cors(); self.end_headers(); return
        self.send_response(404); self._cors(); self.end_headers()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        try:
            if u.path == "/save":
                p = self._safe(q.get("name", ["unnamed.bin"])[0])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(body)
                self.send_response(200); self._cors(); self.end_headers()
                self.wfile.write(b"ok"); return
            if u.path == "/append":
                p = self._safe(q.get("name", ["log.txt"])[0])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "ab") as f:
                    f.write(body + b"\n")
                self.send_response(200); self._cors(); self.end_headers()
                self.wfile.write(b"ok"); return
        except Exception as e:
            self.send_response(500); self._cors(); self.end_headers()
            self.wfile.write(str(e).encode()); return
        self.send_response(404); self._cors(); self.end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8767
    print("listening 127.0.0.1:%d -> %s" % (port, BASE), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()

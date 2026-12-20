# -*- coding: utf-8 -*-
"""Local-only file sink for capturing read-only API responses from the browser page.
Listens on 127.0.0.1 only; writes plain files under ./raw ; never talks to anything else.
"""
import json, os, sys, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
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

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/ping":
            self.send_response(200); self._cors(); self.send_header("Content-Type", "text/plain"); self.end_headers()
            self.wfile.write(b"pong"); return
        if u.path == "/get":
            root = os.path.dirname(BASE)
            name = q.get("path", [""])[0]
            safe = os.path.normpath(name).replace("..", "_").lstrip("/\\")
            p = os.path.join(root, safe)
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
                name = q.get("name", ["unnamed.bin"])[0]
                safe = os.path.normpath(name).replace("..", "_").lstrip("/\\")
                p = os.path.join(BASE, safe)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(body)
                self.send_response(200); self._cors(); self.end_headers()
                self.wfile.write(b"ok"); return
            if u.path == "/append":
                name = q.get("name", ["log.txt"])[0]
                safe = os.path.normpath(name).replace("..", "_").lstrip("/\\")
                p = os.path.join(BASE, safe)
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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    print("listening 127.0.0.1:%d -> %s" % (port, BASE), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()

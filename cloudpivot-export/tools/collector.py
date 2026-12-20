#!/usr/bin/env python3
"""Local-only collector bridge for CloudPivot read-only export.

Listens on 127.0.0.1:8766. The browser page (https://cloudpivot.example.invalid) posts
JSON payloads here; files are written under cloudpivot-export/collected/.
No database access, no outbound network access.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "collected")
os.makedirs(OUT, exist_ok=True)


def safe_path(rel: str) -> str:
    rel = rel.replace("\\", "/").lstrip("/")
    target = os.path.normpath(os.path.join(OUT, rel))
    if not target.startswith(os.path.normpath(OUT) + os.sep):
        raise ValueError("path escapes collected dir")
    return target


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            body = json.dumps({"ok": True, "out": OUT}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            self.wfile.write(body)
            return
        # serve helper JS from cloudpivot-export/browser
        if u.path == "/get":
            rel = (parse_qs(u.query).get("path") or [""])[0]
            base = os.path.join(ROOT, "browser")
            target = os.path.normpath(os.path.join(base, rel.lstrip("/")))
            if not target.startswith(os.path.normpath(base) + os.sep) or not os.path.isfile(target):
                self.send_error(404)
                return
            with open(target, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self._cors()
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_error(404)

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/save":
            self.send_error(404)
            return
        rel = (parse_qs(u.query).get("path") or [""])[0]
        if not rel:
            self.send_error(400)
            return
        try:
            target = safe_path(rel)
        except ValueError:
            self.send_error(400)
            return
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as f:
            f.write(raw)
        body = json.dumps({"ok": True, "path": rel, "bytes": len(raw)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8766), Handler)
    print("collector listening on http://127.0.0.1:8766 ->", OUT, flush=True)
    srv.serve_forever()

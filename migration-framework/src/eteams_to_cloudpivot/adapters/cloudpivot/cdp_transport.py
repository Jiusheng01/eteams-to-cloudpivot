"""Same-origin CloudPivot API transport backed by the existing logged-in Chrome CDP page.

No token, cookie or Authorization header is ever written to disk or included in exception text.
The Node helper reads the session token from localStorage inside the authorised page context.
"""
from __future__ import annotations
import argparse, base64, json, os, shutil, subprocess, sys
from pathlib import Path
from typing import Any
from ..base import TransportResponse

class TransportError(RuntimeError): pass
class ContractViolation(TransportError): pass

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_HELPER = ROOT / "tools" / "cdp_fetch.mjs"

def _node() -> str:
    for c in (os.environ.get("DSH_NODE"), shutil.which("node"), r"C:/Users/imac/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/node/bin/node.exe"):
        if c and Path(c).exists(): return c
    raise TransportError("node executable not found; set DSH_NODE")

class CdpTransport:
    """Invoke the Node CDP helper with an argv-only subprocess (no shell, no credential args)."""
    def __init__(self, helper: str | Path | None = None, node: str | None = None, timeout: float = 180,
                 target_id: str | None = None):
        self.helper = str(helper or os.environ.get("CLOUDPIVOT_CDP_HELPER") or DEFAULT_HELPER)
        self.node = node or _node()
        self.timeout = timeout
        # When several same-origin tabs exist (admin + isolated non-admin test
        # accounts), never let the helper guess the session.  An explicit CDP
        # target id pins the logged-in page and avoids accidentally sending a
        # write through a lower-privilege test account.
        self.target_id = target_id or os.environ.get("CDP_TARGET_ID")
        self.call_count = 0
        self.network_mutation_count = 0
    def _call(self, payload: dict, timeout: float | None = None) -> dict:
        api = payload.get("api", "")
        if not isinstance(api, str) or not api.startswith("/api/"):
            raise ContractViolation("API path must start with /api/ (no absolute URLs accepted)")
        method = str(payload.get("method", "GET")).upper()
        if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
            raise ContractViolation("unsupported HTTP method")
        self.call_count += 1
        payload = dict(payload)
        if self.target_id:
            payload.setdefault("targetId", self.target_id)
        try:
            cp = subprocess.run([self.node, self.helper], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout or self.timeout, check=False)
        except Exception as e:
            raise TransportError(f"CDP helper failed: {type(e).__name__}: {str(e)[:200]}") from e
        if cp.returncode != 0:
            raise TransportError(f"CDP helper exit {cp.returncode}: {cp.stderr.decode('utf-8','replace')[:500]}")
        try:
            data = json.loads(cp.stdout.decode("utf-8"))
        except Exception as e:
            raise TransportError(f"CDP helper returned non-JSON: {str(e)[:200]}") from e
        if data.get("status", 0) == 0:
            raise TransportError("same-origin fetch failed: " + str(data.get("error", "unknown"))[:500])
        if method != "GET": self.network_mutation_count += 1
        return data
    def request_json(self, method: str, api: str, body: Any = None) -> TransportResponse:
        data = self._call({"method": method, "api": api, "body": body})
        resp_body = data.get("body")
        text = data.get("text")
        return TransportResponse(status=int(data.get("status", 0)), body=resp_body, text=text, content_type=data.get("contentType"), error=data.get("error"))
    def request_bytes(self, method: str, api: str, body: Any = None) -> TransportResponse:
        data = self._call({"method": method, "api": api, "body": body, "binary": True})
        try: raw = base64.b64decode(data.get("base64", ""))
        except Exception as e: raise TransportError("invalid base64 response: " + str(e)) from e
        return TransportResponse(status=int(data.get("status", 0)), body=raw, content_type=data.get("contentType"), error=data.get("error"))

class NullTransport:
    """Dry-run transport: refuses all network calls."""
    def request_json(self, method, api, body=None): raise TransportError("dry-run: network disabled")
    def request_bytes(self, method, api, body=None): raise TransportError("dry-run: network disabled")

def main(argv=None):
    ap = argparse.ArgumentParser(description="Call a /api path via the logged-in Chrome CDP session")
    ap.add_argument("--method", default="GET"); ap.add_argument("api"); ap.add_argument("--body-file"); ap.add_argument("--out-file")
    a = ap.parse_args(argv)
    body = json.loads(Path(a.body_file).read_text(encoding="utf-8")) if a.body_file else None
    r = CdpTransport().request_json(a.method, a.api, body)
    out = {"status": r.status, "body": r.body, "text": r.text}
    if a.out_file: Path(a.out_file).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    else: print(json.dumps(out, ensure_ascii=False))
    return 0 if r.ok() else 2
if __name__ == "__main__": raise SystemExit(main())

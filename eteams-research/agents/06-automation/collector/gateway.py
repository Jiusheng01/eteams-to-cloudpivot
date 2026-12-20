# -*- coding: utf-8 -*-
"""在线只读适配器：通过子进程调用共享网关 tools/eteams_api.mjs（串行 + 文件锁 + 限速 + 白名单 + 落盘）。

本模块自身不直接访问 eteams，不读取/保存 Cookie、Token、请求头；只把 API 路径与请求体交给网关，
再把网关落盘的响应正文读回内存。所有请求在交给网关之前先经 safety.assert_readonly 硬校验。
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Optional

from . import safety


class GatewayError(RuntimeError):
    pass


@dataclass
class ApiRequest:
    id: str
    method: str
    path: str
    body: object = None
    body_type: str = "json"          # json | form
    timeout: int = 30000
    meta: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.method:
            self.method = self.method.upper()
        if self.method == "GET":
            self.body = None

    def validate(self) -> None:
        safety.assert_readonly(self.method, self.path)

    def to_gateway(self) -> dict:
        d = {"id": self.id, "method": self.method, "path": self.path}
        if self.body is not None:
            d["body"] = self.body
            d["bodyType"] = self.body_type
        d["timeout"] = self.timeout
        return d


@dataclass
class ApiResult:
    id: str
    ok: bool
    http_status: int = 0
    code: object = None
    msg: object = None
    file: Optional[str] = None
    text: str = ""
    json: object = None
    error: Optional[str] = None
    attempts: int = 1

    @property
    def envelope_ok(self) -> bool:
        return isinstance(self.json, dict) and self.json.get("code") == 200 and self.json.get("status") is True

    @property
    def data(self):
        if isinstance(self.json, dict):
            return self.json.get("data")
        return None


def _parse_json(text: str):
    try:
        v = json.loads(text)
        return v if isinstance(v, (dict, list)) else None
    except Exception:
        return None


class GatewayClient:
    """受限在线客户端。可注入 runner 以便离线测试（默认 runner = 子进程调用共享网关）。"""

    def __init__(self, gateway_script, research_root, node_bin: str = "node", gap: int = 350,
                 batch_size: int = 25, timeout: int = 1200, runner: Optional[Callable] = None,
                 logger: Optional[Callable[[str], None]] = None, retry_failed: int = 1):
        self.gateway_script = Path(gateway_script)
        self.research_root = Path(research_root)
        self.node_bin = node_bin
        self.gap = int(gap)
        self.batch_size = max(1, int(batch_size))
        self.timeout = int(timeout)
        self.runner = runner or self._subprocess_runner
        self.log = logger or (lambda msg: None)
        self.retry_failed = int(retry_failed)

    # ---------- OS 触点（测试时可替换 runner） ----------
    def _subprocess_runner(self, spec_path: Path, out_dir: Path, tag: str, gap: int) -> dict:
        if not self.gateway_script.exists():
            raise GatewayError(f"gateway script not found: {self.gateway_script}")
        cmd = [self.node_bin, str(self.gateway_script), str(spec_path), "--out", str(out_dir),
               "--gap", str(gap), "--tag", tag]
        proc = subprocess.run(cmd, cwd=str(self.research_root), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=self.timeout)
        if proc.returncode != 0:
            raise GatewayError(f"gateway exit {proc.returncode}: {(proc.stderr or proc.stdout or '')[:800]}")
        out = (proc.stdout or "").strip()
        try:
            return json.loads(out)
        except Exception:
            raise GatewayError(f"gateway returned non-JSON stdout: {out[:400]}")

    # ---------- 结果读取 ----------
    def _read_result(self, out_dir: Path, item: dict, req: ApiRequest, attempts: int = 1) -> ApiResult:
        f = item.get("file")
        fn = None
        if f:
            cand = Path(f)
            fn = cand if cand.is_absolute() else (self.research_root / f)
        if fn is None or not fn.exists():
            return ApiResult(id=req.id, ok=False, http_status=int(item.get("httpStatus") or 0),
                             code=item.get("code"), msg=item.get("msg"), file=str(fn) if fn else None,
                             error="response file missing (gateway error or no output)", attempts=attempts)
        text = fn.read_text(encoding="utf-8", errors="replace")
        js = _parse_json(text)
        gw_err = isinstance(js, dict) and "__gateway_error" in js
        ok = bool(item.get("ok")) and not gw_err
        return ApiResult(id=req.id, ok=ok, http_status=int(item.get("httpStatus") or (js or {}).get("__status") or 0),
                         code=(js or {}).get("code") if isinstance(js, dict) else None,
                         msg=(js or {}).get("msg") if isinstance(js, dict) else None,
                         file=str(fn), text=text, json=js,
                         error=(js or {}).get("__gateway_error") if gw_err else (None if ok else f"HTTP {item.get('httpStatus')}"),
                         attempts=attempts)

    # ---------- 主入口 ----------
    def execute(self, requests: Iterable[ApiRequest], tag: str, out_dir: Path, gap: Optional[int] = None) -> List[ApiResult]:
        reqs = list(requests)
        # 1) 预检：整批硬校验（任何写接口直接抛 WriteEndpointDenied，不产生任何调用）
        for r in reqs:
            r.validate()
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        specs_dir = out_dir.parent / "_specs"
        specs_dir.mkdir(parents=True, exist_ok=True)
        gap = self.gap if gap is None else int(gap)
        results: dict[str, ApiResult] = {}
        ts = time.strftime("%Y%m%d-%H%M%S")

        for bi in range(0, len(reqs), self.batch_size):
            chunk = reqs[bi:bi + self.batch_size]
            spec = {"tag": tag, "outDir": str(out_dir), "requests": [r.to_gateway() for r in chunk]}
            spec_path = specs_dir / f"{tag}-{ts}-{bi // self.batch_size + 1}.json"
            spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
            self.log(f"[gateway] batch {bi // self.batch_size + 1}: {len(chunk)} requests -> {out_dir}")
            try:
                summary = self.runner(spec_path, out_dir, tag, gap)
            except Exception as e:  # 网关异常：整批标记失败，由后续重试处理
                self.log(f"[gateway] batch failed: {e}")
                summary = {"ok": False, "error": str(e), "summary": []}
            by_id = {str(x.get("id")): x for x in (summary.get("summary") or []) if isinstance(x, dict)}
            for r in chunk:
                item = by_id.get(r.id)
                if item is None:
                    results[r.id] = ApiResult(id=r.id, ok=False, error=summary.get("error") or "gateway summary missing id")
                else:
                    results[r.id] = self._read_result(out_dir, item, r)

        # 2) 失败重试（逐个单发，避免整批重放）
        if self.retry_failed > 0:
            for r in reqs:
                cur = results[r.id]
                if cur.ok:
                    continue
                for attempt in range(2, self.retry_failed + 2):
                    spec = {"tag": f"{tag}-retry", "outDir": str(out_dir), "requests": [r.to_gateway()]}
                    spec_path = specs_dir / f"{tag}-{ts}-retry-{r.id}-{attempt}.json"
                    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
                    self.log(f"[gateway] retry {r.id} attempt {attempt}")
                    try:
                        summary = self.runner(spec_path, out_dir, f"{tag}-retry", gap)
                        items = summary.get("summary") or []
                        if items:
                            cur = self._read_result(out_dir, items[0], r, attempts=attempt)
                        else:
                            cur = ApiResult(id=r.id, ok=False, error=summary.get("error") or "empty retry summary", attempts=attempt)
                    except Exception as e:
                        cur = ApiResult(id=r.id, ok=False, error=str(e), attempts=attempt)
                    results[r.id] = cur
                    if cur.ok:
                        break
                time.sleep(0)

        return [results[r.id] for r in reqs]


def make_client(paths, gap: int = 350, batch_size: int = 25, runner=None, logger=None) -> GatewayClient:
    return GatewayClient(paths.gateway_script, paths.research_root, node_bin=paths.node_bin,
                         gap=gap, batch_size=batch_size, runner=runner, logger=logger)

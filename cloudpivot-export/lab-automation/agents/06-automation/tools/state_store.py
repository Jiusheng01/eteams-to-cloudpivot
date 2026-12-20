"""Local JSON checkpoint/idempotency store for future authorized experiment runs (stdlib only)."""
from __future__ import annotations
import json, os, tempfile
from pathlib import Path
from . import jsonnorm

class StateStore:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {"schemaVersion":"1.0.0","runs":{}}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="state-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    def key(self, plan_id, plan_digest, batch_id):
        return f"{plan_id}:{plan_digest}:{batch_id}"
    def is_done(self, key):
        return self.data.get("runs", {}).get(key, {}).get("status") == "completed"
    def mark(self, key, status, detail=None):
        r = self.data.setdefault("runs", {}).setdefault(key, {})
        r["status"] = status
        r["updatedAt"] = jsonnorm.now_iso()
        if detail is not None: r["detail"] = detail
        self.save()
        return r
    def resume_point(self, plan_id, plan_digest, batch_ids):
        return [b for b in batch_ids if not self.is_done(self.key(plan_id, plan_digest, b))]

import json
from pathlib import Path
p=Path(r"D:\奥哲迁移\自动化\migration-framework\experiments\full-coverage\EXP-COV-CTRL-001\verify_raw\perm_detail_wq.json")
j=json.loads(p.read_text(encoding="utf-8")); print("status",j["status"],"errcode",j["body"].get("errcode"),"errmsg",j["body"].get("errmsg")); d=j["body"].get("data") or {}; print("keys",list(d)[:60]); print({k:(str(v)[:200]) for k,v in d.items() if isinstance(v,(str,int,float,bool)) or v is None})

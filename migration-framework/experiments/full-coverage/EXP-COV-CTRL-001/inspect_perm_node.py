import json
from pathlib import Path
p=Path(r"D:\奥哲迁移\自动化\migration-framework\experiments\full-coverage\EXP-COV-CTRL-001\verify_raw\group_wq.json")
j=json.loads(p.read_text(encoding="utf-8"))["body"]["data"]
for n in j.get("dataPermissionGroups",[]):
 if n.get("schemaCode")=="lab_cov_ctrl_01": print(json.dumps(n,ensure_ascii=False,indent=2)[:8000])

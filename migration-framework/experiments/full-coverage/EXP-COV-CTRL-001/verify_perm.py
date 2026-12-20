import json
from pathlib import Path
p=Path(r"D:\奥哲迁移\自动化\migration-framework\experiments\full-coverage\EXP-COV-CTRL-001\verify_raw\group_wq.json")
j=json.loads(p.read_text(encoding="utf-8"))["body"]["data"]
n=next(x for x in j["dataPermissionGroups"] if x.get("schemaCode")=="lab_cov_ctrl_01")
print(json.dumps({k:n.get(k) for k in ["visible","creatable","editable","deletable","dataPermissionType","propertityPermissionGroups"]},ensure_ascii=False)[:800])
a=json.loads(n["attribute"]); print("view add",[b["enabled"] for b in a["customButtonViewPerm"][0]["customBtns"] if b["code"]=="ADD"],"form submit",[b["enabled"] for b in a["customButtonFormPerm"][0]["customBtns"] if b["code"]=="SUBMIT"])

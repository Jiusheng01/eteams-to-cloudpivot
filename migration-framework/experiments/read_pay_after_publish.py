import sys,json
from pathlib import Path
sys.path.insert(0,str(Path("migration-framework/src").resolve()))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); r=tr.request_json("GET","/api/api/app/bizsheet/get?schemaCode=lab_rel_pay&sheetCode=lab_rel_pay",None)
Path("migration-framework/artifacts/runs/RUN-20261219-APP-PUBLISH/pay-after-partial-publish.json").write_text(json.dumps(r.body,ensure_ascii=False,indent=2),encoding="utf-8")
d=r.body.get("data",{}); print("published",d.get("published"),"tt",d.get("modifiedTime")); print("keys",list(d.keys())[:80]); print("lengths",{k:len(str(v)) for k,v in d.items() if isinstance(v,str) and len(str(v))>100}); print("ownerDeptQueryCode in payload","ownerDeptQueryCode" in json.dumps(d))

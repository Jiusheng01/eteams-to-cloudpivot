import sys,json
from pathlib import Path
sys.path.insert(0,str(Path("migration-framework/src").resolve()))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); r=tr.request_json("GET","/api/api/app/bizsheet/get?schemaCode=lab_rel_pay&sheetCode=lab_rel_pay",None); print(r.status,r.body.get("errcode")); Path("migration-framework/artifacts/runs/RUN-20261219-APP-PUBLISH/before-cleanup-pay.json").write_text(json.dumps(r.body,ensure_ascii=False,indent=2),encoding="utf-8"); d=r.body["data"]; print("keys",len(json.loads(d["draftAttributesJson"])),"published",d.get("published"))
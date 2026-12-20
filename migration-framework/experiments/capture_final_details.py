import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); out={"sheets":{},"workflow":{}}
for sc in ["lab_rel_contract","lab_rel_pay","lab_rel_bpay","lab_rel_invoice","lab_rel_refund"]:
    r=tr.request_json("GET",f"/api/api/app/bizsheet/get?schemaCode={sc}&sheetCode={sc}",None); print(sc,r.status,r.body.get("errcode")); out["sheets"][sc]=r.body
for api in ["/api/api/workflow/get_draft?workflowCode=lab_wf0_min","/api/api/workflow/get_header?workflowCode=lab_wf0_min","/api/api/workflow/list?schemaCode=lab_wf0_model"]:
    r=tr.request_json("GET",api,None); print(api,r.status,r.body.get("errcode")); out["workflow"][api]=r.body
p=Path("migration-framework/artifacts/runs/RUN-20261219-0004-V2-REL/final-details.json"); p.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8"); print("wrote",p.stat().st_size)
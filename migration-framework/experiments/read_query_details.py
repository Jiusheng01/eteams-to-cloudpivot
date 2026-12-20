import sys,json
from pathlib import Path
sys.path.insert(0,str(Path("migration-framework/src").resolve()))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); out={}
for sc in ["lab_rel_contract","lab_rel_pay","lab_rel_invoice","lab_rel_refund"]:
 u=f"/api/api/app/query/get?schemaCode={sc}&code={sc}&clientType=PC&viewSource=false&formCode={sc}"
 r=tr.request_json("GET",u,None); out[sc]={"status":r.status,"body":r.body}; print(sc,r.status,(r.body or {}).get("errcode"), str((r.body or {}).get("data"))[:200])
Path("migration-framework/artifacts/runs/RUN-20261219-0004-V2-REL/query-detail-readonly.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
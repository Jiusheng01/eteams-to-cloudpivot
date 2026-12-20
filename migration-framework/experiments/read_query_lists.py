import sys,json
from pathlib import Path
sys.path.insert(0,str(Path("migration-framework/src").resolve()))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
tr=CdpTransport(); out={}
for sc in ["lab_rel_contract","lab_rel_pay","lab_rel_invoice","lab_rel_refund"]:
 r=tr.request_json("GET",f"/api/api/app/query/list?schemaCode={sc}",None); out[sc]={"status":r.status,"errcode":(r.body or {}).get("errcode"),"data":r.body.get("data") if isinstance(r.body,dict) else None}; print(sc,r.status,(r.body or {}).get("errcode"),str((r.body or {}).get("data"))[:300])
Path("migration-framework/artifacts/runs/RUN-20261219-0004-V2-REL/query-list-readonly.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
R=Path(__file__).resolve().parents[1]; RD=R/"artifacts/runs/RUN-20261219-0004-V2-REL"
before=json.loads((RD/"query-detail-readonly.json").read_text(encoding="utf-8"))
before.update(json.loads((RD/"query-detail-before-columns2.json").read_text(encoding="utf-8")))
after=json.loads((RD/"query-detail-after-columns.json").read_text(encoding="utf-8"))
src=json.loads((R/"artifacts/source-ir/forms/biaoge/7962678682880711187.json").read_text(encoding="utf-8"))
panels={p["name"]:p for p in src.get("relatedPanels") or []}
mapping={"收款记录":"lab_rel_pay","批量收款记录":"lab_rel_bpay","开票记录":"lab_rel_invoice","退款记录":"lab_rel_refund"}
control_map={"收款记录":"lab_rel_c_q_pay_main","批量收款记录":"lab_rel_c_q_bpay_sub","开票记录":"lab_rel_c_q_invoice_main","退款记录":"lab_rel_c_q_refund_cand"}
forms=json.loads((RD/"final-details.json").read_text(encoding="utf-8"))
contract_da=json.loads(forms["sheets"]["lab_rel_contract"]["data"]["draftAttributesJson"])
rows=[]
for panel_name,sc in mapping.items():
    b=before[sc].get("body",{}).get("data") or {}
    a=after[sc].get("body",{}).get("data") or {}
    src_titles=[c["title"] for c in (panels.get(panel_name) or {}).get("displayColumns") or []]
    bcols=[c.get("propertyCode") for c in (b.get("queryColumns") or [])]
    acols=[c.get("propertyCode") for c in (a.get("queryColumns") or [])]
    atitles=[c.get("name") for c in (a.get("queryColumns") or [])]
    ck=control_map[panel_name]; ctl=contract_da.get(ck) or {}; copts=ctl.get("options") or {}
    rows.append({"sourcePanel":panel_name,"targetQuerySchema":sc,"sourceFormId":(panels.get(panel_name) or {}).get("targetFormId"),"sourceDisplayTitles":src_titles,"beforeColumnCodes":bcols,"afterColumnCodes":acols,"afterColumnTitles":atitles,"listCode":a.get("code"),"listCodeMatchesDefaultQuery":(a.get("code")==sc),"linked90Control":ck,"controlListCode":copts.get("listCode"),"controlListCodeMatches":(copts.get("listCode")==sc),"sixColumnCount":len(acols)==6,"titlesMatchSource":atitles==src_titles,"runtimeVerified":False})
out={"schemaVersion":"1.0.0","generatedAt":datetime.now().astimezone().isoformat(),"readOnly":True,"evidence":["artifacts/runs/RUN-20261219-0004-V2-REL/query-detail-readonly.json","artifacts/runs/RUN-20261219-0004-V2-REL/query-detail-before-columns2.json","artifacts/runs/RUN-20261219-0004-V2-REL/query-detail-after-columns.json","artifacts/runs/RUN-20261219-QUERY-DISPLAY/ops/OP-QC01.json","artifacts/source-ir/forms/biaoge/7962678682880711187.json"],"operations":[{"id":"OP-QC01..04","status":"completed","evidence":"artifacts/runs/RUN-20261219-QUERY-DISPLAY","readback":"6 columns each"},{"id":"OP-Q01","status":"completed","evidence":"artifacts/runs/RUN-20261219-QUERY-COLUMN"},{"id":"source-panels","status":"modelled","evidence":"artifacts/source-ir/forms/biaoge/7962678682880711187.json"}],"rows":rows,"summary":{"panels":4,"configured":sum(1 for r in rows if r['sixColumnCount'] and r['titlesMatchSource']),"sixColumns":sum(1 for r in rows if r['sixColumnCount']),"titlesMatchSource":sum(1 for r in rows if r['titlesMatchSource']),"listCodeMatch":sum(1 for r in rows if r['listCodeMatchesDefaultQuery']),"linked90ControlMatch":sum(1 for r in rows if r['controlListCodeMatches']),"runtimeVerified":0,"importVerified":0},"conclusion":"The four source SubTableControl panels are now modelled in Source IR and their display-column titles are reflected in four target default queries via query/update. This is structural/save+readback verified (L3) only; runtime filter/result equivalence and publish remain unverified.","remainingGaps":["Association result sets at runtime (matching/zero/empty) not tested","Query filter expressions not equivalent/verified","C2 subtable fieldCode path unresolved","View/form publish not performed"]}
(R/"reports/QUERY_LIST_CONFIRMATION.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(out["summary"],ensure_ascii=False))

import copy, hashlib, json, uuid
from pathlib import Path
R=Path(__file__).resolve().parents[1]
qdata=json.loads((R/"artifacts/runs/RUN-20261219-0004-V2-REL/query-detail-before-columns2.json").read_text(encoding="utf-8"))
snap=json.loads((R/"artifacts/runs/RUN-20261219-0004-V2-REL/final.json").read_text(encoding="utf-8"))["snapshot"]
specs={
 "lab_rel_pay": [("creater","提交人"),("createdTime","提交时间"),("sequenceStatus","审批状态"),("lab_rel_p_date","到款时间"),("lab_rel_p_amount","到账金额"),("lab_rel_p_received","核收金额")],
 "lab_rel_bpay": [("creater","提交人"),("createdTime","提交时间"),("sequenceStatus","审批状态"),("lab_rel_bp_date","到款时间"),("lab_rel_bp_amount","到账金额"),("lab_rel_bp_received","核收金额")],
 "lab_rel_invoice": [("creater","提交人"),("sequenceStatus","审批状态"),("lab_rel_i_unit","开票单位"),("lab_rel_i_type","类型"),("lab_rel_i_date","开票日期"),("lab_rel_i_no","发票号码")],
 "lab_rel_refund": [("creater","提交人"),("createdTime","提交时间"),("sequenceStatus","审批状态"),("lab_rel_r_payee","实际收款人"),("lab_rel_r_reason","退款/支出原因"),("lab_rel_r_amount","退款/支出金额")],
}
ops=[]
for idx,(sc,pairs) in enumerate(specs.items(),1):
    q=qdata[sc]["body"]["data"]
    existing={c.get("propertyCode"):c for c in (q.get("queryColumns") or [])}
    props={p.get("code"):p for p in (snap.get("properties",{}).get(sc) or [])}
    base=copy.deepcopy(existing.get("creater") or next(iter(existing.values())))
    cols=[]
    for sortkey,(code,title) in enumerate(pairs,1):
        col=copy.deepcopy(existing.get(code) or base)
        prop=props.get(code) or {}
        col.update({
            "id": existing.get(code,{}).get("id") or uuid.uuid4().hex,
            "name": title, "name_i18n": json.dumps({"zh":title},ensure_ascii=False),
            "propertyCode": code, "propertyType": prop.get("propertyType",0),
            "isDefaultProperty": bool(prop.get("defaultProperty",False)),
            "queryId": q["id"], "schemaCode": sc, "sortKey": sortkey,
            "schemaAlias": existing.get(code,{}).get("schemaAlias") or base.get("schemaAlias") or sc,
            "propertyAlias": code, "clientType":"PC", "displayFormat":2, "width":"162",
            "unit":None, "sumType":None, "relativeSchemaCode":None, "childColumns":None,
            "syncDefaultFormat":False, "displayFields":None, "queryLevel":1,
            "options":None, "visible":True, "virtualField":False, "enableEncrypt":False,
            "autoFilled":False, "i18nMessage":title,
        })
        if not col.get("queryId"): col["queryId"]=q["id"]
        cols.append(col)
    getapi=f"/api/api/app/query/get?schemaCode={sc}&code={sc}&clientType=PC&viewSource=false&formCode={sc}"
    expect=[{"jsonPointer":"/data/queryColumns","lengthEquals":6}]+[{"jsonPointer":"/data/queryColumns","anyItemField":"propertyCode","equals":c} for c,_ in pairs]
    op={"id":f"OP-QC{idx:02d}","experimentId":"REL-5-02","batchId":"REL-5","sourcePlanId":"QUERY-DISPLAY-COLUMNS-2026-12-19","title":f"Set exact 6 relation display columns for {sc}","kind":"write.query.update","api":"/api/api/app/query/update","method":"POST","targetResourceCode":f"query:{sc}:{sc}","dependsOn":[],"plannedRequestCount":1,"requestBodyHydration":{"mode":"get_data_plus_overrides","getApi":getapi,"dataPointer":"/data","overrides":{"queryColumns":cols}},"readback":[{"api":getapi,"method":"GET","expect":expect}],"assertions":[{"id":f"QCOL-{idx:02d}","statement":"query/update 200/errcode0 and exact six ordered propertyCodes persisted","checkType":"readback"}],"onFailure":"stop_and_preserve","validationStatus":"not_verified","designStatus":"designed_after_single_column_probe","evidence":["reports/QUERY_LIST_CONFIRMATION.json","cloudpivot-export/tools/probe/72111.js#/api/app/query/update"],"notes":"Exact display columns derived from source SubTableControl displayColumns titles; only lab-owned default query configuration; no publish."}
    ops.append(op)
plan={"schemaVersion":"1.0.0","planId":"QUERY-DISPLAY-COLUMNS-2026-12-19","appCode":"cplab_exp_01","status":"standing_authorized_lab_only","executed":False,"authorizationScope":{"allowedOperationIds":[o["id"] for o in ops]},"operations":ops}
canon=json.dumps({"appCode":plan["appCode"],"operations":plan["operations"]},ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
sha=hashlib.sha256(canon).hexdigest(); plan["planSha256"]=sha
(R/"experiments/QUERY_DISPLAY_PLAN.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
(R/"experiments/QUERY_DISPLAY_AUTHORIZATION.json").write_text(json.dumps({"schemaVersion":"1.0.0","confirmed":True,"appCode":"cplab_exp_01","approvedPlanSha256":sha,"approvedOperationIds":[o["id"] for o in ops],"basis":"用户 v3.0.0-alpha 长期授权：仅 cplab_exp_01 内视图/列表配置自主实验。基于只读确认：默认 query 仅 4 系统列；另已单变量证明 query/update 可增加列。本计划将四个实验表的默认显示列配置为与源端 SubTableControl 六列语义一致；不发布。","scope":"cplab_exp_01 only"},ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({"sha":sha,"ops":[(o["id"],o["targetResourceCode"],len(o["requestBodyHydration"]["overrides"]["queryColumns"])) for o in ops]},ensure_ascii=False))

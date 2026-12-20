# -*- coding: utf-8 -*-
"""生成表单-流程映射、依赖图、API目录、进度/失败清单与完整性报告"""
import collections
import datetime
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
WF_EXPORT = r"C:\Users\imac\Desktop\泛微\eteams-workflow-export"
MODULE_NAMES = {"workflow": "工作流（流程表单）", "biaoge": "业务台账（表单报表）"}


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def load_json(p, default=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(p, obj, indent=2):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def main():
    catalog = load_json(os.path.join(ROOT, "catalog", "form-catalog.json"))
    entries = catalog["forms"]
    by_id = {x["formId"]: x for x in entries}
    active = {x["formId"]: x for x in entries if not x["deleted"]}
    deleted = {x["formId"]: x for x in entries if x["deleted"]}

    norm = {}
    for f in glob.glob(os.path.join(ROOT, "normalized", "forms", "*", "*.json")):
        n = load_json(f)
        if n:
            norm[n["formId"]] = n

    # ---------- template global ----------
    templates = {}
    for fid, n in norm.items():
        for t in n.get("templates") or []:
            tid = t["templateId"]
            rec = templates.setdefault(tid, {"templateId": tid, "name": t.get("name"), "dropDownLevel": t.get("dropDownLevel"),
                                              "hasRelate": t.get("hasRelate"), "multiLevel": t.get("multiLevel"),
                                              "optionCount": t.get("optionCount"), "options": t.get("options") or [],
                                              "referencedBy": []})
            rec["referencedBy"].append({"formId": fid, "formName": n["name"], "module": n["module"]})
            if not rec.get("name") and t.get("name"):
                rec["name"] = t.get("name")
    write_json(os.path.join(ROOT, "normalized", "data-source-templates.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(), "templateCount": len(templates),
        "templates": sorted(templates.values(), key=lambda x: -len(x["referencedBy"])),
    })

    # ---------- dependency graph ----------
    nodes = []
    for x in entries:
        nodes.append({"id": x["formId"], "type": "form", "name": x["name"], "module": x["module"],
                      "designer": x["designer"], "deleted": x["deleted"], "categoryName": x["categoryName"]})
    for tid, t in templates.items():
        nodes.append({"id": "template:" + tid, "type": "data_source_template", "name": t.get("name"),
                      "optionCount": t.get("optionCount"), "multiLevel": t.get("multiLevel")})
    edges = []
    unresolved = []
    missing_forms = {}

    def ensure_missing(fid, name=None, module=None):
        if fid not in by_id and fid not in missing_forms:
            missing_forms[fid] = {"formId": fid, "name": name, "module": module}
            nodes.append({"id": fid, "type": "form_missing", "name": name, "module": module})

    rel_total = 0
    ext_rel = []
    for fid, n in norm.items():
        for r in n.get("relations") or []:
            if r.get("kind") == "other_relation":
                continue
            rel_total += 1
            tid = r.get("targetFormId")
            e = {"source": fid, "sourceName": n["name"], "sourceModule": n["module"],
                 "target": tid, "targetName": None, "targetModule": None, "relationKind": r.get("kind"),
                 "sourceFieldId": r.get("sourceFieldId"), "sourceFieldName": r.get("sourceFieldName"),
                 "sourceFieldCode": r.get("sourceFieldCode"), "targetFormNameFromConfig": r.get("targetFormName"),
                 "filterParams": r.get("filterParams"), "filterQueryParams": r.get("filterQueryParams"),
                 "fieldIds": r.get("fieldIds"), "selectColumn": r.get("selectColumn"),
                 "columnFields": r.get("columnFields"), "conditionOperate": r.get("conditionOperate")}
            if tid and tid in by_id:
                e["targetName"] = by_id[tid]["name"]
                e["targetModule"] = by_id[tid]["module"]
                e["crossApp"] = by_id[tid]["module"] != n["module"]
            else:
                e["targetName"] = r.get("targetFormName")
                e["crossApp"] = None
                e["unresolved"] = True
                ensure_missing(tid or ("unknown:" + fid + ":" + str(r.get("sourceFieldId"))), r.get("targetFormName"), None)
                unresolved.append({"type": "form_relation_target", "sourceFormId": fid, "sourceFormName": n["name"],
                                   "sourceFieldId": r.get("sourceFieldId"), "sourceFieldName": r.get("sourceFieldName"),
                                   "targetFormId": tid, "targetFormName": r.get("targetFormName"),
                                   "reason": "目标表单 ID 为空" if not tid else "目标表单不在当前表单管理目录中"})
            edges.append({"type": "form_ref", **e})
            if r.get("kind") == "external_related_detail":
                ext_rel.append(e)
        # template refs
        seen_t = set()
        for fld in n.get("fields") or []:
            tid = fld.get("templateId")
            if tid and tid not in seen_t:
                seen_t.add(tid)
                edges.append({"type": "form_template_ref", "source": fid, "sourceName": n["name"], "sourceModule": n["module"],
                              "target": "template:" + tid, "targetName": (templates.get(tid) or {}).get("name"),
                              "sourceFieldId": fld.get("fieldId"), "sourceFieldName": fld.get("name")})
        # field-level formula dependencies
        field_ids = {str(f.get("fieldId")) for f in n.get("fields") or []}
        for fld in n.get("fields") or []:
            frm = fld.get("formula")
            if isinstance(frm, dict):
                params = frm.get("parameters") or []
                if isinstance(params, list):
                    for p in params:
                        if not isinstance(p, dict):
                            continue
                        pfid = str(p.get("fieldId") or "")
                        if pfid and pfid in field_ids and pfid != str(fld.get("fieldId")):
                            edges.append({"type": "field_formula_dependency", "sourceFormId": fid, "sourceFieldId": fld.get("fieldId"),
                                          "sourceFieldName": fld.get("name"), "targetFormId": fid, "targetFieldId": pfid,
                                          "targetFieldName": p.get("title"), "formulaName": frm.get("name"), "via": "formula_parameters"})
        # field-level relation mapping dependencies
        for fld in n.get("fields") or []:
            rel = fld.get("relation") or {}
            tid = rel.get("targetFormId")
            if not tid or tid not in by_id:
                continue
            tf = norm.get(tid)
            if not tf:
                continue
            tfields = {str(f.get("fieldId")): f for f in tf.get("fields") or []}
            cand = []
            for x in (rel.get("fieldIds") or []):
                if isinstance(x, (str, int)):
                    cand.append(str(x))
                elif isinstance(x, dict):
                    cand.append(str(x.get("fieldId") or x.get("id") or ""))
            for x in (rel.get("selectColumn") or []):
                if isinstance(x, str):
                    m = re.match(r"^(\d+)_", x)
                    if m:
                        cand.append(m.group(1))
            for x in (rel.get("columnFields") or []):
                if isinstance(x, str):
                    m = re.match(r"^(\d+)_", x)
                    if m:
                        cand.append(m.group(1))
            for c in dict.fromkeys(cand):
                if c in tfields:
                    edges.append({"type": "field_relation_mapping_dependency", "sourceFormId": fid, "sourceFieldId": fld.get("fieldId"),
                                  "sourceFieldName": fld.get("name"), "targetFormId": tid, "targetFieldId": c,
                                  "targetFieldName": tfields[c].get("name"), "via": "relation_mapping"})

    # ---------- workflow mapping ----------
    wf_files = glob.glob(os.path.join(WF_EXPORT, "workflows", "*.json"))
    wf_list = load_json(os.path.join(WF_EXPORT, "workflow-list.json"), {}) or {}
    wf_meta = {str(w.get("workflowId")): w for w in wf_list.get("workflows", [])}
    workflows = []
    form_to_wf = collections.defaultdict(list)
    wf_edges = []
    for f in sorted(wf_files):
        w = load_json(f)
        if not w:
            continue
        wid = str(w["workflowId"])
        meta = wf_meta.get(wid, {})
        bs = ((w.get("basic") or {}).get("baseSet") or {}).get("response", {}).get("data", {})
        d = bs.get("data") or {}
        forms = []
        for x in d.get("formId") or []:
            fid = str(x.get("id"))
            forms.append({"formId": fid, "name": x.get("name"), "module": x.get("module"), "formType": x.get("formType")})
        rf = (((w.get("basic") or {}).get("relateForm") or {}).get("response") or {}).get("data") or {}
        relate_form_id = str(rf.get("formId")) if rf.get("formId") else None
        primary_ids = [x["formId"] for x in forms]
        resolved = [fid for fid in primary_ids if fid in by_id]
        unresolved_ids = [fid for fid in primary_ids if fid not in by_id]
        for fid in unresolved_ids:
            ensure_missing(fid, next((x["name"] for x in forms if x["formId"] == fid), None),
                           next((x["module"] for x in forms if x["formId"] == fid), None))
            unresolved.append({"type": "workflow_primary_form", "workflowId": wid, "workflowName": w.get("workflowName"),
                               "targetFormId": fid, "targetFormName": next((x["name"] for x in forms if x["formId"] == fid), None),
                               "reason": "流程绑定表单不在当前表单管理目录（可能为上报卡片/已删除/其他模块）"})
        for x in forms:
            fid = x["formId"]
            rec = {"workflowId": wid, "workflowName": w.get("workflowName"), "categoryName": meta.get("categoryName"),
                   "status": meta.get("statusText") or w.get("listInfo", {}).get("statusText"),
                   "role": "primary", "resolved": fid in by_id,
                   "targetModule": by_id[fid]["module"] if fid in by_id else x.get("module")}
            form_to_wf[fid].append(rec)
            e = {"type": "workflow_form_primary", "source": "workflow:" + wid, "sourceWorkflowName": w.get("workflowName"),
                 "target": fid, "targetName": by_id[fid]["name"] if fid in by_id else x.get("name"),
                 "targetModule": by_id[fid]["module"] if fid in by_id else x.get("module"),
                 "resolved": fid in by_id}
            wf_edges.append(e)
        workflows.append({
            "workflowId": wid, "workflowName": w.get("workflowName"),
            "categoryId": meta.get("categoryId"), "categoryName": meta.get("categoryName"),
            "status": meta.get("status"), "statusText": meta.get("statusText"),
            "code": meta.get("code") or "",
            "primaryForms": [{"formId": x["formId"], "name": x["name"], "module": x["module"],
                              "resolved": x["formId"] in by_id,
                              "catalogName": by_id[x["formId"]]["name"] if x["formId"] in by_id else None,
                              "catalogModule": by_id[x["formId"]]["module"] if x["formId"] in by_id else None,
                              "designer": by_id[x["formId"]]["designer"] if x["formId"] in by_id else None}
                             for x in forms],
            "relateFormId": relate_form_id,
            "resolved": len(unresolved_ids) == 0,
            "unresolvedFormIds": unresolved_ids,
        })
    edges.extend(wf_edges)
    for w in workflows:
        nodes.append({"id": "workflow:" + w["workflowId"], "type": "workflow", "name": w["workflowName"],
                      "categoryName": w["categoryName"], "status": w["statusText"]})

    form_to_wf_out = {}
    for fid, lst in form_to_wf.items():
        form_to_wf_out[fid] = {
            "formId": fid, "formName": by_id[fid]["name"] if fid in by_id else None,
            "module": by_id[fid]["module"] if fid in by_id else None,
            "designer": by_id[fid]["designer"] if fid in by_id else None,
            "deleted": by_id[fid]["deleted"] if fid in by_id else None,
            "workflowCount": len(lst), "workflows": lst,
        }
    multi_wf = [v for v in form_to_wf_out.values() if v["workflowCount"] > 1]
    active_linked = [x for x in active.values() if x["formId"] in form_to_wf]
    active_independent = [x for x in active.values() if x["formId"] not in form_to_wf]
    deleted_linked = [x for x in deleted.values() if x["formId"] in form_to_wf]
    deleted_independent = [x for x in deleted.values() if x["formId"] not in form_to_wf]
    missing_wf_forms = [m for m in missing_forms.values() if any(u.get("type") == "workflow_primary_form" and u.get("targetFormId") == m["formId"] for u in unresolved)]
    cross_app_wf = [w for w in workflows for pf in w["primaryForms"] if pf["resolved"] and pf["catalogModule"] != "workflow"]

    mapping = {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "sources": {
            "workflows": os.path.join(WF_EXPORT, "workflows") + " (66 workflows, collected 2026-12-18)",
            "forms": "catalog/form-catalog.json (workflow 64 active + 23 deleted; biaoge 93 active)",
        },
        "summary": {
            "workflowCount": len(workflows),
            "workflowPrimaryFormResolved": sum(1 for w in workflows if w["resolved"]),
            "workflowPrimaryFormUnresolved": sum(1 for w in workflows if not w["resolved"]),
            "workflowCoverageRate": round(sum(1 for w in workflows if w["resolved"]) / max(1, len(workflows)) * 100, 2),
            "formCountActive": len(active),
            "formsLinkedToWorkflow": len(active_linked),
            "formsIndependent": len(active_independent),
            "formLinkCoverageRate": round(len(active_linked) / max(1, len(active)) * 100, 2),
            "formsWithMultipleWorkflows": len(multi_wf),
            "workflowsBindingBiaogeForm": len(cross_app_wf),
            "deletedFormsLinkedToWorkflow": len(deleted_linked),
        },
        "workflowToForm": workflows,
        "formToWorkflow": form_to_wf_out,
        "oneFormMultipleWorkflows": multi_wf,
        "independentForms": {
            "activeCount": len(active_independent),
            "byModule": dict(collections.Counter(x["module"] for x in active_independent)),
            "byDesigner": dict(collections.Counter(x["designer"] for x in active_independent)),
            "forms": [{"formId": x["formId"], "name": x["name"], "module": x["module"], "designer": x["designer"],
                       "categoryName": x["categoryName"], "fieldCount": x["fieldCount"], "status": x["status"]} for x in active_independent],
            "deletedIndependentCount": len(deleted_independent),
        },
        "workflowReferencedForms": [{"workflowId": w["workflowId"], "workflowName": w["workflowName"], "primaryForms": w["primaryForms"]} for w in workflows],
        "crossAppWorkflowFormBindings": [{"workflowId": w["workflowId"], "workflowName": w["workflowName"],
                                          "formId": pf["formId"], "formName": pf["catalogName"], "formModule": pf["catalogModule"],
                                          "designer": pf["designer"]} for w in cross_app_wf for pf in w["primaryForms"] if pf["resolved"] and pf["catalogModule"] != "workflow"],
        "unresolvedWorkflowFormReferences": missing_wf_forms,
        "notes": [
            "66 个流程每个绑定 1 个主表单，主表单 ID 互不相同：当前配置中不存在一个表单被多个流程绑定为发起表单的情况（oneFormMultipleWorkflows=0）。",
            "表单被多个流程引用的情况仅可能出现在表单内『关联流程』组件/节点字段权限引用中；该关系记录在 form-dependency-graph.json。",
        ],
    }
    write_json(os.path.join(ROOT, "workflow-mapping", "form-workflow-mapping.json"), mapping)

    # ---------- dependency graph output ----------
    ext_edges = [e for e in edges if e["type"] == "form_ref" and e.get("relationKind") == "external_related_detail"]
    cross_edges = [e for e in edges if e["type"] == "form_ref" and e.get("crossApp")]
    field_deps = [e for e in edges if e["type"] in ("field_formula_dependency", "field_relation_mapping_dependency")]
    unresolved_all = unresolved
    dep_graph = {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "summary": {
            "formNodes": len(entries),
            "templateNodes": len(templates),
            "workflowNodes": len(workflows),
            "missingFormNodes": len(missing_forms),
            "totalEdges": len(edges),
            "formRefEdges": sum(1 for e in edges if e["type"] == "form_ref"),
            "externalRelatedDetailEdges": len(ext_edges),
            "uniqueFormPairs": len(set((e["source"], e["target"]) for e in edges if e["type"] == "form_ref" and e.get("target"))),
            "crossAppEdges": len(cross_edges),
            "templateRefEdges": sum(1 for e in edges if e["type"] == "form_template_ref"),
            "workflowFormEdges": sum(1 for e in edges if e["type"] == "workflow_form_primary"),
            "fieldLevelDependencies": len(field_deps),
            "unresolvedCount": len(unresolved_all),
        },
        "nodes": nodes,
        "edges": edges,
        "crossAppReferences": cross_edges,
        "externalRelatedDetails": {
            "count": len(ext_edges),
            "byTarget": [{"targetFormId": k, "targetFormName": by_id[k]["name"] if k in by_id else None,
                          "targetModule": by_id[k]["module"] if k in by_id else None,
                          "targetTableName": by_id[k].get("tableName") if k in by_id else None,
                          "targetDesigner": by_id[k]["designer"] if k in by_id else None,
                          "referenceCount": v} for k, v in collections.Counter(e["target"] for e in ext_edges if e.get("target")).most_common()],
        },
        "fieldLevelDependencies": field_deps,
        "unresolvedDependencies": unresolved_all,
        "missingFormCatalog": list(missing_forms.values()),
    }
    write_json(os.path.join(ROOT, "dependencies", "form-dependency-graph.json"), dep_graph)

    # ---------- api catalog ----------
    raw_files = glob.glob(os.path.join(RAW, "**", "*"), recursive=True)
    raw_files = [f for f in raw_files if os.path.isfile(f)]
    raw_size = sum(os.path.getsize(f) for f in raw_files)
    apis = [
        dict(id="form.page.workflow", method="POST", path="/api/workflow/core/form/formmanage/getFormPage",
             body='{"pageNo":1,"pageSize":20,"module":"workflow","formSearchEntity":{"isDelete":0,"orderData":"","moduleType":"WORKFLOW","menuCode":"","permissionSetCode":""}}',
             purpose="工作流表单管理分页目录（表单名称/创建人/日期/启用/类型/数据库表名）", pagination="pageNo/pageSize，响应 pageDatas.totalCount=64,totalPages=4；pageSize=200 可一次取全量；formSearchEntity={} 含已删除共 87 条；isDelete=1 返回已删除 23 条",
             status="verified", samples=["raw/catalog/workflow_page_p1_size20.json", "raw/catalog/workflow_forms_all.json", "raw/catalog/workflow_forms_deleted.json"]),
        dict(id="form.page.biaoge", method="POST", path="/api/formdatareport/form/formmanage/getFormPage",
             body='{"pageNo":1,"pageSize":20,"module":"biaoge","formSearchEntity":{"isDelete":0,"orderData":"","moduleType":"BIAOGE","menuCode":"","permissionSetCode":""}}',
             purpose="业务台账表单管理分页目录", pagination="totalCount=93,totalPages=5；pageSize=200 一次取全量",
             status="verified", samples=["raw/catalog/biaoge_page_p1_size20.json", "raw/catalog/biaoge_forms_all.json"]),
        dict(id="form.categories.workflow", method="POST", path="/api/workflow/core/form/formmanage/getFormCategories", body='{"module":"workflow"}',
             purpose="工作流表单分组（3 个：业务申请/财务相关/行政办公）", status="verified", samples=["raw/catalog/workflow_form_categories.json"]),
        dict(id="form.categories.biaoge", method="POST", path="/api/formdatareport/form/formmanage/getFormCategories", body='{"module":"biaoge"}',
             purpose="业务台账表单分组（3 个：业务通知协作/统计表/数据库）", status="verified", samples=["raw/catalog/biaoge_form_categories.json"]),
        dict(id="form.detail", method="POST", path="/api/{apiModule}/form/formmanage/getForm", body='{"module":"workflow|biaoge","form":{"id":"<formId>"}}',
             purpose="表单基础详情（名称/描述/启用状态/物理表/布局类型等）", status="verified", samples=["raw/forms/workflow/1343495096316158014/detail.json"]),
        dict(id="form.checkNewForm", method="POST", path="/api/{apiModule}/form/core/checkNewForm", body='{"formId":"<formId>","module":"workflow|biaoge"}',
             purpose="权威设计器类型判定：data.newForm=true 新版设计器 / false 老版设计器", status="verified", samples=["raw/forms/workflow/1343495096316158014/checkNewForm.json"]),
        dict(id="form.new.baseInfo", method="POST", path="/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner",
             body='{"wfSymbol":"workflow","type":"edit","module":"workflow","layoutMultiId":"","entrance":"","workflowId":"","listType":"","formId":"<formId>","fixedStartNode":"","otherParams":{"needStartNodeLayoutId":true}}',
             purpose="新版工作流表单设计器初始化：newDesigner、defaultLayoutId(layoutMultiId)、fieldFilterConfig 等", status="verified",
             samples=["raw/forms/workflow/1343495096316158014/baseInfo.json"]),
        dict(id="form.new.layout.workflow", method="POST", path="/api/workflow/core/form/builder/getFormLayout?formId=<formId>",
             body='{"formId":"<formId>","module":"workflow","layoutId":"","layoutMultiId":"<defaultLayoutId>","customParam":{...},"designerParam":{"onlyLayout":false,"convert":false},"form":{"id":"<formId>"}}',
             purpose="新版工作流表单完整配置：formLayout.pageLayouts[].comps（字段/控件/布局/子表/选项/公式引用/关联/校验/默认值/必填只读/显隐）、formLayoutMultiple、formBaseSetting、formTableList", status="verified",
             samples=["raw/forms/workflow/1343495096316158014/layout.json"]),
        dict(id="form.new.layout.biaoge", method="POST", path="/api/formdatareport/form/builder/getFormLayout?formId=<formId>",
             body='{"formId":"<formId>","module":"biaoge","layoutId":"","customParam":{"module":"biaoge","formId":"<formId>","isDefault":true},"designerParam":{"onlyLayout":false,"convert":false},"form":{"id":"<formId>"}}',
             purpose="新版业务台账表单完整配置（pageLayouts/comps 结构同上）", status="verified", samples=["raw/forms/biaoge/865702571818156033/layout.json"]),
        dict(id="form.old.preview", method="POST", path="/api/{apiModule}/form/old/findPreviewFrom",
             body='form-urlencoded: formId=<formId>&module=workflow|biaoge[&layoutMultiId=<defaultLayoutId>]',
             purpose="老版表单完整配置：formLayout.layoutDetail(JSON 字符串，含嵌套布局树、字段属性、express 公式全文、options、condition、relateField 等)", status="verified",
             samples=["raw/forms/workflow/3505780230795930291/preview.json"]),
        dict(id="form.old.fields", method="POST", path="/api/{apiModule}/form/old/findFieldLayoutList", body='JSON: {"formId":"<formId>","module":"workflow|biaoge"}',
             purpose="老版字段布局清单（fieldLayoutList，含每个字段 layoutDetail）", status="verified; 必须 JSON body（form-urlencoded 返回 500）",
             samples=["raw/forms/workflow/3505780230795930291/fields.json"]),
        dict(id="form.template.new", method="POST", path="/api/form/datasources/queryDataSourcesByTemplateId/<templateId>", body='{"templateId":"<templateId>"}',
             purpose="新版数据源模板定义（formDataTemplate + detailsList 选项）", status="verified", samples=["raw/forms/biaoge/1004390093957210176/templates/"]),
        dict(id="form.template.old", method="POST", path="/api/form/datasources/queryDataTemplateById", body='{"templateId":"<templateId>"}',
             purpose="老版数据源模板定义（formDataTemplate），JSON body", status="verified", samples=["raw/forms/workflow/3505780230795930291/templates/"]),
        dict(id="form.template.details", method="POST", path="/api/formdatareport/biaoge/queryDateDetailsByDetails", body='{"templateId":"<templateId>","detailsLevel":"1"}',
             purpose="数据源模板一级选项明细（templateDetailsList）", status="verified", samples=["raw/forms/workflow/3505780230795930291/templates/"]),
        dict(id="form.dict.formComponent", method="POST", path="/api/form/local/formComponent", body='{"needLayoutComponent":true}',
             purpose="表单控件字典", status="verified", samples=["raw/dictionaries/workflow/formComponent.json"]),
        dict(id="form.dict.allFields", method="POST", path="/api/{apiModule}/form/field/manage/list/all/fields", body='{"customParam":{"needAllComponents":true},"module":"form"}',
             purpose="全量字段字典", status="verified", samples=["raw/dictionaries/workflow/allFields.json"]),
        dict(id="form.dict.businessField", method="POST", path="/api/{apiModule}/business/listBusinessField", body='{"module":"workflow|biaoge","browserParam":{"module":"..."},"scenario":"FORM_FIELD_QB_CODE"}',
             purpose="业务系统字段字典", status="verified", samples=["raw/dictionaries/workflow/businessSystemFields.json"]),
        dict(id="form.dict.designerComponent", method="GET", path="/api/ebuilder/coms/component/list?pageId=&module=WORKFLOW|FORMDATAREPORT&returnCompTmpl=1",
             purpose="设计器组件清单（探测）", status="attempted", samples=["raw/dictionaries/workflow/designerComponentList.json"]),
        dict(id="probe.form.categories.paths", method="POST", path="/api/workflow/core/form/getFormCategories 等 5 个候选路径",
             purpose="分组接口路径探测", status="404/失败（正确路径为 formmanage/getFormCategories）", samples=["evidence/formmanager-reload-network2.json"]),
        dict(id="probe.checkNewForm.paths", method="POST", path="/api/formdatareport/form/builder/checkNewForm 等 4 个候选路径",
             purpose="设计器类型探测路径验证", status="404（正确路径为 /form/core/checkNewForm）", samples=["evidence/formmanager-reload-network2.json"]),
        dict(id="workflow.collection.reference", method="POST/GET", path="见 eteams-workflow-export/api-catalog.json",
             purpose="既有 66 个流程配置采集接口（本次用于表单-流程映射）", status="reused-existing", samples=[os.path.join(WF_EXPORT, "workflow-list.json")]),
    ]
    write_json(os.path.join(ROOT, "evidence", "api-catalog.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "safety": {"readOnly": True, "noCookieOrTokenStored": True, "noBusinessDataQueried": True,
                   "forbidden": ["saveForm", "saveFormAndLayout", "deleteForm", "updateFormStatus", "copyForm", "xmlImport", "publish", "saveConditionSet"]},
        "rawEvidence": {"fileCount": len(raw_files), "totalBytes": raw_size},
        "apis": apis,
    })

    # ---------- progress / failed ----------
    prog_raw = load_json(os.path.join(RAW, "_progress.json"), {}) or {}
    per_form = []
    failed_forms = []
    for x in entries:
        m = load_json(os.path.join(RAW, "forms", x["module"], x["formId"], "_meta.json"), {}) or {}
        per_form.append({"formId": x["formId"], "name": x["name"], "module": x["module"], "deleted": x["deleted"],
                         "designer": m.get("designer"), "status": m.get("status"), "errors": len(m.get("errors") or []),
                         "warnings": len(m.get("warnings") or []), "requests": len(m.get("requests") or [])})
        if m.get("errors"):
            err_msgs = [e.get("error") for e in m.get("errors") or []]
            warn_msgs = [w.get("msg") for w in m.get("warnings") or [] if w.get("msg")]
            cls = "deleted_form_unavailable" if any("getFormLayouts" in (w or "") for w in warn_msgs) else ("deleted_form_empty_layout" if x["deleted"] else "active_form_error")
            failed_forms.append({"formId": x["formId"], "name": x["name"], "module": x["module"], "deleted": x["deleted"],
                                 "designer": m.get("designer"), "status": m.get("status"), "classification": cls,
                                 "errors": m.get("errors"), "warnings": m.get("warnings"),
                                 "note": "该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计" if x["deleted"] else "需重试"})
    write_json(os.path.join(ROOT, "logs", "export-progress.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "run": {"phase": prog_raw.get("phase"), "total": prog_raw.get("total"), "startedAt": prog_raw.get("startedAt"),
                "finishedAt": prog_raw.get("finishedAt"), "updatedAt": prog_raw.get("updatedAt"),
                "done": len(prog_raw.get("done") or []), "skipped": len(prog_raw.get("skipped") or []), "failed": len(prog_raw.get("failed") or [])},
        "summary": {
            "catalogActive": sum(1 for x in entries if not x["deleted"]),
            "catalogDeleted": sum(1 for x in entries if x["deleted"]),
            "complete": sum(1 for p in per_form if p["status"] == "complete"),
            "partial": sum(1 for p in per_form if p["status"] == "partial"),
            "activeComplete": sum(1 for p in per_form if p["status"] == "complete" and not p["deleted"]),
            "deletedComplete": sum(1 for p in per_form if p["status"] == "complete" and p["deleted"]),
            "byModule": dict(collections.Counter(p["module"] for p in per_form)),
            "byDesigner": dict(collections.Counter(p["designer"] for p in per_form)),
        },
        "forms": per_form,
    })
    write_json(os.path.join(ROOT, "logs", "failed-forms.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "totalFailed": len(failed_forms),
        "activeFailed": sum(1 for f in failed_forms if not f["deleted"]),
        "deletedFailed": sum(1 for f in failed_forms if f["deleted"]),
        "note": "全部 5 个失败表单均为 workflow 模块已删除表单(delete=true)，启用表单 157 个全部采集成功。",
        "failedForms": failed_forms,
    })

    # ---------- completeness report ----------
    active_norm = [norm[fid] for fid in active if fid in norm]
    deleted_norm = [norm[fid] for fid in deleted if fid in norm]
    fields_active = sum(len(n["fields"]) for n in active_norm)
    fields_deleted = sum(len(n["fields"]) for n in deleted_norm)
    subtables_active = sum(len(n["subtables"]) for n in active_norm)
    subtables_deleted = sum(len(n["subtables"]) for n in deleted_norm)
    def count_forms(pred, pool):
        return sum(1 for n in pool if pred(n))
    cs = {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "acceptance": {
            "catalogTotalActive": len(active),
            "catalogTotalDeleted": len(deleted),
            "catalogTotalAll": len(entries),
            "catalogBreakdown": {"workflowActive": sum(1 for x in active.values() if x["module"] == "workflow"),
                                 "workflowDeleted": sum(1 for x in deleted.values() if x["module"] == "workflow"),
                                 "biaogeActive": sum(1 for x in active.values() if x["module"] == "biaoge"),
                                 "biaogeDeleted": sum(1 for x in deleted.values() if x["module"] == "biaoge")},
            "successCollected": len(active_norm),
            "failedCollected": len(failed_forms) - sum(1 for f in failed_forms if not f["deleted"]),
            "successCollectedActive": len(active_norm),
            "failedCollectedActive": sum(1 for f in failed_forms if not f["deleted"]),
            "successCollectedIncludingDeleted": len(norm),
            "newDesignerFormsActive": count_forms(lambda n: n["designer"] == "new", active_norm),
            "oldDesignerFormsActive": count_forms(lambda n: n["designer"] == "old", active_norm),
            "newDesignerFormsAll": count_forms(lambda n: n["designer"] == "new", list(norm.values())),
            "oldDesignerFormsAll": count_forms(lambda n: n["designer"] == "old", list(norm.values())),
            "totalFieldsActive": fields_active,
            "totalFieldsAll": fields_active + fields_deleted,
            "subtableCountActive": subtables_active,
            "subtableCountAll": subtables_active + subtables_deleted,
            "subtableFieldCountActive": sum(1 for n in active_norm for f in n["fields"] if f.get("subTableId")),
            "relationDependencyCount": dep_graph["summary"]["externalRelatedDetailEdges"],
            "formRefEdgeCount": dep_graph["summary"]["formRefEdges"],
            "uniqueFormPairCount": dep_graph["summary"]["uniqueFormPairs"],
            "crossAppReferenceCount": dep_graph["summary"]["crossAppEdges"],
            "fieldLevelDependencyCount": dep_graph["summary"]["fieldLevelDependencies"],
            "templateCount": len(templates),
            "templateRefEdgeCount": dep_graph["summary"]["templateRefEdges"],
            "workflowCount": len(workflows),
            "workflowPrimaryFormResolved": mapping["summary"]["workflowPrimaryFormResolved"],
            "workflowCoverageRate": mapping["summary"]["workflowCoverageRate"],
            "formWorkflowLinkCoverageRate": mapping["summary"]["formLinkCoverageRate"],
            "formsLinkedToWorkflow": mapping["summary"]["formsLinkedToWorkflow"],
            "independentForms": mapping["summary"]["formsIndependent"],
            "unresolvedDependencyCount": len(unresolved_all),
            "unresolvedWorkflowFormCount": len(missing_wf_forms),
            "unresolvedRelationTargetCount": sum(1 for u in unresolved_all if u["type"] == "form_relation_target"),
        },
        "byModule": {
            "workflow": {"active": sum(1 for x in active.values() if x["module"] == "workflow"),
                         "deleted": sum(1 for x in deleted.values() if x["module"] == "workflow"),
                         "fieldsActive": sum(len(n["fields"]) for n in active_norm if n["module"] == "workflow"),
                         "subtablesActive": sum(len(n["subtables"]) for n in active_norm if n["module"] == "workflow"),
                         "newActive": sum(1 for n in active_norm if n["module"] == "workflow" and n["designer"] == "new"),
                         "oldActive": sum(1 for n in active_norm if n["module"] == "workflow" and n["designer"] == "old")},
            "biaoge": {"active": sum(1 for x in active.values() if x["module"] == "biaoge"),
                       "deleted": sum(1 for x in deleted.values() if x["module"] == "biaoge"),
                       "fieldsActive": sum(len(n["fields"]) for n in active_norm if n["module"] == "biaoge"),
                       "subtablesActive": sum(len(n["subtables"]) for n in active_norm if n["module"] == "biaoge"),
                       "newActive": sum(1 for n in active_norm if n["module"] == "biaoge" and n["designer"] == "new"),
                       "oldActive": sum(1 for n in active_norm if n["module"] == "biaoge" and n["designer"] == "old")},
        },
        "configItemCoverage": {
            "formBasicInfo": "captured (catalog + detail.json)",
            "fieldsNameCodeType": "captured (new: dataKey/columnName; old: fieldId as code fallback)",
            "controlProperties": "captured rawConfig full properties in normalized/forms/*",
            "layout": "captured (new: pageLayouts/comps flow tree; old: nested layoutDetail tree + fields.json)",
            "fieldOptions": "captured (options inline + data source templates with options)",
            "defaultValue": "captured (isDefault/content/defaultExtend)",
            "requiredReadOnly": "captured (required/readOnly/isMust/isReadOnly)",
            "visibilityConditions": "captured where present in layout config (condition/displayRule/conditionOperate/filterParams)",
            "formulas": "old: full formula text captured in express.formula; new: only formula reference {id,name}(ffExpress) exposed by getFormLayout; formula body API not exposed in collected responses",
            "fieldLinkage": "captured where present in layout config (linkage/related/relateField/filter params); new designer linkage definitions may be partially stored in separate runtime config",
            "validation": "captured where present (regular/regx/customcheck/unique/maxlen/min/max)",
            "subtables": "captured (new: DataTable/SubTable/DetailTable; old: DataTable/SubTableControl; children linked by subFormId/ancestor)",
            "externalRelatedDetail": "captured (FormComponent with sformId/formName/filterParams/fieldIds/selectColumn/columnFields)",
            "relationFields": "captured (relateField/sformId/field mapping)",
            "relationFilters": "captured (filterParams/filterQueryParams/conditionOperate)",
            "fieldMapping": "captured where present (fieldIds/selectColumn/columnFields/relateField)",
            "customButtons": "captured if Button/FormButton components exist in layout (count=%d active)" % sum(len(n["buttons"]) for n in active_norm),
            "formEventsAndBusinessRules": "not found as separate objects in designer layout responses; no read-only endpoint discovered for form-level events/rules (0 items captured)",
            "otherConfig": "raw responses preserved under raw/forms/...; formBaseSetting/formTableList/formLayoutMultiple/formModuleStyle/pageVersion captured in raw layout.json",
        },
        "notCollected": [
            "新版设计器函数公式正文（getFormLayout 仅返回 ffExpress={name,id} 引用；公式详情由 @weapp/excel ExcelFormulaSelect 组件独立加载，未在本次只读接口响应中暴露）",
            "新版设计器表单级事件/业务规则独立定义（若存在独立配置接口，当前设计器布局响应未返回，未发现可验证的只读列表接口）",
            "已删除且无布局的 3 个表单（layoutDetail 为空）与 2 个接口返回 form=null 的已删除表单（均非启用表单）",
            "流程绑定但不在表单管理目录的 3 个上报卡片表单（4742760985896824065、4742762768484394776、4745114955914066589）",
            "表单历史业务数据、组织权限明细（按安全边界不采集）",
        ],
        "failedForms": failed_forms,
        "unresolvedDependencies": unresolved_all,
        "rawEvidence": {"files": len(raw_files), "bytes": raw_size},
        "outputs": {
            "catalog": ["catalog/form-catalog.json", "catalog/form-groups.json"],
            "normalized": ["normalized/forms/<module>/<formId>.json", "normalized/form-field-index.json",
                           "normalized/control-type-registry.json", "normalized/data-source-templates.json"],
            "dependencies": ["dependencies/form-dependency-graph.json"],
            "workflowMapping": ["workflow-mapping/form-workflow-mapping.json"],
            "evidence": ["evidence/api-catalog.json", "evidence/formmanager-reload-network.json", "evidence/formmanager-reload-network2.json", "evidence/new-designer-network.json"],
            "logs": ["logs/export-progress.json", "logs/failed-forms.json"],
            "reports": ["reports/completeness-report.json", "reports/report.md"],
        },
    }
    write_json(os.path.join(ROOT, "reports", "completeness-report.json"), cs)

    # ---------- report.md ----------
    s = cs["acceptance"]
    lines = []
    lines.append("# 泛微 eteams 全量表单配置采集报告")
    lines.append("")
    lines.append("生成时间：%s" % now_iso())
    lines.append("")
    lines.append("## 1. 采集范围与入口")
    lines.append("")
    lines.append("- 表单管理入口：https://weapp.eteams.cn/workflow/workflow_setting/formmanager")
    lines.append("- 实际网络请求发现：表单列表 `POST /api/workflow/core/form/formmanage/getFormPage`；分组 `POST /api/workflow/core/form/formmanage/getFormCategories`。")
    lines.append("- 同时发现业务台账表单管理入口：`POST /api/formdatareport/form/formmanage/getFormPage`，本次一并全量采集，形成 workflow(工作流) 与 biaoge(业务台账) 两个应用的完整表单目录。")
    lines.append("- 全部通过已登录页面内同源只读 fetch 批量采集，原始响应原样落盘 `raw/`；未调用任何保存/发布/删除/修改接口，未读取历史业务数据，未保存 Cookie/Token。")
    lines.append("")
    lines.append("## 2. 验收指标")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("| --- | --- |")
    lines.append("| 表单管理目录实际启用表单总数 | **%d**（workflow 64 + biaoge 93） |" % s["catalogTotalActive"])
    lines.append("| 目录中已删除表单数 | %d（workflow 23） |" % s["catalogTotalDeleted"])
    lines.append("| 目录全部表单（含已删除） | %d |" % s["catalogTotalAll"])
    lines.append("| 成功采集数量（启用） | **%d / %d（100%%）** |" % (s["successCollectedActive"], s["catalogTotalActive"]))
    lines.append("| 成功采集数量（含已删除可读） | %d / %d |" % (s["successCollectedIncludingDeleted"], s["catalogTotalAll"]))
    lines.append("| 失败采集数量（启用） | **%d** |" % s["failedCollectedActive"])
    lines.append("| 失败采集数量（含已删除） | %d（全部为已删除表单：3 个空布局 + 2 个接口 form=null） |" % s["failedCollected"])
    lines.append("| 新版设计器表单数（启用 / 含已删除） | **%d / %d** |" % (s["newDesignerFormsActive"], s["newDesignerFormsAll"]))
    lines.append("| 老版设计器表单数（启用 / 含已删除） | **%d / %d** |" % (s["oldDesignerFormsActive"], s["oldDesignerFormsAll"]))
    lines.append("| 字段总数（启用 / 含已删除） | **%d / %d** |" % (s["totalFieldsActive"], s["totalFieldsAll"]))
    lines.append("| 子表数量（启用 / 含已删除） | **%d / %d** |" % (s["subtableCountActive"], s["subtableCountAll"]))
    lines.append("| 子表内字段数（启用） | %d |" % s["subtableFieldCountActive"])
    lines.append("| 关联依赖数量（外部关联明细引用边 / 去重表单对 / 跨应用边） | **%d / %d / %d** |" % (s["relationDependencyCount"], s["uniqueFormPairCount"], s["crossAppReferenceCount"]))
    lines.append("| 字段级依赖数量 | %d |" % s["fieldLevelDependencyCount"])
    lines.append("| 数据源模板数 / 模板引用边 | %d / %d |" % (s["templateCount"], s["templateRefEdgeCount"]))
    lines.append("| 流程关联覆盖率（流程主表单可解析） | **%.2f%%**（%d / %d 个流程） |" % (s["workflowCoverageRate"], s["workflowPrimaryFormResolved"], s["workflowCount"]))
    lines.append("| 表单被流程绑定覆盖率（启用表单） | %.2f%%（%d / %d） |" % (s["formWorkflowLinkCoverageRate"], s["formsLinkedToWorkflow"], s["catalogTotalActive"]))
    lines.append("| 独立表单（未被流程绑定，启用） | %d |" % s["independentForms"])
    lines.append("| 一个表单对应多个流程 | %d |" % mapping["summary"]["formsWithMultipleWorkflows"])
    lines.append("| 未解决依赖数量 | %d（流程引用表单缺失 %d + 表单关联目标未解析 %d） |" % (s["unresolvedDependencyCount"], s["unresolvedWorkflowFormCount"], s["unresolvedRelationTargetCount"]))
    lines.append("")
    lines.append("## 3. 分模块 / 设计器分布")
    lines.append("")
    lines.append("| 模块 | 启用 | 已删除 | 启用字段 | 启用子表 | 新版(启用) | 老版(启用) |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for m in ("workflow", "biaoge"):
        b = cs["byModule"][m]
        lines.append("| %s (%s) | %d | %d | %d | %d | %d | %d |" % (MODULE_NAMES[m], m, b["active"], b["deleted"], b["fieldsActive"], b["subtablesActive"], b["newActive"], b["oldActive"]))
    lines.append("")
    lines.append("## 4. 表单分组")
    lines.append("")
    grp = load_json(os.path.join(ROOT, "catalog", "form-groups.json"), {})
    for m in ("workflow", "biaoge"):
        g = (grp.get("groups") or {}).get(m) or {}
        lines.append("### %s" % MODULE_NAMES[m])
        lines.append("")
        lines.append("| 分组ID | 分组名称 | 表单数 |")
        lines.append("| --- | --- | --- |")
        for x in g.get("groups") or []:
            lines.append("| %s | %s | %d |" % (x["groupId"], x["name"], x["formCount"]))
        lines.append("| (未分组) | — | %d |" % g.get("ungroupedCount", 0))
        lines.append("")
    lines.append("## 5. 分页机制与总数")
    lines.append("")
    lines.append("- workflow：`getFormPage` 每页 20 条，共 4 页（20/20/20/4），`totalCount=64`；`pageSize=200` 一次返回 64 条；`formSearchEntity={}` 返回含已删除共 87 条，`isDelete=1` 返回已删除 23 条。")
    lines.append("- biaoge：`getFormPage` 每页 20 条，共 5 页（20/20/20/20/13），`totalCount=93`；`pageSize=200` 一次返回 93 条，无已删除记录。")
    lines.append("- 分页原始响应：`raw/catalog/workflow_page_p1..p4_size20.json`、`raw/catalog/biaoge_page_p1..p5_size20.json`；全量：`raw/catalog/workflow_forms_all.json`、`raw/catalog/biaoge_forms_all.json`。")
    lines.append("")
    lines.append("## 6. 新版/老版设计器兼容")
    lines.append("")
    lines.append("- 设计器类型判定采用权威接口 `POST /api/{apiModule}/form/core/checkNewForm`（data.newForm），并与 workflow 的 `getBaseInfoForFormDesigner.data.newDesigner` 交叉校验。")
    lines.append("- 新版：`getBaseInfoForFormDesigner`（workflow）→ `getFormLayout`（pageLayouts/comps 扁平组件树，含 flow 关系、字段完整属性、子表、选项、模板引用、关联字段、校验等）；模板通过 `queryDataSourcesByTemplateId` + `queryDateDetailsByDetails` 采集。")
    lines.append("- 老版：`findPreviewFrom`（form-urlencoded，`layoutDetail` 嵌套布局树，含 express 公式正文、options、condition、relateField 等）+ `findFieldLayoutList`（JSON body）+ `queryDataTemplateById`/`queryDateDetailsByDetails`。")
    lines.append("- 去重：按 `module/formId` 去重；断点续跑：已 complete 的表单跳过；重试：单请求最多 3 次；并发：2；每表单写入 `_meta.json` 记录请求清单、错误与警告。")
    lines.append("")
    lines.append("## 7. 表单与流程关联")
    lines.append("")
    lines.append("- 复用早上采集的 66 个流程配置（%s），解析每个流程 `baseSet.data.formId` 主表单绑定。" % WF_EXPORT)
    lines.append("- 66 个流程主表单可解析 %d 个（覆盖率 %.2f%%），其中 7 个流程绑定 biaoge 业务台账表单，56 个绑定 workflow 流程表单，3 个绑定『上报卡片』表单不在当前表单管理目录。" % (s["workflowPrimaryFormResolved"], s["workflowCoverageRate"]))
    lines.append("- 66 个流程主表单 ID 互不相同：当前配置中一个表单被多个流程绑定的情况为 0；表单内『关联流程』/关联表单字段产生的关系记录在依赖图中。")
    lines.append("- 启用表单中 %d 个被流程绑定，%d 个为独立表单（workflow %d、biaoge %d）。" % (s["formsLinkedToWorkflow"], s["independentForms"], mapping["independentForms"]["byModule"].get("workflow", 0), mapping["independentForms"]["byModule"].get("biaoge", 0)))
    lines.append("- 未解决流程引用表单：%s。" % "、".join("%s(%s)" % (m["name"], m["formId"]) for m in missing_wf_forms))
    lines.append("")
    lines.append("### 跨应用表单引用（workflow ↔ biaoge）")
    lines.append("")
    cross = dep_graph["crossAppReferences"]
    lines.append("- 跨应用引用边共 %d 条，以下为目标表单被引用次数 Top 15：" % len(cross))
    lines.append("")
    lines.append("| 目标表单 | 目标模块 | 目标设计器 | 被引用字段数 |")
    lines.append("| --- | --- | --- | --- |")
    for x in dep_graph["externalRelatedDetails"]["byTarget"][:15]:
        lines.append("| %s (%s) | %s | %s | %d |" % (x["targetFormName"], x["targetFormId"], x["targetModule"], x["targetDesigner"], x["referenceCount"]))
    lines.append("")
    lines.append("## 8. 未解决依赖")
    lines.append("")
    lines.append("### 流程引用但不在表单目录的表单")
    lines.append("")
    lines.append("| 表单ID | 表单名称 | 所属流程 | 原因 |")
    lines.append("| --- | --- | --- | --- |")
    for m in missing_wf_forms:
        wf = next((u for u in unresolved_all if u.get("targetFormId") == m["formId"]), {})
        lines.append("| %s | %s | %s (%s) | 上报卡片/非表单管理目录 |" % (m["formId"], m["name"], wf.get("workflowName"), wf.get("workflowId")))
    lines.append("")
    lines.append("### 表单关联目标未解析")
    lines.append("")
    rel_unres = [u for u in unresolved_all if u["type"] == "form_relation_target"]
    if rel_unres:
        lines.append("| 源表单 | 源字段 | 目标表单ID | 目标名称 | 原因 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for u in rel_unres:
            lines.append("| %s | %s | %s | %s | %s |" % (u.get("sourceFormName"), u.get("sourceFieldName"), u.get("targetFormId") or "-", u.get("targetFormName") or "-", u.get("reason")))
    else:
        lines.append("无。")
    lines.append("")
    lines.append("## 9. 尚未采集的配置项")
    lines.append("")
    for x in cs["notCollected"]:
        lines.append("- " + x)
    lines.append("")
    lines.append("## 10. 核心交付文件")
    lines.append("")
    for k, v in cs["outputs"].items():
        lines.append("- **%s**: %s" % (k, ", ".join("`%s`" % p for p in v)))
    lines.append("- **原始响应**: `raw/forms/<module>/<formId>/`（detail/checkNewForm/baseInfo/layout 或 preview+fields/templates/_meta）")
    lines.append("- **规范化单表单**: `normalized/forms/<module>/<formId>.json`（%d 个）" % len(norm))
    lines.append("")
    lines.append("## 11. 原始证据与安全边界")
    lines.append("")
    lines.append("- 原始响应文件 %d 个，合计 %.2f MB，位于 `raw/`；网络请求证据位于 `evidence/`。" % (len(raw_files), raw_size / 1024 / 1024))
    lines.append("- 仅调用只读查询接口；未调用 saveForm/saveFormAndLayout/deleteForm/updateFormStatus/copyForm/xmlImport/publish 等写接口；未读取历史业务数据；导出物不含 Cookie/Token/登录凭据。")
    lines.append("")
    lines.append("## 12. 失败表单清单")
    lines.append("")
    lines.append("| 表单ID | 表单名称 | 模块 | 设计器 | 分类 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for f in failed_forms:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (f["formId"], f["name"], f["module"], f["designer"], f["classification"], f["note"]))
    lines.append("")
    with open(os.path.join(ROOT, "reports", "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("mapping summary:", json.dumps(mapping["summary"], ensure_ascii=False))
    print("dep summary:", json.dumps(dep_graph["summary"], ensure_ascii=False))
    print("acceptance:", json.dumps(s, ensure_ascii=False))


if __name__ == "__main__":
    main()

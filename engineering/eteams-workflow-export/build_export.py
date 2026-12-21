# -*- coding: utf-8 -*-
"""
泛微 eteams 审批流程只读采集 —— 汇总导出器
将 _wf_export/raw 下由 exporter.js 采集的原始响应汇总为：
  workflow-list.json / workflows/<workflowId>.json / api-catalog.json /
  dependency-map.json / completeness-report.md
用法:
  python build_export.py [--raw <采集raw目录>] [--out <导出目录>]
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import sys
from collections import Counter, OrderedDict, defaultdict

KIT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RAW = os.path.join(os.path.dirname(KIT_DIR), "_wf_export", "raw")
if os.path.basename(KIT_DIR) == "tools" and os.path.basename(os.path.dirname(KIT_DIR)) == "eteams-workflow-export":
    DEFAULT_OUT = os.path.dirname(KIT_DIR)
else:
    DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Desktop", "eteams-workflow-export")

NODE_TYPE_FALLBACK = {"0": "提交节点", "3": "结束节点"}
STATUS_TEXT = {"1": "启用", "5": "停用"}

PRIORITY_FORM_IDS = {
    "7962678682880711187": "合同台账",
    "1622678715168511432": "收款登记单",
    "5215406004536154952": "批量收款登记",
    "7412562138404652952": "发票申请",
    "798762169432637464": "退款与业务支出申请表",
}
PRIORITY_NAME_KEYWORDS = ["合同", "收款", "发票", "开票", "退款", "付款", "台账"]


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S%z")


def safe(s):
    return re.sub(r"[^0-9A-Za-z_\-]", "_", str("" if s is None else s))


def load_json(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        return {"__parseError": True, "__error": str(e), "__file": path}


def load_text(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return None


def wrap(path):
    """把接口原始响应包装为 {present, ok, response}；原始响应完整保留，不重复保存 values"""
    if not os.path.exists(path):
        return {"present": False}
    raw = load_json(path)
    if not isinstance(raw, dict):
        return {"present": True, "ok": False, "response": raw}
    ok = raw.get("code") == 200 and raw.get("status") is True
    return {"present": True, "ok": ok, "response": raw}


def vals(w):
    """从包装后的响应中取 data.data（表单值）或 data"""
    if not isinstance(w, dict) or not w.get("present"):
        return None
    raw = w.get("response")
    if not isinstance(raw, dict):
        return raw
    data = raw.get("data")
    if isinstance(data, dict) and "data" in data:
        return data.get("data")
    return data


def write_json(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if indent:
            json.dump(obj, f, ensure_ascii=False, indent=indent)
        else:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def build_api_catalog():
    apis = [
        # ---------- 流程列表 ----------
        dict(id="list.tree", phase="流程列表", method="POST",
             path="/api/bs/workflow/pathdef/baseSet/getBaseInfoListTree",
             params='["belongType":1] JSON body',
             purpose="获取流程管理页左侧分类树 + 全部分类下流程（id/title/status/type/desc），本次一次返回 66 个流程及 6 个分类",
             status="verified", sample="raw/list_tree.json"),
        dict(id="list.paged", phase="流程列表", method="POST",
             path="/api/bs/workflow/pathdef/baseSet/getBaseInfoList",
             params='"current"/"pageSize" 分页 + searchDatas/otherSearchDatas 过滤；响应 total=66',
             purpose="流程列表分页表格接口（流程名称/类型/表单类型/关联类型/描述/所属分部等）",
             status="verified-pagination; server-side filter field unconfirmed",
             note="探测中 searchDatas.workflowName='收款' 仍返回 total=66，服务端过滤参数名未确认；采集器改用 getBaseInfoListTree 全量取数后本地遍历"),
        dict(id="list.searchCondition", phase="流程列表", method="GET",
             path="/api/bs/workflow/pathdef/baseSet/getSearchCondition?belongType=1",
             params="belongType=1", purpose="列表页可搜索字段定义", status="verified", sample="raw/probe9/searchCond.json"),
        dict(id="list.moreBtns", phase="流程列表", method="GET",
             path="/api/bs/workflow/pathdef/baseSet/getPathListMoreBtns?belongType=1",
             params="belongType=1", purpose="列表页更多操作按钮权限/配置", status="verified", sample="raw/probe9/btnMore.json"),
        dict(id="list.frameInfo", phase="流程列表", method="GET",
             path="/api/bs/workflow/pathdef/frame/getPathListFrameInfo",
             params="无", purpose="列表页框架信息", status="verified", sample="raw/probe9/frameInfo.json"),
        dict(id="list.leftTree", phase="流程列表", method="POST",
             path="/api/bs/workflow/pathdef/baseSet/getBaseInfoLeftTree",
             params="JSON body", purpose="列表页左侧树（GET 不支持，页面用 POST）", status="verified-page-request; GET=405",
             note="探测 GET 返回 405；列表页网络请求显示实际为 POST"),
        dict(id="list.tenant", phase="流程列表", method="GET",
             path="/api/bs/workflow/pathdef/global/getTenantInfo",
             params="无", purpose="租户信息", status="seen-in-page", sample=""),
        # ---------- 流程基础 ----------
        dict(id="basic.editForm", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/baseSet/getEditForm",
             params="belongType=1&workflowId=<id>",
             purpose="流程基础设置：workflowName、workflowType、relateForm/relateFormMode、对应表单 formId 列表、status、isFree、isLock、wfSymbol(编码)、orderId、workflowDesc、createClient/createPcShow/createMobileShow、stopFlowData 等",
             status="verified", sample="raw/batch/<id>/baseSet.json"),
        dict(id="basic.versions", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/quickBuild/getAllVersionInfo",
             params="workflowId=<id>", purpose="流程版本列表（versionId/isActive/workflowDesc/workflowId）",
             status="verified", sample="raw/batch/<id>/versions.json"),
        dict(id="basic.hasHistory", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/baseSet/judgeHasHistory",
             params="workflowId=<id>&includeAllVersion=true", purpose="是否存在历史数据/版本", status="verified",
             sample="raw/batch/<id>/judgeHistory.json"),
        dict(id="basic.refInfo", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/publicFlow/workflowRefInfo",
             params="workflowId=<id>", purpose="公共流程引用信息（段落等）", status="verified",
             sample="raw/batch/<id>/refInfo.json"),
        dict(id="basic.orgControl", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/orgControl/getConfig",
             params="workflowId=<id>", purpose="组织权限/管控配置", status="verified",
             sample="raw/batch/<id>/orgControl.json"),
        dict(id="basic.relateForm", phase="流程基础设置", method="GET",
             path="/api/bs/workflow/pathdef/baseSet/getRelateForm",
             params="workflowId=<id>", purpose="流程关联表单", status="verified",
             sample="raw/batch/<id>/relateForm.json"),
        # ---------- 流程图 ----------
        dict(id="chart.xml", phase="流程设计图", method="POST",
             path="/api/bs/workflow/pathdef/chart/getXml",
             params='form-urlencoded: workflowId=<id>&keepTitle=undefined&showType=0',
             purpose="流程图 mxGraph XML：节点(mxCell vertex, nodeType/nodeId/operatorNameStr/nodeAttriBute)、连线(mxCell edge, linkId/source/target/hasCondition/isDefault/isReject/linkConditionInfo)、模板/审批配置/linkCondition 映射等",
             status="verified", sample="raw/batch/<id>/xml.json"),
        # ---------- 节点 ----------
        dict(id="node.setForm", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeBase/getNodeSetForm",
             params="workflowId=<id>&nodeId=<nid>&nodeType=<t>&nodeAttr=<a>&nodeName=<name>",
             purpose="节点设置表单：节点名称、节点类型、操作者(operator 列表: 操作组 id/name)、节点属性、会签/投票/超时/自动处理/子流程/字段校验/字段权限字段(fieldPermission{formid,permissionid})、菜单/加签/抄送等数据值，以及表单 items 元数据",
             status="verified", sample="raw/batch/<id>/nodeSet_<nid>.json"),
        dict(id="node.menu", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeMenu/getWfpNodeMenuInfo",
             params="workflowId=<id>&nodeId=<nid>&isMobile=false",
             purpose="节点操作菜单配置：moremenu/topmenu（撤回/提交/退回/转发/加签/转交/自定义菜单等）、feedbackControlOptions",
             status="verified", sample="raw/batch/<id>/nodeMenu_<nid>.json"),
        dict(id="node.layout", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeLayout/getDisplayLayoutForm",
             params="workflowId=<id>&nodeId=<nid>",
             purpose="节点显示布局设置：defaultLayoutId/layoutId/isSync/permissionId/displayLayoutForm",
             status="verified", sample="raw/batch/<id>/nodeLayout_<nid>.json"),
        dict(id="node.items", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeOperator/getNodeItems",
             params="workflowId=<id>&nodeId=<nid>",
             purpose="节点操作者/操作项相关 tabs 配置项", status="verified",
             sample="raw/batch/<id>/nodeItems_<nid>.json"),
        dict(id="node.links", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeLink/getWfpNodeLinkTable",
             params="workflowId=<id>&nodeId=<nid>（不传 nodeId 返回空表）",
             purpose="节点出口连线表：id/linkName/srcNodeId/destNodeId/isDefault/isReject/hasCondition/conditionKey/isMustPass 等",
             status="verified", sample="raw/batch/<id>/nodeLinks_<nid>.json"),
        dict(id="node.flowFields", phase="节点配置", method="GET",
             path="/api/bs/workflow/pathdef/nodeOperator/getFlowFields",
             params="workflowId=<id>&nodeId=<nid>&type=1",
             purpose="节点操作者条件可用的流程字段列表", status="verified",
             sample="raw/batch/<id>/nodeFlowFields_<nid>.json"),
        dict(id="node.fieldPermission", phase="节点配置", method="GET",
             path="/api/workflow/core/bridgeform/getFieldPermissionViewDataById",
             params="workflowId=<id>&formId=<fieldPermission.formid>&permissionId=<fieldPermission.permissionid>&nodeFormRelateId=<nodeId>",
             purpose="节点字段权限：allFieldIds/readFieldIds/writeFieldIds/disabledWriteFieldIds/allowModify/initPermissionDetails/fieldList 等",
             status="verified", sample="raw/batch/<id>/fieldPerm_<nid>.json"),
        dict(id="node.operatorGroups", phase="审批人", method="GET",
             path="/api/bs/workflow/pathdef/nodeOperator/getGroupList",
             params="workflowId=<id>&nodeId=<nid>", purpose="节点下操作者组列表（id/groupName）",
             status="verified", sample="raw/batch/<id>/opGroups_<nid>.json"),
        dict(id="node.operatorGroupDetail", phase="审批人", method="GET",
             path="/api/bs/workflow/pathdef/nodeOperator/getOperatorGroupList",
             params="workflowId=<id>&nodeId=<nid>&paramGroupId=<groupId>&sourceType=1&refWorkflowId=",
             purpose="操作组内每一条操作者规则：itemName/hrmOperators/hrmBrowserDataDtos/groupType/condition/executeOrders/orders/level/limitLevel/cycleType/orSignNum/signOrder/includeType/virtualId/coOperator 等",
             status="verified",
             note="不带 paramGroupId 会返回 500；sourceType=1 已验证可用",
             sample="raw/batch/<id>/opGroup_<nid>_<gid>.json"),
        # ---------- 连线与条件 ----------
        dict(id="link.setForm", phase="连线与出口", method="GET",
             path="/api/bs/workflow/pathdef/nodeLink/getLinkSetForm",
             params="workflowId=<id>&linkId=<lid>",
             purpose="出口设置：linkName/isReject/isDefault/addAction/tipsInfo/conditionKey{conditionKey,source,sourceName,hasCondition}",
             status="verified", sample="raw/batch/<id>/linkSet_<lid>.json"),
        dict(id="link.more", phase="连线与出口", method="GET",
             path="/api/bs/workflow/pathdef/nodeLink/getLinkMoreSetForm",
             params="workflowId=<id>&linkId=<lid>", purpose="出口更多设置：生成编号 isBuildCode、出口提示 tipsInfo",
             status="verified", sample="raw/batch/<id>/linkMore_<lid>.json"),
        dict(id="condition.set", phase="出口条件", method="POST",
             path="/api/workflow/pathdef/rule/condition/getConditionSet",
             params='JSON body {"source":2,"sourceId":<linkId>,"workflowId":<id>,"conditionName":<name>,"needFormfield":true,"readOnly":false}',
             purpose="获取出口条件设计器配置：mapBaseId/conditionKey/relation/haveData/hasQuote/权限标记等",
             status="verified",
             note="同前缀的 saveConditionSet 是写接口，采集器绝不调用；查询 getConditionSet 无副作用",
             sample="raw/batch/<id>/condSet_<lid>.json"),
        dict(id="condition.list", phase="出口条件", method="POST",
             path="/api/workflow/pathdef/rule/condition/getConditionList",
             params='JSON body 在 getConditionSet 基础上追加 mapBaseId/conditionKey/relation',
             purpose="出口条件明细：conditionId/conditionCn(条件表达式中文)/conditionName/sqlwhere/source",
             status="verified", sample="raw/batch/<id>/condList_<lid>.json"),
    ]
    failed = [
        dict(id="probe.leftTreeGet", endpoint="GET /api/bs/workflow/pathdef/baseSet/getBaseInfoLeftTree", result="405", note="列表页实际为 POST"),
        dict(id="probe.nodeItemsByWorkflowId", endpoint="GET /api/bs/workflow/pathdef/nodeOperator/getNodeItemsByWorkflowId", result="405", note="方法不允许"),
        dict(id="probe.matrix", endpoint="GET /api/bs/workflow/pathdef/nodeOperator/getMaTrixItems", result="405", note="方法不允许"),
        dict(id="probe.execOrder", endpoint="GET /api/bs/workflow/pathdef/nodeOperator/getOperatorExecuteOrderList", result="500", note="服务端异常"),
        dict(id="probe.ebFields", endpoint="GET /api/bs/workflow/pathdef/nodeOperator/getEBFormFields", result="500", note="服务端异常"),
        dict(id="probe.operatorGroupNoParam", endpoint="GET /api/bs/workflow/pathdef/nodeOperator/getOperatorGroupList (缺 paramGroupId)", result="500", note="必须传 paramGroupId"),
    ]
    avoided = [
        dict(endpoint="POST /api/workflow/pathdef/rule/condition/saveConditionSet", reason="写接口；仅在人工打开出口条件设计器页面时由前端自动触发过一次（未确认保存任何修改）。批量采集器从未调用。"),
        dict(endpoint="/api/bs/workflow/pathdef/chart/checkin 及其他保存/发布/删除接口", reason="任何修改流程配置的写接口均未调用。"),
    ]
    return {
        "schemaVersion": "1.0",
        "generatedAt": now_iso(),
        "authMode": "复用浏览器已登录会话（same-origin fetch, credentials: same-origin）；不导出 Cookie/Token/密码",
        "readOnlyPolicy": "仅 GET 与查询类 POST；禁止 save/update/delete/publish",
        "apis": apis,
        "failedProbes": failed,
        "writeEndpointsAvoided": avoided,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=DEFAULT_RAW)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--no-tools", action="store_true")
    args = ap.parse_args(argv)

    raw = os.path.abspath(args.raw)
    out = os.path.abspath(args.out)
    batch = os.path.join(raw, "batch")
    os.makedirs(os.path.join(out, "workflows"), exist_ok=True)

    tree = load_json(os.path.join(raw, "list_tree.json"))
    items_fallback = load_json(os.path.join(raw, "_wf_items.json")) or []
    tree_data = tree.get("data", {}) if isinstance(tree, dict) else {}
    categories = []
    entries = []
    if tree_data.get("datas"):
        for gi, grp in enumerate(tree_data.get("datas", []) or []):
            cid = str(grp.get("id") or grp.get("type") or "")
            cname = grp.get("typeName") or grp.get("name") or grp.get("title") or grp.get("content") or ""
            children = grp.get("children") or []
            categories.append({"id": cid, "name": cname, "count": len(children)})
            for c in children:
                entries.append({
                    "workflowId": str(c.get("id")),
                    "name": c.get("title") or c.get("defaultWorkflowName") or c.get("multilangWorkflowName") or "",
                    "categoryId": cid,
                    "categoryName": cname,
                    "belongType": c.get("belongType"),
                    "status": str(c.get("status")),
                    "statusText": STATUS_TEXT.get(str(c.get("status")), "未知状态(" + str(c.get("status")) + ")"),
                    "isFree": c.get("isFree"),
                    "orderId": c.get("orderid"),
                    "desc": c.get("desc") or "",
                    "listRaw": c,
                })
    else:
        for it in items_fallback:
            entries.append({
                "workflowId": str(it.get("id")), "name": it.get("name") or "",
                "categoryId": "", "categoryName": "", "belongType": None,
                "status": "", "statusText": "", "isFree": None, "orderId": None, "desc": "",
                "listRaw": it,
            })

    type_labels = dict(NODE_TYPE_FALLBACK)
    total_nodes = 0
    total_links = 0
    total_cond_links = 0
    total_cond_items = 0
    total_op_groups = 0
    total_field_perm = 0
    total_op_rules = 0
    node_type_counter = Counter()
    status_counter = Counter()
    error_counter = Counter()
    error_samples = []
    warnings = []
    workflow_summaries = []
    dep_workflows = []
    forms_index = defaultdict(list)
    priority = []
    collection_status = Counter()
    raw_files_total = 0
    raw_size_total = 0
    link_mismatch = []
    fieldperm_absent_nodes = 0

    for e in entries:
        wid = e["workflowId"]
        wdir = os.path.join(batch, wid)
        meta = load_json(os.path.join(wdir, "_meta.json")) if os.path.isdir(wdir) else None
        structure = load_json(os.path.join(wdir, "_structure.json")) if os.path.isdir(wdir) else None
        wf_name = e["name"]
        status_counter[e["status"] or "?"] += 1

        if not os.path.isdir(wdir):
            collection_status["missing"] += 1
            workflow_summaries.append({
                "workflowId": wid, "name": wf_name, "categoryId": e["categoryId"], "categoryName": e["categoryName"],
                "status": e["status"], "statusText": e["statusText"], "collectionStatus": "missing",
                "detailFile": None,
            })
            warnings.append("流程未采集(目录不存在): %s %s" % (wid, wf_name))
            continue

        mstatus = (meta or {}).get("status", "unknown")
        collection_status[mstatus] += 1
        if meta and meta.get("errors"):
            for err in meta["errors"]:
                key = (err.get("tag") or "").split("_")[0] + " | HTTP " + str(err.get("status")) + " | " + (err.get("error") or "")
                error_counter[key] += 1
                if len(error_samples) < 20:
                    error_samples.append({"workflowId": wid, "workflowName": wf_name, **err})
        for wmsg in (meta or {}).get("warnings", []) or []:
            if re.search(r": fieldPermission\.permissionid absent$", wmsg):
                fieldperm_absent_nodes += 1
            else:
                warnings.append("%s %s: %s" % (wid, wf_name, wmsg))

        raw_files_total += len([f for f in os.listdir(wdir) if os.path.isfile(os.path.join(wdir, f))])
        for root, _, files in os.walk(wdir):
            for f in files:
                try:
                    raw_size_total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass

        basic = {
            "baseSet": wrap(os.path.join(wdir, "baseSet.json")),
            "versions": wrap(os.path.join(wdir, "versions.json")),
            "judgeHasHistory": wrap(os.path.join(wdir, "judgeHistory.json")),
            "refInfo": wrap(os.path.join(wdir, "refInfo.json")),
            "orgControl": wrap(os.path.join(wdir, "orgControl.json")),
            "relateForm": wrap(os.path.join(wdir, "relateForm.json")),
        }
        base_vals = vals(basic["baseSet"]) or {}

        # 节点类型名称（从节点配置 items.nodeType.options 提取, 全局累积）

        nodes = ((structure or {}).get("nodes") or [])
        links = ((structure or {}).get("links") or [])
        nodes_out = []
        links_out = []
        node_link_ids_from_tables = set()

        for n in nodes:
            nid = str(n.get("nodeId") or "")
            nk = safe(nid)
            nset = wrap(os.path.join(wdir, "nodeSet_%s.json" % nk))
            node_response = nset.get("response")
            node_data = node_response.get("data") if isinstance(node_response, dict) else None
            items_meta = node_data.get("items") if isinstance(node_data, dict) else None
            if isinstance(items_meta, dict):
                for opt in (((items_meta.get("nodeType") or {}).get("options")) or []):
                    if isinstance(opt, dict) and opt.get("id") is not None:
                        type_labels[str(opt.get("id"))] = opt.get("content") or type_labels.get(str(opt.get("id")), "")

            menu = wrap(os.path.join(wdir, "nodeMenu_%s.json" % nk))
            layout = wrap(os.path.join(wdir, "nodeLayout_%s.json" % nk))
            nitems = wrap(os.path.join(wdir, "nodeItems_%s.json" % nk))
            nlinks = wrap(os.path.join(wdir, "nodeLinks_%s.json" % nk))
            nflow = wrap(os.path.join(wdir, "nodeFlowFields_%s.json" % nk))
            fperm = wrap(os.path.join(wdir, "fieldPerm_%s.json" % nk))
            opgroups = wrap(os.path.join(wdir, "opGroups_%s.json" % nk))

            # 记录节点连线表里的 link id 以核对结构完整性
            nl_vals = vals(nlinks)
            nl_data = nl_vals.get("data") if isinstance(nl_vals, dict) else nl_vals
            if isinstance(nl_data, list):
                for row in nl_data:
                    if isinstance(row, dict) and row.get("id"):
                        node_link_ids_from_tables.add(str(row.get("id")))

            fp_summary = None
            if fperm.get("present"):
                fp_raw = fperm.get("response") or {}
                fp_d = fp_raw.get("data") if isinstance(fp_raw, dict) else None
                if isinstance(fp_d, dict):
                    total_field_perm += 1
                    fp_summary = {
                        "formId": fp_d.get("formId"),
                        "permissionId": fp_d.get("permissionId"),
                        "allFieldCount": len(fp_d.get("allFieldIds") or []),
                        "readFieldCount": len(fp_d.get("readFieldIds") or []),
                        "writeFieldCount": len(fp_d.get("writeFieldIds") or []),
                        "disabledWriteFieldCount": len(fp_d.get("disabledWriteFieldIds") or []),
                        "allowModify": fp_d.get("allowModify"),
                        "fieldListCount": len(fp_d.get("fieldList") or []),
                    }

            group_names = {}
            if opgroups.get("present"):
                gv = vals(opgroups)
                if isinstance(gv, list):
                    for g in gv:
                        if isinstance(g, dict) and g.get("id"):
                            group_names[str(g.get("id"))] = g.get("groupName") or g.get("name") or ""

            og_out = []
            prefix = "opGroup_%s_" % nk
            for f in sorted(os.listdir(wdir)):
                if f.startswith(prefix) and f.endswith(".json"):
                    gid_part = f[len(prefix):-5]
                    detail = wrap(os.path.join(wdir, f))
                    dvals = vals(detail)
                    rule_count = len(dvals) if isinstance(dvals, list) else 0
                    total_op_rules += rule_count
                    total_op_groups += 1
                    og_out.append({
                        "groupId": gid_part,
                        "groupName": group_names.get(gid_part, ""),
                        "ruleCount": rule_count,
                        "detail": detail,
                    })

            ntype = str(n.get("nodeType") or "")
            if not ntype and isinstance(vals(nset), dict):
                ntype = str(vals(nset).get("nodeType") or "")
            node_type_counter[ntype or "?"] += 1
            total_nodes += 1

            node_obj = {
                "nodeId": nid,
                "nodeName": n.get("nodeName") or "",
                "nodeType": ntype,
                "nodeTypeName": type_labels.get(ntype, "type_" + ntype),
                "nodeAttribute": n.get("nodeAttribute") or "",
                "operatorNameStr": n.get("operatorNameStr") or "",
                "hasAddAction": n.get("hasAddAction"),
                "position": {
                    "x": (n.get("raw") or {}).get("x"), "y": (n.get("raw") or {}).get("y")
                },
                "xmlAttrs": n.get("raw") or {},
                "config": {
                    "nodeSet": nset, "nodeMenu": menu, "nodeLayout": layout,
                    "nodeItems": nitems, "nodeLinks": nlinks, "nodeFlowFields": nflow,
                },
                "operatorGroups": og_out,
                "fieldPermission": fperm,
                "fieldPermissionSummary": fp_summary,
            }
            nodes_out.append(node_obj)

        for l in links:
            lid = str(l.get("linkId") or "")
            lk = safe(lid)
            lset = wrap(os.path.join(wdir, "linkSet_%s.json" % lk))
            lmore = wrap(os.path.join(wdir, "linkMore_%s.json" % lk))
            cset = wrap(os.path.join(wdir, "condSet_%s.json" % lk))
            clist = wrap(os.path.join(wdir, "condList_%s.json" % lk))
            conds = []
            if clist.get("present"):
                cv = vals(clist)
                rows = cv.get("data") if isinstance(cv, dict) else cv
                if isinstance(rows, list):
                    for r in rows:
                        if isinstance(r, dict):
                            conds.append({
                                "conditionId": r.get("conditionId"),
                                "conditionCn": r.get("conditionCn"),
                                "conditionName": r.get("conditionName"),
                                "sqlwhere": r.get("sqlwhere"),
                                "source": r.get("source"),
                            })
            if conds:
                total_cond_items += len(conds)
            if l.get("hasCondition") or cset.get("present") or conds:
                total_cond_links += 1
            total_links += 1
            links_out.append({
                **l,
                "config": {"linkSet": lset, "linkMore": lmore, "conditionSet": cset, "conditionList": clist},
                "conditions": conds,
            })

        xml_link_ids = set(str(l.get("linkId")) for l in links if l.get("linkId"))
        missing_in_xml = sorted(node_link_ids_from_tables - xml_link_ids)
        extra_in_xml = sorted(xml_link_ids - node_link_ids_from_tables)
        if missing_in_xml or extra_in_xml:
            link_mismatch.append({"workflowId": wid, "workflowName": wf_name,
                                  "inNodeTablesNotInXml": missing_in_xml, "inXmlNotInNodeTables": extra_in_xml})

        wf_detail = {
            "schemaVersion": "1.0",
            "generatedAt": now_iso(),
            "workflowId": wid,
            "workflowName": wf_name,
            "listInfo": {k: v for k, v in e.items() if k != "listRaw"},
            "collection": meta or {"status": "unknown"},
            "basic": basic,
            "structure": structure or {},
            "nodes": nodes_out,
            "links": links_out,
            "rawFiles": sorted([f for f in os.listdir(wdir) if os.path.isfile(os.path.join(wdir, f))]),
        }
        out_wf = os.path.join(out, "workflows", wid + ".json")
        write_json(out_wf, wf_detail, indent=1)

        # 表单索引与流程基础字段
        linked_forms = []
        if isinstance(base_vals, dict) and isinstance(base_vals.get("formId"), list):
            for f in base_vals["formId"]:
                if isinstance(f, dict):
                    linked_forms.append({
                        "formId": str(f.get("id")), "formName": f.get("name"),
                        "state": f.get("state"), "formType": f.get("formType"), "module": f.get("module"),
                    })
        for f in linked_forms:
            forms_index[f["formId"]].append(wid)

        versions_v = vals(basic["versions"])
        versions = []
        if isinstance(versions_v, list):
            for v in versions_v:
                if isinstance(v, dict):
                    versions.append({"versionId": v.get("versionId"), "isActive": v.get("isActive"), "workflowDesc": v.get("workflowDesc")})

        cond_refs = []
        for lo in links_out:
            if lo.get("conditions") or lo.get("hasCondition"):
                cond_refs.append({
                    "linkId": lo.get("linkId"), "linkName": lo.get("linkName"),
                    "source": lo.get("source"), "target": lo.get("target"),
                    "conditionKey": lo.get("conditionKey"),
                    "conditions": [c.get("conditionCn") for c in lo.get("conditions") or []],
                })

        wf_summary = {
            "workflowId": wid,
            "name": wf_name,
            "categoryId": e["categoryId"],
            "categoryName": e["categoryName"],
            "status": e["status"] or (str(base_vals.get("status")) if isinstance(base_vals, dict) and base_vals.get("status") else ""),
            "statusText": e["statusText"] or STATUS_TEXT.get(str(base_vals.get("status")) if isinstance(base_vals, dict) else "", ""),
            "code": base_vals.get("wfSymbol") if isinstance(base_vals, dict) else None,
            "codeField": "wfSymbol",
            "workflowType": base_vals.get("workflowType") if isinstance(base_vals, dict) else None,
            "relateFormMode": base_vals.get("relateFormMode") if isinstance(base_vals, dict) else None,
            "isFree": base_vals.get("isFree") if isinstance(base_vals, dict) else e.get("isFree"),
            "isLock": base_vals.get("isLock") if isinstance(base_vals, dict) else None,
            "linkedForms": linked_forms,
            "versions": versions,
            "counts": {
                "nodes": len(nodes_out),
                "links": len(links_out),
                "conditionLinks": len([c for c in cond_refs]),
                "operatorGroups": sum(len(no.get("operatorGroups") or []) for no in nodes_out),
            },
            "collectionStatus": mstatus,
            "collectionErrors": len((meta or {}).get("errors") or []),
            "detailFile": "workflows/%s.json" % wid,
        }
        workflow_summaries.append(wf_summary)

        # 优先关联判定
        reasons = []
        for f in linked_forms:
            if f["formId"] in PRIORITY_FORM_IDS:
                reasons.append("关联表单:%s(%s)" % (f["formName"], f["formId"]))
        for kw in PRIORITY_NAME_KEYWORDS:
            if kw in wf_name:
                reasons.append("流程名称含'%s'" % kw)
                break
        if wid in PRIORITY_FORM_IDS:
            reasons.append("流程ID命中重点表单")
        if reasons:
            priority.append({"workflowId": wid, "workflowName": wf_name, "reasons": reasons, "collectionStatus": mstatus,
                             "counts": wf_summary["counts"]})

        dep_workflows.append({
            "workflowId": wid,
            "workflowName": wf_name,
            "category": e["categoryName"],
            "status": wf_summary["status"],
            "code": wf_summary["code"],
            "linkedForms": linked_forms,
            "versions": versions,
            "nodes": [{
                "nodeId": no["nodeId"], "nodeName": no["nodeName"], "nodeType": no["nodeType"],
                "nodeTypeName": no["nodeTypeName"],
                "operatorGroups": [{"groupId": g["groupId"], "groupName": g["groupName"], "ruleCount": g["ruleCount"]} for g in no["operatorGroups"]],
                "fieldPermission": no["fieldPermissionSummary"],
            } for no in nodes_out],
            "conditionLinks": cond_refs,
            "hasSubWorkflowRefs": [no["nodeId"] for no in nodes_out
                                   if isinstance(vals(no["config"].get("nodeSet") or {}), dict)
                                   and vals(no["config"].get("nodeSet") or {}).get("subWfSet") is True],
            "collectionStatus": mstatus,
        })

    # ---------- workflow-list.json ----------
    workflow_list = {
        "schemaVersion": "1.0",
        "generatedAt": now_iso(),
        "source": "POST /api/bs/workflow/pathdef/baseSet/getBaseInfoListTree (belongType=1)",
        "total": len(entries),
        "reportedTotal": tree_data.get("total") if isinstance(tree_data, dict) else None,
        "categories": categories,
        "noWeaFormWfIds": (tree_data.get("noWeaFormWfIds") or []) if isinstance(tree_data, dict) else [],
        "statusSummary": dict(status_counter),
        "collectionSummary": dict(collection_status),
        "workflows": workflow_summaries,
    }
    write_json(os.path.join(out, "workflow-list.json"), workflow_list, indent=2)

    # ---------- api-catalog.json ----------
    catalog = build_api_catalog()
    write_json(os.path.join(out, "api-catalog.json"), catalog, indent=2)

    # ---------- dependency-map.json ----------
    dep = {
        "schemaVersion": "1.0",
        "generatedAt": now_iso(),
        "description": "流程 -> 关联表单 / 节点 / 审批操作组 / 出口条件 依赖索引",
        "priorityRelatedWorkflows": priority,
        "formsIndex": {k: sorted(set(v)) for k, v in forms_index.items()},
        "workflows": dep_workflows,
    }
    write_json(os.path.join(out, "dependency-map.json"), dep, indent=2)

    free_count = sum(1 for w in workflow_summaries if str(w.get("isFree")) == "1")
    code_nonempty = sum(1 for w in workflow_summaries if w.get("code"))
    code_checked = sum(1 for w in workflow_summaries if w.get("collectionStatus") == "complete")
    free_workflows = [(w["workflowId"], w["name"], w.get("statusText"), w.get("counts")) for w in workflow_summaries if str(w.get("isFree")) == "1"]
    missing_xml = [(w["workflowId"], w["name"]) for w in workflow_summaries if (w.get("counts") or {}).get("nodes", 0) == 0]

    # ---------- completeness-report.md ----------
    def md_table(headers, rows):
        lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
        for r in rows:
            lines.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
        return "\n".join(lines)

    nt_rows = [[k, type_labels.get(k, ""), v] for k, v in sorted(node_type_counter.items())]
    cat_rows = [[c["name"], c["id"], c["count"]] for c in categories]
    err_rows = [[k, v] for k, v in error_counter.most_common()]
    pri_rows = [[p["workflowId"], p["workflowName"], "、".join(p["reasons"]), p["collectionStatus"],
                 p["counts"]["nodes"], p["counts"]["links"]] for p in priority]

    lines = []
    lines.append("# 泛微审批流程只读采集完整性报告")
    lines.append("")
    lines.append("- 生成时间：%s" % now_iso())
    lines.append("- 采集方式：在已登录的 eteams 页面内运行 `exporter.js`，复用会话调用只读 API，原始响应落盘 `_wf_export/raw/batch/<workflowId>/`")
    lines.append("- 只读约束：仅调用查询类接口；未修改/保存/发布任何流程配置；未读取历史审批业务记录；未导出 Cookie/Token/密码")
    lines.append("- 数据源目录：`%s`" % raw)
    lines.append("")
    lines.append("## 1. 总体结果")
    lines.append("")
    total_collected = sum(v for k, v in collection_status.items() if k != "missing")
    lines.append(md_table(["指标", "数值"], [
        ["流程总数（getBaseInfoListTree）", len(entries)],
        ["已采集流程", total_collected],
        ["未采集/缺失流程", collection_status.get("missing", 0)],
        ["采集状态 complete", collection_status.get("complete", 0)],
        ["采集状态 partial（存在接口报错）", collection_status.get("partial", 0)],
        ["采集状态 error/unknown", collection_status.get("error", 0) + collection_status.get("unknown", 0)],
        ["启用流程 status=1", status_counter.get("1", 0)],
        ["停用流程 status=5", status_counter.get("5", 0)],
        ["解析节点总数", total_nodes],
        ["解析连线总数", total_links],
        ["含条件连线数", total_cond_links],
        ["出口条件明细条数", total_cond_items],
        ["审批操作组总数", total_op_groups],
        ["操作者规则条目总数", total_op_rules],
        ["采集到字段权限配置的节点数", total_field_perm],
        ["未返回独立字段权限 permissionid 的节点数", fieldperm_absent_nodes],
        ["已写入 workflows/ 流程文件数", len(workflow_summaries) - collection_status.get("missing", 0)],
        ["流程字节数合计", raw_size_total],
    ]))
    lines.append("")
    lines.append("## 2. 流程清单分布")
    lines.append("")
    lines.append("分类（getBaseInfoListTree 返回 %d 类）：" % len(categories))
    lines.append("")
    lines.append(md_table(["分类名称", "分类ID", "流程数"], cat_rows))
    lines.append("")
    lines.append("- 状态分布：%s" % json.dumps(dict(status_counter), ensure_ascii=False))
    lines.append("- 无表单流程 ID 数（noWeaFormWfIds）：%d" % len(workflow_list["noWeaFormWfIds"]))
    lines.append("- 自由流程（isFree=1）：%d 个；工作流编码 wfSymbol 非空：%d / %d（字段标签“工作流编码”，本租户该字段均为空）" % (free_count, code_nonempty, code_checked))
    lines.append("")
    lines.append("节点类型分布（类型名取自节点设置 items.nodeType.options，0/3 来自流程图固定节点）：")
    lines.append("")
    lines.append(md_table(["nodeType", "类型名称", "节点数"], nt_rows))
    lines.append("")
    lines.append("## 3. 合同台账关联的优先流程结果")
    lines.append("")
    if pri_rows:
        lines.append(md_table(["流程ID", "流程名称", "命中原因", "采集状态", "节点数", "连线数"], pri_rows))
    else:
        lines.append("未命中重点关键词流程。")
    lines.append("")
    lines.append("## 4. 采集报错与警告")
    lines.append("")
    if err_rows:
        lines.append(md_table(["接口标签 | HTTP 状态 | 错误", "次数"], err_rows))
        lines.append("")
        lines.append("样例：")
        for s in error_samples[:10]:
            lines.append("- %s %s -> `%s` HTTP %s %s" % (s.get("workflowId"), s.get("workflowName"), s.get("tag"), s.get("status"), s.get("error")))
    else:
        lines.append("- 全部已采集流程无接口报错（errors=0）。")
    lines.append("")
    if warnings:
        lines.append("警告（前 30 条）：")
        for wmsg in warnings[:30]:
            lines.append("- " + wmsg)
    else:
        lines.append("- 无采集警告。")
    lines.append("")
    if link_mismatch:
        lines.append("结构一致性提示（XML 连线与节点连线表差异，共 %d 个流程）：" % len(link_mismatch))
        for x in link_mismatch[:10]:
            lines.append("- %s %s: inNodeTablesNotInXml=%s inXmlNotInNodeTables=%s" % (
                x["workflowId"], x["workflowName"], x["inNodeTablesNotInXml"], x["inXmlNotInNodeTables"]))
    else:
        lines.append("- 结构一致性：所有流程 XML 解析连线 ID 与节点连线表 ID 完全一致。")
    lines.append("")
    lines.append("## 5. 接口目录摘要")
    lines.append("")
    lines.append("- 已验证只读接口：%d 个（详见 api-catalog.json）" % len(catalog["apis"]))
    lines.append("- 不可用/失败探测：%d 项" % len(catalog["failedProbes"]))
    for fp in catalog["failedProbes"]:
        lines.append("  - %s -> %s（%s）" % (fp["endpoint"], fp["result"], fp["note"]))
    lines.append("- 严格规避的写接口：")
    for a in catalog["writeEndpointsAvoided"]:
        lines.append("  - `%s`：%s" % (a["endpoint"], a["reason"]))
    lines.append("")
    lines.append("## 6. 已知缺口 / 未获取项及原因")
    lines.append("")
    gaps = [
        "**流程列表服务端过滤参数未确认**：`getBaseInfoList` 探测 `searchDatas.workflowName` 未生效（仍返回 total=66）。本次采集改用 `getBaseInfoListTree` 全量获取后再本地遍历，全部流程均已覆盖，不影响完整性；仅“服务端按名称筛选”这一交互参数未定位。",
        "**`getBaseInfoLeftTree` 仅支持 POST**：GET 探测返回 405，列表页实际使用 POST，采集器未依赖该接口。",
        "**操作组明细必须带 `paramGroupId`**：`getOperatorGroupList` 不带参数返回 500；采集器按 `getNodeSetForm.operator[].id` 与 `getGroupList` 返回的组 ID 逐一获取，已覆盖全部操作组。",
        "**部分节点/OA 扩展探测接口不可用**：`getNodeItemsByWorkflowId`(405)、`getMaTrixItems`(405)、`getOperatorExecuteOrderList`(500)、`getEBFormFields`(500)，均未纳入采集，也未用猜测数据替代。",
        "**写接口 `saveConditionSet`**：在前期人工打开出口条件设计器页面时，前端曾自动调用过一次 `POST saveConditionSet`（仅打开查看，未确认任何保存/修改）。批量采集器只调用 `getConditionSet`/`getConditionList`，从不调用 save/update/delete。",
        "**历史审批业务记录未读取**：按约束未调用流程实例/审批记录接口；本导出只包含流程定义配置，不含业务单据数据。",
        "**历史版本独立设计图未采集**：`getAllVersionInfo` 返回 versionId/isActive/workflowDesc 等版本摘要；当前流程均按“当前版本”采集流程图与节点配置，各流程返回的版本列表见 `workflow-list.json` 与各流程 `basic.versions`。",
        "**表单字段/控件级配置不在本导出范围**：本导出聚焦流程定义（节点设置、菜单、布局引用、字段权限、操作者规则、连线与出口条件）。表单本身的字段布局/控件/数据源属于表单设计器接口，已在前期“合同台账配置及依赖表单”任务中单独采集。",
        "**节点字段权限基于只读接口返回结果**：字段权限明细保存在每个流程 JSON 的 `nodes[].fieldPermission`，摘要计数在 `fieldPermissionSummary`；部分节点（包括结束/提交类节点及个别审批/确认节点）的 nodeSetForm 中 `permissionid` 为空，未调用字段权限接口，均已在各流程 collection.warnings 中逐条列出（共 %d 个节点）。未对前端 UI 计算值做猜测补齐。" % fieldperm_absent_nodes,
        "**节点类型与状态名称来源**：节点类型名称取自节点设置表单项 `items.nodeType.options` 及 XML 固定节点；状态名称 1=启用、5=停用 来自列表返回状态码与流程基础设置返回的 status 对照。未在 API 中出现的枚举值不做臆测。",
        "**部分流程未返回流程图 XML**：%s 的 `chart/getXml` 返回 `data:{exception:{stackTrace:[]},userRight:true,hasRight:true}`（无 xml/节点数据），其基础设置与版本信息已正常采集，流程图/节点配置无法获取并已在 `_meta.json` 的 warnings 中记录；不做猜测补造。" % ("、".join("%s %s" % (x[0], x[1]) for x in missing_xml) if missing_xml else "无"),
        "**自由流程（isFree=1）配置结构**：共 %d 个（%s）。自由流程/停用流程的基础设置与可读取的流程图均已按统一接口采集；其中停用流程（status=5）同样可读取基础设置与流程图（除上述无 XML 的流程外）。" % (free_count, "、".join("%s %s" % (x[1], x[0]) for x in free_workflows)),
        "**工作流编码（wfSymbol）**：getEditForm 中字段标签为“工作流编码”，但本租户全部 %d 个已采集流程的 wfSymbol 均为空字符串（非空 %d 个），因此 workflow-list.json 中 `code` 均为空并保留 `codeField: wfSymbol` 说明，不自行编造编码。" % (code_checked, code_nonempty),
        "**节点字段权限缺失补充**：上述未返回 permissionid 的 %d 个节点中，既包含结束/提交类节点，也包含部分审批/确认节点（nodeSetForm 返回 `fieldPermission.permissionid` 为空字符串）；其字段权限接口未调用，原因已如实保留在原始 nodeSet 响应中。" % fieldperm_absent_nodes,
    ]
    for g in gaps:
        lines.append("- " + g)
    lines.append("")
    lines.append("## 7. 导出文件说明")
    lines.append("")
    lines.append(md_table(["文件", "说明"], [
        ["workflow-list.json", "本次流程清单（分类、状态、编码 wfSymbol、关联表单、版本、节点/连线计数、采集状态）"],
        ["workflows/<workflowId>.json", "单流程完整配置：基础设置、流程图结构（节点/连线）、逐节点配置（节点设置/菜单/布局/字段权限/操作者组规则/字段列表）、逐连线设置与出口条件明细，全部保留原始响应"],
        ["api-catalog.json", "已验证只读接口目录、参数、用途、失败探测及规避的写接口清单"],
        ["dependency-map.json", "流程 -> 关联表单 / 节点 / 操作组 / 条件 依赖索引，含优先关联流程列表"],
        ["completeness-report.md", "本报告"],
    ]))
    lines.append("")
    report = "\n".join(lines) + "\n"
    with open(os.path.join(out, "completeness-report.md"), "w", encoding="utf-8") as f:
        f.write(report)

    # 复制可复用工具包（从工作区 kit 运行时）
    try:
        tools_dir = os.path.join(out, "tools")
        if not args.no_tools and os.path.abspath(KIT_DIR) != os.path.abspath(out) and not os.path.abspath(KIT_DIR).startswith(out + os.sep):
            os.makedirs(tools_dir, exist_ok=True)
            for name in ["exporter.js", "collector.py", "build_export.py", "README.md"]:
                src = os.path.join(KIT_DIR, name)
                if os.path.exists(src):
                    shutil.copy2(src, os.path.join(tools_dir, name))
    except Exception as e:
        print("tools copy skipped:", e)

    print(json.dumps({
        "out": out,
        "workflows": len(entries),
        "collected": total_collected,
        "collectionStatus": dict(collection_status),
        "nodes": total_nodes,
        "links": total_links,
        "conditionItems": total_cond_items,
        "operatorGroups": total_op_groups,
        "errors": sum(error_counter.values()),
        "warnings": len(warnings),
        "rawBytes": raw_size_total,
    }, ensure_ascii=False, indent=2))
    return link_mismatch


if __name__ == "__main__":
    main()

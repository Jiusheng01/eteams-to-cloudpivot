"""Prepare the browser collector or assemble a captured e-teams application."""

import argparse
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORKFLOW = REPO / "engineering/eteams-workflow-export"
FORM = REPO / "skills/eteams-to-cloudpivot-v3/scripts/export_old_form.js"
CAPTURE = HERE / "capture.js"
ID = re.compile(r"[0-9]+")
RAW_FILE = re.compile(r"[a-zA-Z0-9_-]+\.json")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def form_key(form):
    module, form_id = form["module"], form["formId"]
    if module not in {"workflow", "biaoge"} or not isinstance(form_id, str) or not ID.fullmatch(form_id):
        raise ValueError(f"无效的表单标识 {module}/{form_id}")
    return module + "/" + form_id


def prepare(out):
    sources = [FORM, WORKFLOW / "exporter.js", CAPTURE]
    code = "\n".join(source.read_text(encoding="utf-8") for source in sources)
    with out.open("x", encoding="utf-8") as snippet:
        snippet.write("(() => {\nconst eteamsAppBundle = true;\n")
        snippet.write(code + "\n")
        snippet.write("""
if (window.__eteamsAppCaptureJob) return window.__eteamsAppCaptureJob;
const job = captureEteamsApplication().finally(() => { delete window.__eteamsAppCaptureJob; });
window.__eteamsAppCaptureJob = job;
return job;
})();
""")


def workflow_input(capture, raw):
    raw.mkdir()
    tree = capture["workflowTree"]
    selected = {}
    for group in tree["data"]["datas"]:
        for item in group["children"]:
            workflow_id = item["id"]
            if not isinstance(workflow_id, str) or not ID.fullmatch(workflow_id) or workflow_id in selected:
                raise ValueError(f"无效或重复的流程 ID {workflow_id}")
            selected[workflow_id] = item
    if len(selected) != capture["discovery"]["selected"]:
        raise ValueError("流程数量与采集清单不一致")
    write_json(raw / "list_tree.json", tree)
    for path, content in capture["workflowFiles"].items():
        workflow_id, separator, filename = path.partition("/")
        if (not separator or workflow_id not in selected or not RAW_FILE.fullmatch(filename)
                or not isinstance(content, str)):
            raise ValueError(f"无效的流程原始文件路径或内容 {path}")
        destination = raw / "batch" / workflow_id / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content.encode("utf-8"))
    return selected


def build_workflows(raw, output):
    spec = importlib.util.spec_from_file_location("eteams_workflow_build", WORKFLOW / "build_export.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder.main(["--raw", str(raw), "--out", str(output), "--no-tools"])


def form_dependencies(bundle):
    if bundle["source"] == "eteams-new-form":
        layout = json.loads(bundle["layout"])["data"]["formLayout"]
        pending = [
            comp["config"] for page in layout["pageLayouts"] for comp in page["comps"]
            if not comp.get("deleteType") and not comp["config"].get("isDelete")
        ]
    else:
        preview = json.loads(bundle["preview"])
        pending = [json.loads(preview["formLayout"]["layoutDetail"])]
        for field in json.loads(bundle["fields"])["fieldLayoutList"]:
            data = field.get("layoutDetail") if isinstance(field, dict) else None
            if data:
                pending.append(json.loads(data) if isinstance(data, str) else data)
    references = set()
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            target_id = node.get("sformId")
            if node.get("type") == "FormData" and target_id:
                if isinstance(target_id, (str, int)) and ID.fullmatch(str(target_id)):
                    references.add(str(target_id))
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    return sorted(references)


def assemble(capture, output, staging):
    if capture["schema"] != "eteams-app-capture/1":
        raise ValueError("不支持的采集文件版本")
    root = capture["root"]
    root_key = form_key(root)
    expected = {form_key(form): form for form in capture["expectedForms"]}
    if root_key not in expected:
        raise ValueError("采集清单缺少当前表单")
    issues = list(capture["issues"])
    form_index = {}
    cross_form_ids = {}
    for form in capture["forms"]:
        bundle = form["bundle"]
        key = form_key(bundle)
        source = bundle["source"]
        version = bundle["exportSchemaVersion"]
        if key in form_index or key not in expected or (source, version) not in {
            ("eteams-new-form", 6), ("eteams-old-form", 4)
        }:
            raise ValueError(f"无效或重复的 V6 表单配置 {key}")
        required = ("layout",) if source == "eteams-new-form" else ("preview", "fields")
        if any(not isinstance(bundle.get(field), str) or not bundle[field] for field in required):
            raise ValueError(f"缺少表单原始响应 {key}")
        detail = "forms/" + key + ".json"
        write_json(output / detail, bundle)
        form_index[key] = {
            "formId": bundle["formId"], "module": bundle["module"], "name": form["name"],
            "source": source, "layoutMultiId": bundle["layoutMultiId"], "detailFile": detail,
            "status": "partial" if bundle["issues"] else "complete",
            "templateIds": sorted(bundle["templates"]),
        }
        issues.extend({"formKey": key, **issue} for issue in bundle["issues"])
        try:
            cross_form_ids[key] = form_dependencies(bundle)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            issues.append({"kind": "form_dependencies_unreadable", "formKey": key, "detail": str(exc)})
    for key, form in expected.items():
        if key not in form_index:
            form_index[key] = {**form, "status": "missing", "detailFile": None}
            issues.append({"kind": "form_missing", "formKey": key})

    raw = output / "raw/workflows"
    raw.parent.mkdir(parents=True, exist_ok=True)
    selected = workflow_input(capture, raw)
    workflow_build = staging / "workflow-build"
    link_mismatches = build_workflows(raw, workflow_build)
    issues.extend({"kind": "workflow_link_mismatch", **item} for item in link_mismatches)
    workflow_list = read_json(workflow_build / "workflow-list.json")
    workflow_deps = read_json(workflow_build / "dependency-map.json")
    shutil.move(workflow_build / "workflows", output / "workflows")
    for name in ("workflow-list.json", "api-catalog.json"):
        shutil.move(workflow_build / name, output / name)
    workflows = workflow_list["workflows"]

    mapping = {}
    for relation in capture["relations"]:
        key, workflow_id = form_key(relation), relation["workflowId"]
        if key not in expected or workflow_id not in selected:
            raise ValueError("表单流程关联指向采集范围外的对象")
        entry = mapping.setdefault((workflow_id, key), {
            "workflowId": workflow_id, "formKey": key,
            "formId": relation["formId"], "module": relation["module"],
            "formDetailFile": form_index[key]["detailFile"], "evidence": [],
        })
        if relation["evidence"] not in entry["evidence"]:
            entry["evidence"].append(relation["evidence"])

    actual_pairs = set()
    for workflow in workflows:
        workflow_id = workflow["workflowId"]
        for form in workflow.get("linkedForms", []):
            try:
                key = form_key(form)
            except ValueError:
                issues.append({"kind": "invalid_linked_form", "workflowId": workflow_id, "form": form})
                continue
            pair = (workflow_id, key)
            actual_pairs.add(pair)
            if pair not in mapping:
                issues.append({"kind": "binding_changed", "workflowId": workflow_id, "formKey": key})
                mapping[pair] = {"workflowId": workflow_id, "formKey": key, "formId": form["formId"],
                                 "module": form["module"], "formDetailFile": form_index.get(key, {}).get("detailFile"),
                                 "evidence": []}
            mapping[pair]["evidence"].append("collected_workflow_base_set")

        detail_path = workflow.get("detailFile")
        if workflow["collectionStatus"] != "complete":
            issues.append({"kind": "workflow_incomplete", "workflowId": workflow_id,
                           "status": workflow["collectionStatus"]})
        if detail_path:
            detail = read_json(output / detail_path)
            collection = detail["collection"]
            issues.extend({"kind": "workflow_api_error", "workflowId": workflow_id, **error}
                          for error in collection.get("errors", []))
            issues.extend({"kind": "workflow_warning", "workflowId": workflow_id, "detail": warning}
                          for warning in collection.get("warnings", []))
    for pair in mapping.keys() - actual_pairs:
        workflow_id, key = pair
        if "workflow_base_set" in mapping[pair]["evidence"]:
            issues.append({"kind": "binding_not_confirmed_in_capture", "workflowId": workflow_id, "formKey": key})
    for workflow in workflow_deps["workflows"]:
        if workflow["hasSubWorkflowRefs"]:
            issues.append({"kind": "subworkflow_reference", "workflowId": workflow["workflowId"],
                           "nodeIds": workflow["hasSubWorkflowRefs"]})

    relations = [mapping[key] for key in sorted(mapping)]
    cross_form_links = []
    for key, ids in cross_form_ids.items():
        for target_id in ids:
            matches = [candidate for candidate, form in form_index.items() if form["formId"] == target_id]
            target_key = matches[0] if len(matches) == 1 else None
            target_file = form_index[target_key]["detailFile"] if target_key else None
            link = {"formKey": key, "targetFormId": target_id, "targetFormKey": target_key,
                    "targetDetailFile": target_file, "evidence": "FormData.sformId"}
            cross_form_links.append(link)
            if not target_file:
                issues.append({"kind": "cross_form_dependency_unresolved", **link})
    write_json(output / "form-workflow-mapping.json", {"schemaVersion": 1, "bindings": relations})
    write_json(output / "dependency-map.json", {
        "schemaVersion": 1, "formWorkflowBindings": relations,
        "formDataSources": {key: form.get("templateIds", []) for key, form in form_index.items() if form["detailFile"]},
        "crossFormLinks": cross_form_links,
        "workflowDependencies": workflow_deps["workflows"],
    })
    status = "partial" if issues else "complete"
    manifest = {
        "schemaVersion": 1, "capturedAt": capture["capturedAt"], "status": status,
        "scope": "current-form-direct-workflows-and-their-bound-forms",
        "applications": [{
            "applicationKey": root_key, "name": root["name"], "rootForm": root,
            "forms": [form_index[key] for key in sorted(form_index)],
            "workflows": workflows,
        }],
        "files": {"workflowList": "workflow-list.json", "apiCatalog": "api-catalog.json",
                  "bindings": "form-workflow-mapping.json", "dependencies": "dependency-map.json",
                  "report": "completeness-report.md", "issues": "completeness.json",
                  "rawWorkflows": "raw/workflows/"},
    }
    write_json(output / "applications.json", manifest)
    write_json(output / "completeness.json", {"status": status, "discovery": capture["discovery"], "issues": issues})
    captured_forms = sum(bool(form["detailFile"]) for form in form_index.values())
    captured_flows = sum(bool(workflow.get("detailFile")) for workflow in workflows)
    report = [
        "# 泛微应用配置导出完整性报告", "",
        f"- 当前表单 {root_key}",
        f"- 采集状态 {status}",
        f"- 流程绑定核查 {capture['discovery']['checked']}，目录发现 {capture['discovery']['listed']}",
        f"- 表单配置 {captured_forms}/{len(form_index)}",
        f"- 审批流程配置 {captured_flows}/{len(workflows)}",
        f"- 待核对项 {len(issues)}", "",
        "## 待核对项", "",
    ]
    report.extend("- " + json.dumps(issue, ensure_ascii=False).replace("<", "&lt;").replace(">", "&gt;") for issue in issues)
    if not issues:
        report.append("本次采集范围内没有报告缺项。")
    (output / "completeness-report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_cmd = commands.add_parser("prepare", help="生成一个浏览器采集脚本")
    prepare_cmd.add_argument("--out", type=Path, required=True)
    build_cmd = commands.add_parser("build", help="从采集 JSON 生成统一应用配置目录")
    build_cmd.add_argument("capture", type=Path)
    build_cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.out)
            print(f"已生成浏览器采集脚本 {args.out}")
            return 0
        output = args.out.absolute()
        if output.exists() or output.is_symlink():
            raise FileExistsError(f"输出目录已存在 {output}")
        capture = read_json(args.capture)
        with tempfile.TemporaryDirectory(prefix=".eteams-", dir=output.parent) as temp:
            staging = Path(temp)
            result = staging / "result"
            status = assemble(capture, result, staging)
            if output.exists() or output.is_symlink():
                raise FileExistsError(f"输出目录已存在 {output}")
            result.rename(output)
        print(f"已生成应用配置目录 {output} ({status})")
        return 0 if status == "complete" else 2
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        print(f"导出失败 {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

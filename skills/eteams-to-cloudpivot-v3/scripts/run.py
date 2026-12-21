"""Local-only v3 workspace. No platform credentials or repository state required."""
import argparse
import json
from pathlib import Path
import sys
from collections import Counter

from migrate import generate_plan, execute, VERSION, write_json
from pack_chain import read_wef
from bridge import evidence
from layouts import extract_source_layout
from application_inputs import read_application_input


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def bundle(folder):
    preview, fields = (read(folder / f"{n}.json") for n in ("preview", "fields"))
    layout = preview["formLayout"]
    if str(preview["formId"]) != str(fields["formId"]):
        raise ValueError("preview 和 fields 的 formId 不同")
    record = {"source": "eteams-old-form", "formId": preview["formId"],
              "layoutMultiId": layout["multipleLayoutId"], "preview": preview, "fields": fields}
    if (folder / "templates.json").is_file():
        record["templates"] = read(folder / "templates.json")
    return record


def source_inputs(inputs, out, application_exports):
    for i, path in enumerate(inputs, 1):
        manifest = path / "applications.json" if path.is_dir() else path
        if manifest.is_file():
            data = read(manifest)
            application = read_application_input(manifest, data)
            if application is None:
                if path.is_dir():
                    raise ValueError(f"目录中的 applications.json 不是已识别的泛微应用清单 {path}")
                yield path, data
                continue
            bundles, intake = application
            application_exports.append(intake)
            if not bundles:
                raise ValueError(f"统一导出没有可转换的表单 {manifest}")
            for j, data in enumerate(bundles.values(), 1):
                target = out / f"source-{i}-form-{j}.json"
                write_json(target, data)
                yield target, data
        elif path.is_dir():
            data = bundle(path)
            target = out / f"source-{i}.json"
            write_json(target, data)
            yield target, data
        else:
            yield path, read(path)


def prepare(inputs, out, decisions=None, application_exports=None):
    review = {}
    sources, inventory = [], []
    if application_exports is None:
        application_exports = []
    for i, (path, data) in enumerate(source_inputs(inputs, out, application_exports), 1):
        form, nodes = read_wef(path)
        item = {"id": str(form["formId"]), "name": form["name"],
                "controls": dict(Counter(n["type"] for n in nodes.values())),
                "references": sorted({str(n["sformId"]) for n in nodes.values() if n.get("sformId")}),
                "pending": form.get("_apiPending", [])}
        if data.get("source") == "eteams-old-form":
            ir = extract_source_layout(*evidence(data))
            write_json(out / f"layout-{i}.json", ir)
            item["layout"] = ir["validation"]
        questions = {}
        def collect(node):
            if node.get("type") == "Customer" and node.get("dataCount") != 1:
                questions[node["dataKey"]] = {"title": node.get("title"), "mode": None}
            for col in node.get("columns", []) if node.get("type") == "OldEditableDetail" else []:
                collect(col)
        for node in nodes.values():
            collect(node)
        if questions:
            review[item["id"]] = questions
        inventory.append(item)
        sources.append(path)
    ids = {item["id"] for item in inventory}
    for item in inventory:
        item["externalReferences"] = sorted(set(item["references"]) - ids)
    write_json(out / "inventory.json", inventory)
    plan = generate_plan(sources)
    if review:
        write_json(out / "selection-review.json", review)
    if decisions is not None:
        if not isinstance(decisions, dict) or set(decisions) != set(review):
            raise ValueError("选择模式确认文件与源表不一致")
        by_path = {str(path.resolve()): item["id"] for path, item in zip(sources, inventory)}
        for spec in plan["forms"]:
            fid = by_path[spec["path"]]
            if fid not in review:
                continue
            answers = decisions[fid]
            if not isinstance(answers, dict) or set(answers) != set(review[fid]):
                raise ValueError("确认文件字段不一致")
            modes = {}
            for key, answer in answers.items():
                if answer.get("title") != review[fid][key]["title"] or answer.get("mode") not in ("single", "multi"):
                    raise ValueError(f"{fid}/{key} 请核对标题和 single 或 multi")
                modes[key] = answer["mode"]
            spec["selectionModes"] = modes
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="统一采集 JSON、应用清单或目录、单表 API JSON、旧版目录或 WEF")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=["plan", "inspect", "strict", "draft"], default="inspect")
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--base", type=Path, default=Path(__file__).resolve().parents[1] /
                        "assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip")
    parser.add_argument("--native", type=Path, action="append", default=[])
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    status = {"version": VERSION, "mode": args.mode, "status": "blocked",
              "runtimeVerified": False, "platformImportVerified": False,
              "excluded": ["workflow", "permissions", "historical_data", "business_rules"],
              "applicationExports": []}
    try:
        plan = prepare(args.inputs, out, read(args.decisions) if args.decisions else None,
                       status["applicationExports"])
        write_json(out / "plan.json", plan)
        if args.mode == "plan":
            status["status"] = "planned"
            return 0
        if args.mode == "strict" and any(item["missingFormKeys"] for item in status["applicationExports"]):
            raise ValueError("统一导出中有缺失表单，请补齐后再正式出包")
        if (out / "selection-review.json").exists() and args.decisions is None:
            raise ValueError("需核对 selection-review.json 中客户字段的单多选模式")
        code = execute(plan, args.base, args.native, out / "result", args.mode)
        audit = out / "result/audit/migration-report.json"
        if audit.exists():
            forms = read(audit)["forms"]
            status["forms"] = [{"code": f["code"], "fields": f["fields"],
                                "layout": f["layoutAudit"]["engine"],
                                "pending": len(f["pending"])} for f in forms]
        if not code:
            status["status"] = "inspected" if args.mode == "inspect" else "candidate"
        else:
            status["reason"] = "检查 result 下的日志与 audit/migration-report.json"
        return code
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError) as exc:
        status["reason"] = str(exc)
        print(json.dumps(status, ensure_ascii=False), file=sys.stderr)
        return 2
    finally:
        write_json(out / "summary.json", status)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as exc:
        sys.exit(f"无法创建输出目录，请使用新路径。{exc}")

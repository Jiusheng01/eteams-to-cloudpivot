"""Cross-platform eteams-to-cloudpivot entry point. Offline conversion; never imports or publishes."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from pack_chain import CODE, read_wef
from route_inputs import classify

VERSION = "3.0.0-alpha.2"
SOURCE_KINDS = {"wef", "eteams_old_json", "eteams_new_json"}


def candidate_code(form_id: str) -> str:
    value = "wef_" + form_id
    if CODE.fullmatch(value):
        return value
    return "wef_" + hashlib.sha256(form_id.encode("utf-8")).hexdigest()[:24]


def generate_plan(sources: list[Path], code: str | None = None,
                  stage_subtables: bool = False, visibility: list[str] | None = None) -> dict:
    """Derive stable identities and dependency order without guessing external bindings."""
    records = {}
    if code and len(sources) != 1:
        raise ValueError("--code 仅用于单表；多表自定义编码请提供 --plan")
    for source in sources:
        if classify(source)["kind"] not in SOURCE_KINDS:
            raise ValueError(f"不是可打包的泛微源配置：{source}")
        form, nodes = read_wef(source)
        form_id = str(form.get("formId") or "")
        if not form_id or form_id in records:
            raise ValueError(f"源表 ID 缺失或重复：{source}")
        spec = {"path": str(source.resolve()), "code": code or candidate_code(form_id)}
        if not CODE.fullmatch(spec["code"]):
            raise ValueError(f"不合法的应用编码：{spec['code']}")
        if stage_subtables:
            spec["stageSubTables"] = True
        if visibility:
            spec["expectedVisibility"] = dict(zip(("visibleType", "mobileVisibleType"), visibility))
        refs = {str(n["sformId"]) for n in nodes.values()
                if n.get("type") == "FormData" and n.get("sformId")}
        records[form_id] = (spec, refs)
    if len({r[0]["code"] for r in records.values()}) != len(records):
        raise ValueError("候选应用编码冲突")
    done, order = set(), []
    while len(order) < len(records):
        ready = [fid for fid, (_, refs) in records.items()
                 if fid not in done and (refs & records.keys()) <= done]
        if not ready:
            raise ValueError("源表存在循环或自身关联；需人工确认分阶段绑定，不能自动打包")
        for fid in ready:
            order.append(records[fid][0])
            done.add(fid)
    return {"forms": order}


def load_plan(path: Path) -> dict:
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or not isinstance(plan.get("forms"), list) or not plan["forms"]:
        raise ValueError("计划必须包含非空 forms 数组")
    for spec in plan["forms"]:
        spec["path"] = str((path.parent / spec["path"]).resolve())
        if classify(Path(spec["path"]))["kind"] not in SOURCE_KINDS:
            raise ValueError(f"计划中含非泛微源配置：{spec['path']}")
    return plan


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def execute(plan: dict, base: Path, native: list[Path], out: Path, mode: str) -> int:
    # Each run owns a fresh output directory; never overwrite previous results.
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f"输出目录非空，请选择新目录：{out}")
    base_info = classify(base)
    if not base_info.get("baseCandidate"):
        raise ValueError("基包未通过检查：" + json.dumps(base_info, ensure_ascii=False))
    for sample in native:
        if classify(sample)["kind"] != "cloudpivot_native_zip":
            raise ValueError(f"原生样本格式或版本不符：{sample}")
    if base_info.get("code") in {s["code"] for s in plan["forms"]}:
        raise ValueError("候选编码与基包编码冲突")
    out.mkdir(parents=True, exist_ok=True)
    plan_path = out / "migration-plan.json"
    write_json(plan_path, plan)
    command = [sys.executable, "-X", "utf8", str(Path(__file__).with_name("pack_chain.py")),
               str(plan_path.resolve()), "--base", str(base.resolve())]
    for path in native:
        command.extend(["--native", str(path.resolve())])

    def run(phase: str, folder: str) -> tuple[int, Path]:
        directory = out / folder
        log = out / (folder + ".log")
        with log.open("wb") as stream:
            result = subprocess.run(command + ["--out", str(directory.resolve()), "--mode", phase],
                                    stdout=stream, stderr=subprocess.STDOUT, check=False)
        return result.returncode, directory / "migration-report.json"

    result, report = run("inspect", "audit")
    if result:
        print(json.dumps({"status": "blocked", "log": str(out / "audit.log"),
                          "plan": str(plan_path), "runtimeVerified": False}, ensure_ascii=False))
        return 2
    details = json.loads(report.read_text(encoding="utf-8"))
    pending = sum(len(form["pending"]) for form in details["forms"])
    summary = {"plan": str(plan_path), "audit": str(report), "pending": pending,
               "candidateCodes": [s["code"] for s in plan["forms"]],
               "codeAvailabilityVerified": False, "runtimeVerified": False}
    if mode == "inspect":
        print(json.dumps(dict(summary, status="inspected"), ensure_ascii=False))
        return 0
    if mode == "strict" and pending:
        print(json.dumps(dict(summary, status="blocked", reason="strict_pending_differences"), ensure_ascii=False))
        return 2
    result, report = run(mode, "packages")
    if result:
        print(json.dumps(dict(summary, status="blocked", log=str(out / "packages.log")), ensure_ascii=False))
        return 2
    generated = json.loads(report.read_text(encoding="utf-8"))
    print(json.dumps(dict(summary, status="candidate", report=str(report),
                          outputs=generated["outputs"]), ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="eteams-to-cloudpivot", description=__doc__)
    parser.add_argument("sources", type=Path, nargs="*", help="新版/老版 API JSON（优先）或历史 WEF")
    parser.add_argument("--plan", type=Path, help="可选：人工审定的计划，替代自动规划")
    parser.add_argument("--base", type=Path, required=False, help="覆盖内置 8.6.51 原生参考基包")
    parser.add_argument("--native", type=Path, action="append", default=[], help="补充原生控件 ZIP，可重复")
    parser.add_argument("--out", type=Path, help="新建或空输出目录")
    parser.add_argument("--mode", choices=("inspect", "strict", "draft", "convert"), default="convert",
                        help="默认 convert：直接出包并报告差异；strict 可选；draft 兼容旧命令")
    parser.add_argument("--code", help="单表指定候选应用编码")
    parser.add_argument("--stage-subtables", action="store_true", help="暂存外部子表列，不绑定数据源")
    parser.add_argument("--visibility", nargs=2, metavar=("WEB", "MOBILE"), help="已确认的原生 PC/移动可见范围")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args()
    if not args.out:
        parser.error("需要 --out")
    if args.base is None:
        args.base = Path(__file__).resolve().parents[1] / "assets" / "cloudpivot_8.6.51" / "native_base_all_controls_8.6.51.zip"
    if not args.base.is_file():
        parser.error(f"找不到原生基包: {args.base}")
    if bool(args.plan) == bool(args.sources):
        parser.error("请提供源文件或 --plan，二者选一")
    if args.plan and (args.code or args.stage_subtables or args.visibility):
        parser.error("使用 --plan 时在计划中设定覆盖参数")
    try:
        plan = load_plan(args.plan) if args.plan else generate_plan(
            args.sources, args.code, args.stage_subtables, args.visibility)
        return execute(plan, args.base, args.native, args.out, args.mode)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc), "runtimeVerified": False}, ensure_ascii=False),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

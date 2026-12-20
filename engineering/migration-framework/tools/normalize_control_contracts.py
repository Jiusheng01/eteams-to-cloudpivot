#!/usr/bin/env python3
"""Normalize the existing 8.6.51 control registry/defaults/schema evidence.

Reads prior read-only artifacts; writes only the framework's compact contract.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT.parent / "cloudpivot-export"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(DEFAULT_SOURCE))
    ap.add_argument("--out", default=str(ROOT / "config" / "control-contracts-8.6.51.json"))
    a = ap.parse_args()
    src = Path(a.source)
    agent = src / "lab-automation/agents/01-controls"
    inputs = src / "batch1-result/inputs"
    registry = json.loads((agent / "control-registry.json").read_text(encoding="utf-8"))
    defaults = json.loads((inputs / "control_defaults.json").read_text(encoding="utf-8"))
    schemas = json.loads((inputs / "control_schemas.json").read_text(encoding="utf-8"))
    schema_by_type = {
        int(x["info"]["formControllerType"]): x.get("schema", {}).get("properties", {})
        for x in schemas if x.get("info", {}).get("formControllerType") is not None
    }
    controls = []
    for item in registry["items"]:
        t = int(item["controlType"])
        d = defaults.get(str(t)) or {}
        controls.append({
            "controlType": t,
            "controlKey": item["controlKey"],
            "controlName": item["controlName"],
            "group": item.get("group"),
            "propertyType": item.get("propertyType"),
            "mappedDataItemTypeName": item.get("mappedDataItemTypeName"),
            "requiresBizProperty": bool(item.get("requiresBizProperty")),
            "controlCategory": item.get("controlCategory"),
            "isPlugin": bool(item.get("isPlugin")),
            "defaults": d,
            "schemaProperties": schema_by_type.get(t, {}),
            "sourceRegistryStatus": item.get("validationStatus"),
        })
    out = {
        "schemaVersion": "1.0.0",
        "platformVersion": "8.6.51",
        "generatedFrom": [
            "cloudpivot-export/lab-automation/agents/01-controls/control-registry.json",
            "cloudpivot-export/batch1-result/inputs/control_defaults.json",
            "cloudpivot-export/batch1-result/inputs/control_schemas.json",
        ],
        "scope": "Static versioned contract; registration/live behavior must be independently verified.",
        "controlCount": len(controls),
        "controls": sorted(controls, key=lambda x: x["controlType"]),
    }
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"controls": len(controls), "out": str(dest)}))


if __name__ == "__main__":
    main()

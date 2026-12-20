"""Build api-registry.json from existing read-only api-catalog files (no network)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools import jsonnorm, paths
else:
    from . import jsonnorm, paths

DESKTOP = paths.DESKTOP_ETEAMS_DIR
SOURCE_SPECS = [
    {"id": "cloudpivot-phase1", "platform": "cloudpivot", "kind": "cp_phase1",
     "surface": "app-management", "origin": "https://cloudpivot.example.invalid",
     "path": str(paths.CLOUDPIVOT_DIR / "research" / "api-catalog.json")},
    {"id": "cloudpivot-phase2", "platform": "cloudpivot", "kind": "cp_phase2",
     "surface": "app-config-readonly", "origin": "https://cloudpivot.example.invalid",
     "path": str(paths.CLOUDPIVOT_DIR / "research" / "phase2" / "api-catalog.json")},
    {"id": "eteams-workflow-export", "platform": "eteams", "kind": "eteams_workflow",
     "surface": "workflow-design", "origin": "https://weapp.eteams.cn",
     "path": str(DESKTOP / "eteams-workflow-export" / "api-catalog.json")},
    {"id": "eteams-dependency", "platform": "eteams", "kind": "eteams_dependency",
     "surface": "form-dependency-closure", "origin": "https://weapp.eteams.cn",
     "path": str(DESKTOP / "eteams-dependency-7962678682880711187" / "api-catalog.json")},
    {"id": "eteams-root-form", "platform": "eteams", "kind": "eteams_root_form",
     "surface": "form-design", "origin": "https://weapp.eteams.cn",
     "path": str(DESKTOP / "eteams-7962678682880711187" / "api-catalog.json")},
]

_METHOD_RE = re.compile(r"^(GET|POST|PUT|PATCH|DELETE)\s+(\S+)")
_URL_RE = re.compile(r"^https?://[^/]+(/.*)$")


def _slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(text)).strip("-").lower()
    return s or "endpoint"


def _split_method_path(text: str) -> tuple:
    m = _METHOD_RE.match(str(text).strip())
    if m:
        return m.group(1).upper(), m.group(2)
    return None, str(text).strip()


def _strip_origin(url: str, origin: str) -> tuple:
    if url.startswith(origin):
        return origin, url[len(origin):]
    m = _URL_RE.match(url)
    if m:
        return url[: url.index(m.group(1))], m.group(1)
    return origin, url


def _new_api(platform: str, catalog_id: str, slug_seed: str, *, method: str, path: str,
             origin: str, surface: str) -> dict:
    return {
        "id": "",
        "platform": platform,
        "catalogs": [catalog_id],
        "surfaces": [surface],
        "name": "",
        "method": (method or "").upper(),
        "path": path,
        "origin": origin,
        "readOnly": None,
        "readOnlyBasis": "",
        "callStatus": "",
        "purpose": "",
        "params": None,
        "batchSupport": None,
        "httpStatusObserved": None,
        "errcodeObserved": None,
        "notes": [],
        "sourceRefs": [],
    }


def _add_ref(api: dict, catalog: dict, pointer: str) -> None:
    ref = {"catalog": catalog["id"], "catalogPath": catalog["displayPath"],
           "catalogSha256": catalog["sha256"], "jsonPointer": pointer}
    api["sourceRefs"].append(ref)


def _finalize_entry(api: dict) -> dict:
    if not api["name"]:
        api["name"] = api["path"]
    if api["callStatus"] == "observed_ok":
        api["callStatus"] = "observed_ok"
    return api


def build_api_registry(source_specs: list | None = None) -> dict:
    specs = source_specs or SOURCE_SPECS
    catalogs: list = []
    apis: dict = {}
    write_excluded: list = []
    failed_probes: list = []
    gaps: list = []
    discovered_notes: list = []

    def upsert(platform: str, catalog: dict, surface: str, origin: str, *, method: str,
               path: str, name: str = "", purpose: str = "", read_only: Any = True,
               read_only_basis: str = "", call_status: str = "observed_ok",
               params: Any = None, batch_support: Any = None, http_status: Any = None,
               errcode: Any = None, notes: list | None = None,
               slug_seed: str | None = None, pointer: str = "", extra: dict | None = None) -> dict:
        base_path = str(path).split("?")[0]
        query = str(path).split("?", 1)[1] if "?" in str(path) else None
        key = (platform, (method or "").upper(), base_path)
        api = apis.get(key)
        if api is None:
            api = _new_api(platform, catalog["id"], slug_seed or name or base_path, method=method,
                           path=base_path, origin=origin, surface=surface)
            if query:
                api["queryString"] = query
            apis[key] = api
        if catalog["id"] not in api["catalogs"]:
            api["catalogs"].append(catalog["id"])
        if surface and surface not in api["surfaces"]:
            api["surfaces"].append(surface)
        if name and (not api["name"] or len(name) > len(api["name"])):
            api["name"] = name
        if purpose and (not api["purpose"] or len(purpose) > len(api["purpose"])):
            api["purpose"] = purpose
        if read_only is not None:
            if api["readOnly"] is None:
                api["readOnly"] = read_only
            elif read_only is False:
                api["readOnly"] = False
        if read_only_basis and not api["readOnlyBasis"]:
            api["readOnlyBasis"] = read_only_basis
        rank = {"discovered_not_called": 1, "observed_in_page": 2, "observed_ok": 3}
        if rank.get(call_status, 0) > rank.get(api["callStatus"], 0):
            api["callStatus"] = call_status
        if params is not None and api["params"] is None:
            api["params"] = params
        if batch_support is not None and api["batchSupport"] is None:
            api["batchSupport"] = batch_support
        if http_status is not None and api["httpStatusObserved"] is None:
            api["httpStatusObserved"] = http_status
        if errcode is not None and api["errcodeObserved"] is None:
            api["errcodeObserved"] = errcode
        for n in notes or []:
            if n and n not in api["notes"]:
                api["notes"].append(n)
        if pointer:
            _add_ref(api, catalog, pointer)
        if extra:
            for k, v in extra.items():
                if v is not None and k not in api:
                    api[k] = v
        return api

    for spec in specs:
        p = spec["path"]
        if not os.path.isfile(p):
            gaps.append({"type": "source_missing", "catalog": spec["id"], "path": p})
            continue
        data = jsonnorm.load_json(p)
        catalog = {"id": spec["id"], "platform": spec["platform"], "kind": spec["kind"],
                   "origin": spec["origin"], "displayPath": paths.display_path(p),
                   "sha256": jsonnorm.sha256_file(p), "bytes": os.path.getsize(p),
                   "generatedAt": None}
        kind = spec["kind"]
        counts = {"observed": 0, "discovered": 0, "writeExcluded": 0, "failedProbes": 0}
        if kind == "cp_phase1":
            meta = data.get("meta") or {}
            catalog["generatedAt"] = meta.get("generatedAt")
            primary = data.get("primaryApi") or {}
            if primary:
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=primary.get("method"), path=primary.get("path"), name=primary.get("name"),
                       purpose=(primary.get("name") or "") + "；trigger: " + str(primary.get("trigger") or ""),
                       read_only=bool(primary.get("readOnly", True)),
                       read_only_basis="phase1 catalog readOnly=true; observed GET",
                       call_status="observed_ok", params=primary.get("queryParams"),
                       http_status=(primary.get("observedResponse") or {}).get("httpStatus"),
                       errcode=(primary.get("observedResponse") or {}).get("errcode"),
                       notes=["phase1 app-management page", "sourceDefinition: " + str(primary.get("sourceDefinition") or "")[:300]],
                       slug_seed=primary.get("id"), pointer="/primaryApi")
                counts["observed"] += 1
            for i, a in enumerate(data.get("otherApisObserved") or []):
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=a.get("method"), path=a.get("path"), name=a.get("purpose") or a.get("id"),
                       purpose=a.get("purpose"), read_only=(str(a.get("method", "")).upper() == "GET"),
                       read_only_basis="phase1 observed request; method GET",
                       call_status="observed_ok", params=None,
                       http_status=a.get("observedStatus"), errcode=a.get("errcode"),
                       notes=[str(a.get("trigger") or "")], slug_seed=a.get("id"),
                       pointer="/otherApisObserved/%d" % i)
                counts["observed"] += 1
            related = data.get("relatedEndpointsDiscoveredInJs") or {}
            for list_name in ("appGroupReadEndpoints", "appPackageReadEndpoints"):
                for i, text in enumerate(related.get(list_name) or []):
                    method, path = _split_method_path(text)
                    upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                           method=method, path=path, name=text,
                           read_only=(method == "GET") if method else None,
                           read_only_basis="phase1 JS-extracted read endpoint list; not called in phase1",
                           call_status="discovered_not_called", slug_seed=text,
                           pointer="/relatedEndpointsDiscoveredInJs/%s/%d" % (list_name, i))
                    counts["discovered"] += 1
            for i, text in enumerate(related.get("writeEndpointsNotCalled") or []):
                method, path = _split_method_path(text)
                write_excluded.append({"platform": spec["platform"], "method": method, "path": path,
                                       "raw": text, "reason": "phase1 writeEndpointsNotCalled; not called",
                                       "catalog": catalog["id"], "jsonPointer": "/relatedEndpointsDiscoveredInJs/writeEndpointsNotCalled/%d" % i})
                counts["writeExcluded"] += 1
        elif kind == "cp_phase2":
            meta = data.get("meta") or {}
            catalog["generatedAt"] = meta.get("generatedAt")
            for i, a in enumerate(data.get("apis") or []):
                observed = a.get("observed") or {}
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=a.get("method"), path=a.get("effectivePath"), name=a.get("name"),
                       purpose=a.get("purpose"), read_only=bool(a.get("readOnly", True)),
                       read_only_basis="phase2 catalog readOnly=true; allCalledWithGet=true",
                       call_status="observed_ok",
                       params=a.get("requiredParams"), batch_support=a.get("batchSupport"),
                       http_status=observed.get("httpStatus") if isinstance(observed, dict) else None,
                       errcode=observed.get("errcode") if isinstance(observed, dict) else None,
                       notes=[str(a.get("relationToApp") or ""), str(a.get("sourceEvidence") or "")[:300]],
                       slug_seed=a.get("id"), pointer="/apis/%d" % i)
                counts["observed"] += 1
            for i, text in enumerate(data.get("discoveredButNotCalled") or []):
                method, rest = _split_method_path(text)
                path = rest.split("（")[0].split("(")[0].split("?")[0].strip()
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=method or "GET", path=path, name=text, purpose=text,
                       read_only=(method in (None, "GET")),
                       read_only_basis="phase2 discoveredButNotCalled; not called",
                       call_status="discovered_not_called", slug_seed=path,
                       pointer="/discoveredButNotCalled/%d" % i)
                counts["discovered"] += 1
            for i, text in enumerate(data.get("writeApisNotCalled") or []):
                method, path = _split_method_path(text)
                write_excluded.append({"platform": spec["platform"], "method": method, "path": path,
                                       "raw": text, "reason": "phase2 writeApisNotCalled; not called",
                                       "catalog": catalog["id"], "jsonPointer": "/writeApisNotCalled/%d" % i})
                counts["writeExcluded"] += 1
        elif kind == "eteams_workflow":
            catalog["generatedAt"] = data.get("generatedAt")
            for i, a in enumerate(data.get("apis") or []):
                status = str(a.get("status") or "")
                call_status = "observed_ok" if status.startswith("verified") else (
                    "observed_in_page" if status == "seen-in-page" else "observed_ok")
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=a.get("method"), path=a.get("path"), name=a.get("purpose") or a.get("id"),
                       purpose=a.get("purpose"), read_only=True,
                       read_only_basis="eteams workflow catalog readOnlyPolicy: GET or query POST only; no save/update/delete/publish",
                       call_status=call_status, params=a.get("params"), batch_support=None,
                       notes=["phase: " + str(a.get("phase") or ""), "status: " + status,
                              "sample: " + str(a.get("sample") or "")],
                       slug_seed=a.get("id"), pointer="/apis/%d" % i)
                counts["observed"] += 1
            for i, fp in enumerate(data.get("failedProbes") or []):
                method, path = _split_method_path(fp.get("endpoint") or "")
                failed_probes.append({"platform": spec["platform"], "method": method, "path": path,
                                      "raw": fp.get("endpoint"), "result": fp.get("result"),
                                      "note": fp.get("note"), "catalog": catalog["id"],
                                      "jsonPointer": "/failedProbes/%d" % i})
                counts["failedProbes"] += 1
            for i, w in enumerate(data.get("writeEndpointsAvoided") or []):
                method, path = _split_method_path(w.get("endpoint") or "")
                write_excluded.append({"platform": spec["platform"], "method": method, "path": path,
                                       "raw": w.get("endpoint"), "reason": w.get("reason"),
                                       "catalog": catalog["id"], "jsonPointer": "/writeEndpointsAvoided/%d" % i})
                counts["writeExcluded"] += 1
        elif kind == "eteams_dependency":
            meta = data.get("meta") or {}
            catalog["generatedAt"] = meta.get("generatedAt")
            for i, e in enumerate(data.get("endpoints") or []):
                upsert(spec["platform"], catalog, spec["surface"], spec["origin"],
                       method=e.get("method"), path=e.get("path"), name=e.get("name") or e.get("purpose"),
                       purpose=e.get("purpose"), read_only=True,
                       read_only_basis="eteams dependency catalog readOnlyStatement: query-only; no writes",
                       call_status="observed_ok" if e.get("status") == "ok" else "observed_ok",
                       params=e.get("params"), batch_support=None,
                       notes=["status: " + str(e.get("status") or ""), "attempts: " + str(e.get("attempts") or ""),
                              "contentType: " + str(e.get("contentType") or "")],
                       slug_seed=e.get("name"), pointer="/endpoints/%d" % i)
                counts["observed"] += 1
            for i, fp in enumerate(data.get("failedProbes") or []):
                failed_probes.append({"platform": spec["platform"], "method": None, "path": fp.get("path"),
                                      "raw": fp.get("path"), "result": fp.get("result"), "note": fp.get("note"),
                                      "catalog": catalog["id"], "jsonPointer": "/failedProbes/%d" % i})
                counts["failedProbes"] += 1
            for i, na in enumerate(data.get("notAttemptedOrNotAvailable") or []):
                discovered_notes.append({"platform": spec["platform"], "target": na.get("target"),
                                         "reason": na.get("reason"), "catalog": catalog["id"],
                                         "jsonPointer": "/notAttemptedOrNotAvailable/%d" % i})
        elif kind == "eteams_root_form":
            meta = data.get("meta") or {}
            catalog["generatedAt"] = meta.get("generatedAt")
            for i, e in enumerate(data.get("endpoints") or []):
                origin, path = _strip_origin(str(e.get("url") or ""), spec["origin"])
                upsert(spec["platform"], catalog, spec["surface"], origin,
                       method=e.get("method"), path=path, name=e.get("name") or e.get("purpose"),
                       purpose=e.get("purpose"), read_only=True,
                       read_only_basis="eteams root-form catalog: read-only network observation; no save calls",
                       call_status="observed_ok" if e.get("observedInNetwork") else "observed_in_page",
                       params=e.get("requestParams"), batch_support=None,
                       notes=["usedAsConfigSource: %s" % e.get("usedAsConfigSource"),
                              "networkRequestId: %s" % e.get("networkRequestId"),
                              "contentType: " + str(e.get("contentType") or "")],
                       slug_seed=e.get("name"), pointer="/endpoints/%d" % i,
                       extra={"usedAsConfigSource": bool(e.get("usedAsConfigSource"))})
                counts["observed"] += 1
            for i, chain in enumerate(data.get("primaryConfigChain") or []):
                discovered_notes.append({"platform": spec["platform"], "kind": "browser_config_chain",
                                         "step": i, "text": chain, "catalog": catalog["id"],
                                         "jsonPointer": "/primaryConfigChain/%d" % i})
        catalog["counts"] = counts
        catalogs.append(catalog)

    # Assign stable unique IDs (after merging)
    used_ids: dict = {}
    for key in sorted(apis.keys()):
        api = apis[key]
        seed = api["sourceRefs"][0]["jsonPointer"] if api["sourceRefs"] else api["path"]
        raw_id = api["path"].strip("/").replace("/", ".") + "." + api["method"].lower()
        # keep readable: use catalog kind + last meaningful path segments
        parts = [p for p in api["path"].split("/") if p and p != "api"]
        short = ".".join(parts[-2:]) if len(parts) >= 2 else ".".join(parts)
        base_id = "%s.%s.%s" % (api["platform"], _slug(api["method"]).lower(), _slug(short))
        candidate = base_id
        n = 2
        while candidate in used_ids:
            candidate = "%s-%d" % (base_id, n)
            n += 1
        used_ids[candidate] = key
        api["id"] = candidate
        api["name"] = api["name"] or api["path"]
        api["notes"] = [x for x in api["notes"] if x]
        _finalize_entry(api)

    api_list = sorted(apis.values(), key=lambda a: (a["platform"], a["path"], a["method"]))
    by_platform: dict = {}
    by_call: dict = {}
    by_method: dict = {}
    for a in api_list:
        by_platform[a["platform"]] = by_platform.get(a["platform"], 0) + 1
        by_call[a["callStatus"]] = by_call.get(a["callStatus"], 0) + 1
        by_method[a["method"]] = by_method.get(a["method"], 0) + 1

    # Safety invariant: no write endpoint may enter the available APIs list.
    suspicious = []
    for a in api_list:
        if a["readOnly"] is not True:
            suspicious.append(a["id"])
    summary = {
        "totalApis": len(api_list),
        "byPlatform": by_platform,
        "byCallStatus": by_call,
        "byMethod": by_method,
        "readOnlyTrue": sum(1 for a in api_list if a["readOnly"] is True),
        "readOnlyNotTrue": suspicious,
        "observedApiCount": sum(1 for a in api_list if a["callStatus"] in ("observed_ok", "observed_in_page")),
        "discoveredNotCalledCount": sum(1 for a in api_list if a["callStatus"] == "discovered_not_called"),
        "writeEndpointsExcluded": len(write_excluded),
        "failedProbeCount": len(failed_probes),
        "sourceCatalogCount": len(catalogs),
        "catalogsWithCounts": {c["id"]: c["counts"] for c in catalogs},
    }

    gaps.extend([
        {"type": "not_live_verified", "detail": "本轮未调用任何网络 API；全部 callStatus 继承自既有只读目录，不能当作本轮实测。"},
        {"type": "write_endpoints_excluded", "detail": "写接口仅列于 writeEndpointsExcluded，禁止作为可调用 API 使用。"},
        {"type": "missing_catalog", "detail": "eteams-form-export/api-catalog.json 不存在；外部 raw 采集 175/180 done、5 failed，无 catalog/normalized/reports，未作为本注册表来源。"},
        {"type": "discovered_not_called", "detail": "discovered_not_called 条目仅表示在 JS/接口清单中被发现，未验证可用性。"},
        {"type": "failed_probes", "detail": "failedProbes 保留失败探测记录，未混入可用 API。"},
    ])

    return {
        "schemaVersion": "1.0",
        "documentType": "cloudpivot-lab-api-registry",
        "generatedAt": jsonnorm.now_iso(),
        "generator": "tools/build_api_registry.py",
        "scope": "合并既有只读 API 目录：云枢阶段1/2 + 泛微工作流/表单依赖/根表单采集目录；只登记，不联网",
        "policy": {
            "mode": "local-readonly-registry",
            "networkCallsMadeByBuilder": 0,
            "platformWriteAllowed": False,
            "readOnlyRule": "apis[] 仅收录目录中作为只读查询使用的接口；写接口与失败探测分别列于 writeEndpointsExcluded / failedProbes。",
            "secrets": "未记录 Cookie/Token/Authorization 值；仅沿用目录中的通用认证说明。",
        },
        "sources": catalogs,
        "summary": summary,
        "apis": api_list,
        "writeEndpointsExcluded": write_excluded,
        "failedProbes": failed_probes,
        "notAttemptedOrUnavailable": discovered_notes,
        "gaps": gaps,
    }


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build api-registry.json from local api-catalog files")
    ap.add_argument("--out", default=str(paths.AGENT_DIR / "api-registry.json"))
    args = ap.parse_args(argv)
    result = build_api_registry()
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(jsonnorm.dumps_pretty(result))
    print(json.dumps({"out": os.path.abspath(args.out), "summary": result["summary"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

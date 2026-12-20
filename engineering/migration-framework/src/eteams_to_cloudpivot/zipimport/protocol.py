"""Machine-readable import protocol reconstructed from static JS evidence.

Every value carries a confidence label.  See
``artifacts/zip-import-research/PROTOCOL_REPORT.json`` for the full evidence
chain and the observed/inferred/unverified rationale.  Nothing here has been
exercised against the platform: no checkApp/importApp call was sent.

Rules from the js-reverse skill:
  * O5 - every claim carries a label (observed / inferred / unverified).
  * Missing live network capture is ``unknown``/``unverified``, NOT absence.
  * The preflight endpoint string in IMPORT_GUARD_PREFLIGHT.json contains a
    double ``api/api``; the JS source string is authoritative here and both
    variants are recorded in the report.
"""

from __future__ import annotations

from typing import Any, Dict

TARGET_APP_CODE = "cplab_exp_01"
TARGET_NAMESPACE = "lab0"

# ---------------------------------------------------------------------------
# Upload / import endpoints (inferred from static JS, never called here)
# ---------------------------------------------------------------------------

UPLOAD_ENDPOINTS: Dict[str, Dict[str, Any]] = {
    "fileUploadUrl": {
        "method": "POST",
        "path": "/api/runtime/query/upload_file",
        "full": "{apiHost}/api/runtime/query/upload_file",
        "multipart_field": "file",
        "confidence": "inferred",
        "evidence": [
            "artifacts/zip-import-research/_upload_main.txt",
            "artifacts/zip-import-research/_34812_uploadfile_ctx.txt",
        ],
    },
    "fileUploadUrl2": {
        "method": "POST",
        "path": "/api/runtime/query/upload_file2",
        "full": "{apiHost}/api/runtime/query/upload_file2",
        "multipart_field": "file",
        "response_ref": "data.refId",
        "confidence": "inferred",
        "evidence": [
            "artifacts/zip-import-research/_upload_45613.txt",
            "artifacts/zip-import-research/_34812_uploadfile_ctx.txt",
        ],
        "note": "upload-file component uses fileUploadUrl2 with accept='.zip'; response data.refId feeds fileName",
    },
}

IMPORT_ENDPOINTS: Dict[str, Dict[str, Any]] = {
    "checkApp": {
        "method": "POST",
        "path": "/api/app/apppackage/check",
        "js_caller": "g.Z.checkApp / v.Z.checkApp / n.Z.checkApp",
        "confidence": "inferred",
        "evidence": [
            "artifacts/zip-import-research/_main_checkapp.txt",
            "artifacts/zip-import-research/_api45270.txt",
        ],
        "note": "step 2 file-check; returns data.repeatSource/codeMap/dependenciesWarningMessageMap",
    },
    "importApp": {
        "method": "POST",
        "path": "/api/app/apppackage/import",
        "js_caller": "vue app import dialog doImport(e,t) -> importApp(n)",
        "confidence": "inferred",
        "evidence": [
            "artifacts/zip-import-research/_main_checkapp.txt",
            "artifacts/zip-import-research/_api45270.txt",
            "reports/IMPORT_GUARD_PREFLIGHT.json:importApiSurface",
        ],
        "note": "preflight report records '/api/api/app/apppackage/import'; JS source is '/api/app/apppackage/import'",
    },
    "exportApp": {
        "method": "POST",
        "path": "/api/app/apppackage/export",
        "response_type": "arraybuffer",
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_main_checkapp.txt"],
    },
    "check_package": {
        "method": "POST",
        "path": "/api/workflow/package/check_package",
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_34812_uploadfile_ctx.txt"],
    },
    "check_package_new": {
        "method": "POST",
        "path": "/api/workflow/package/validate_package",
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_34812_uploadfile_ctx.txt"],
    },
    "import_package": {
        "method": "POST",
        "path": "/api/workflow/package/import_package",
        "confidence": "inferred",
        "evidence": [
            "artifacts/zip-import-research/_34812_uploadfile_ctx.txt",
            "artifacts/zip-import-research/_api45270.txt",
        ],
        "note": "used by model/report/page import dialogs with schemaType discriminator",
    },
    "publishPackage": {
        "method": "POST",
        "path": "/api/workflow/package/publish",
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_34812_uploadfile_ctx.txt"],
    },
    "fastPublishApp": {
        "method": "POST",
        "path": "/api/app/apppackage/publish",
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_apppackage_ctx.txt"],
    },
    "queryAppDependencies": {
        "method": "GET",
        "path": "/api/app/apppackage/dependencies",
        "confidence": "observed_from_readonly_get",
        "evidence": [
            "artifacts/zip-import-research/raw_get/dependencies_cplab_exp_01.json",
            "artifacts/zip-import-research/_apppackage_ctx.txt",
        ],
    },
}

# ---------------------------------------------------------------------------
# Payload fields (inferred from static JS object literals)
# ---------------------------------------------------------------------------

PAYLOAD_FIELDS: Dict[str, Dict[str, Any]] = {
    "fileName": {
        "type": "string",
        "source": "metaData.fileName, set from upload response data.refId",
        "required": True,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json",
                     "artifacts/zip-import-research/_upload_45613.txt"],
    },
    "groupId": {
        "type": "string",
        "source": "folder tree selection; mounted default = tree[0].id via updateImportMeta('groupId')",
        "required": True,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:216",
                     "artifacts/zip-import-research/_live_apps_import_modal.json"],
    },
    "codeMap": {
        "type": "object",
        "source": "checkApp/check_package_new response; user may edit newCode for duplicates",
        "required": True,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:648",
                     "artifacts/zip-import-research/_api45270.txt"],
    },
    "dependencies": {
        "type": "array",
        "source": "check response i.dependencies + dependenciesWarningMessageMap",
        "required": False,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_api45270.txt:434479"],
    },
    "override": {
        "type": "boolean",
        "source": "chooseMethod 'cover' -> true; 'update-code' -> false",
        "required": True,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:121858"],
    },
    "permissionOverride": {
        "type": "object",
        "source": "default {appPermissionGroup:'ignore', workflow:'ignore'} (app import) or {permissionGroup:false, workflow:false}",
        "required": False,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:462630",
                     "artifacts/zip-import-research/js_keyword_hits.json:484194"],
    },
    "referenceList": {
        "type": "array",
        "source": "check response i.referenceList; drives refs-import-confirm tab UI",
        "required": False,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_api45270.txt:434696"],
    },
    "schemaType": {
        "type": "string",
        "source": "model import only: 'Report'/'CustomPage'/'BizModel' discriminator for import_package",
        "required": False,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/_api45270.txt:491376"],
    },
    "fromAppMarket": {
        "type": "boolean",
        "source": "market install variant only; NOT used for laboratory round-trip",
        "required": False,
        "confidence": "inferred",
        "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:1000"],
    },
}

CODEMAP_SHAPES: Dict[str, Any] = {
    "appCodeList": [{"code": "cplab_exp_01", "newCode": "cplab_exp_01"}],
    "modelCodeList": [{"code": "lab_rel_pay", "newCode": None}],
    "formCodeList": [],
    "workflowCodeList": [],
    "_consume": "fast-publish uses codeMap.appCodeList[0].newCode || .code and modelCodeList[0].newCode || .code",
    "confidence": "inferred",
    "evidence": ["artifacts/zip-import-research/js_keyword_hits.json:728",
                 "artifacts/zip-import-research/js_keyword_hits.json:824"],
}

IMPORT_STATUS_STATES = [
    "before-check", "file-checking", "checked-ok", "checked-can-cover",
    "checked-code-no-repeat", "checked-code-repeat", "checked-app-code-repeat",
    "checked-app-code-repeat-not-app", "checked-dependencies-not-exist",
    "checked-ref-not-exist", "checked-error", "operate-update-code",
    "operate-update-object", "file-importing", "imported-ok", "imported-error",
]

ERROR_TYPE_MAP = {
    1: "文件格式错误",
    2: "版本错误",
    3: "数据项类型错误",
    4: "系统错误",
    5: "模型编码重复",
    6: "存在关联模型没有导入或存在子流程未导入",
    7: "有存在的数据规则，是否继续添加",
    8: "业务规则异常",
    9: "流程编码重复",
}

CONFLICT_POLICIES = ("fail_on_conflict", "skip_existing", "overwrite_lab_only")

ISOLATION_PROOF_CONDITIONS = [
    "target_app_code == cplab_exp_01 and target_namespace == lab0 (fixed实验室目标)",
    "manifest.code == cplab_exp_01 and manifest.appNameSpace == lab0",
    "ownership ledger supplied AND ledger_complete=True (or snapshot isComplete/complete)",
    "no formal collision with resources outside laboratory (five-field ownership match)",
    "all package/cross-app references resolve inside laboratory or package itself",
    "no notification / approval / external callback / automatic trigger in payload",
    "conflict_policy explicitly one of fail_on_conflict|skip_existing|overwrite_lab_only",
    "overwrite_policy deny or lab_only; formal collision never overwritten",
    "skip_existing alone is NOT proof of重建 (must read back actually created resources)",
]

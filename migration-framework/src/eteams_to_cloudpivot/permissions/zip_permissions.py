"""ZIP permission configuration handling.

Observed native app export (8.6.51, cplab_exp_01, after-app-publish.zip):
manifest.permissions is null and no ACL/permission group file is present in
the archive.  Permission groups therefore travel out-of-band (exported here
as a PermissionIR sidecar); importing must be performed through the
permission APIs, NOT by fabricating a native permission ZIP entry.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

SIDECAR_PATH = "permission-ir/permission-ir.json"
SIDECAR_META = "permission-ir/README.txt"


def analyze_zip_permissions(zip_path: str) -> dict:
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        mnames = [n for n in names if n == "manifest.json" or n.endswith("/manifest.json")]
        manifest = json.loads(z.read(mnames[0]).decode("utf-8")) if mnames else None
        perms = manifest.get("permissions") if manifest else None
        hits = []
        for n in names:
            if n.lower().endswith((".json", ".xml", ".txt")):
                b = z.read(n)
                if b"permissionGroup" in b or b"permission_group" in b or b'"permissions"' in b:
                    hits.append(n)
        return {
            "zipPath": zip_path,
            "entries": len(names),
            "manifest": mnames[0] if mnames else None,
            "hasManifest": manifest is not None,
            "manifestPermissions": perms,
            "nativePermissionSectionPresent": perms is not None,
            "permissionLikeFiles": hits,
            "hasSidecar": SIDECAR_PATH in names,
            "status": "not_exposed_in_native_export" if perms is None and SIDECAR_PATH not in names else
                      ("sidecar_present" if SIDECAR_PATH in names else "native_section_present"),
            "note": "ZIP structure evidence is not import/runtime verification.",
        }


def build_sidecar(ir: dict, group_code: str | None = None) -> dict:
    """Serialise PermissionIR as a standalone, hash-bound sidecar document."""
    import hashlib as _h
    body = json.dumps(ir, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "schemaVersion": "1.0.0",
        "kind": "cloudpivot-permission-ir-sidecar",
        "appCode": ir.get("appCode"),
        "groupCode": group_code or ir.get("groupCode"),
        "permissionIR": ir,
        "sha256": _h.sha256(body.encode("utf-8")).hexdigest(),
        "nativeImportSupport": False,
        "application": "apply via /api/api/system/permission/update_function after readback + diff",
    }


def write_sidecar_zip(src_zip: str, sidecar: dict, out_zip: str) -> dict:
    """Copy a native export and add the permission sidecar at a new path.

    The source archive is never modified.  The sidecar is not claimed to be
    understood by native import; this only packages permission config with a
    migration bundle.
    """
    payload = json.dumps(sidecar, ensure_ascii=False, indent=2).encode("utf-8")
    readme = (
        "PermissionIR sidecar. Native CloudPivot 8.6.51 app export has manifest.permissions=null\n"
        "and contains no permission group ACL. This sidecar is a migration-framework artifact;\n"
        "re-apply through permission APIs after target readback, and verify by readback/runtime.\n"
    ).encode("utf-8")
    with zipfile.ZipFile(src_zip) as zin, zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            if info.filename == SIDECAR_PATH:
                continue
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            zout.writestr(zi, zin.read(info.filename))
        zout.writestr(SIDECAR_PATH, payload)
        zout.writestr(SIDECAR_META, readme)
    with zipfile.ZipFile(out_zip) as z:
        bad = z.testzip()
        names = z.namelist()
    return {"outZip": out_zip, "entries": len(names), "crcOk": bad is None,
            "sidecarPath": SIDECAR_PATH, "sidecarSha256": hashlib.sha256(payload).hexdigest(),
            "bytes": __import__("os").path.getsize(out_zip)}


def read_sidecar(zip_path: str) -> dict | None:
    with zipfile.ZipFile(zip_path) as z:
        if SIDECAR_PATH not in z.namelist():
            return None
        return json.loads(z.read(SIDECAR_PATH).decode("utf-8"))

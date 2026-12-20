"""Permission API executor with fail-closed scope guards (no secrets stored)."""
from __future__ import annotations

from typing import Any, Callable


class PermissionScopeError(Exception):
    pass


class PermissionAPIError(Exception):
    pass


Transport = Callable[[str, str, Any], dict]


class PermissionAPIExecutor:
    """Executes the reverse-engineered CloudPivot permission APIs.

    The caller supplies a transport ``call(method, api, body) -> {status, body}``
    (in live runs this is the browser CDP same-origin fetch bridge).  This
    class never sees or persists a token/cookie.
    """

    def __init__(self, transport: Transport, app_code: str = "cplab_exp_01",
                 allowed_schema_codes: list[str] | None = None,
                 allowed_group_ids: list[str] | None = None,
                 allow_destructive: bool = False):
        self.transport = transport
        self.app_code = app_code
        self.allowed_schema_codes = set(allowed_schema_codes or [])
        self.allowed_group_ids = set(allowed_group_ids or [])
        self.allow_destructive = allow_destructive

    # ---------- low level ----------
    def _call(self, method: str, api: str, body: Any = None, *, write: bool = False,
              guard: str | None = None) -> dict:
        if not api.startswith("/api/api/"):
            raise PermissionScopeError("api must start /api/api/: " + api)
        if write:
            if self.app_code != "cplab_exp_01":
                raise PermissionScopeError("writes only allowed for cplab_exp_01")
            if guard == "destructive" and not self.allow_destructive:
                raise PermissionScopeError("destructive permission API disabled")
        r = self.transport(method, api, body)
        if not isinstance(r, dict):
            raise PermissionAPIError("transport returned non-dict")
        status = r.get("status", 0)
        b = r.get("body")
        if status != 200:
            raise PermissionAPIError("HTTP %s: %s" % (status, str(b)[:200]))
        if not isinstance(b, dict) or b.get("errcode") != 0:
            raise PermissionAPIError("errcode=%s errmsg=%s" % ((b or {}).get("errcode"), (b or {}).get("errmsg")))
        return b.get("data")

    def _assert_schemas(self, schemas: list[str]) -> None:
        bad = sorted(set(schemas) - self.allowed_schema_codes)
        if bad:
            raise PermissionScopeError("schema outside allowed experiment set: %s" % bad)

    def _assert_groups(self, gids: list[str]) -> None:
        bad = sorted(set(gids) - self.allowed_group_ids)
        if bad:
            raise PermissionScopeError("permission group outside allowed set: %s" % bad)

    # ---------- read ----------
    def get_apppackage(self) -> dict:
        return self._call("GET", "/api/api/system/permission/get_apppackage?appCode=" + self.app_code)

    def get_group(self, group_id: str) -> dict:
        return self._call("GET", "/api/api/system/permission/get_group?id=%s&appCode=%s" % (group_id, self.app_code))

    def get_function_detail(self, function_permission_id: str, group_id: str, schema_code: str) -> dict:
        self._assert_schemas([schema_code])
        return self._call("GET", "/api/api/system/permission/get-function-permission-detail?functionPermissionId=%s&permissionGroupId=%s&schemaCode=%s"
                          % (function_permission_id, group_id, schema_code))

    def get_permission_combination(self, schema_code: str) -> dict:
        self._assert_schemas([schema_code])
        return self._call("GET", "/api/api/system/permission/getPermissionCombination?schemaCode=" + schema_code)

    def get_basic_perm(self, schema_code: str) -> dict:
        self._assert_schemas([schema_code])
        return self._call("GET", "/api/api/system/permission/getBasicPerm?schemaCode=" + schema_code)

    def count_enabled_groups(self) -> Any:
        return self._call("GET", "/api/api/system/permission/countEnabledGroups?appCode=" + self.app_code)

    def merge_user_permission_group(self, body: dict) -> Any:
        """Read-only merge view: POST /organization/authorization/mergePermissionsGroup (no state change)."""
        return self._call("POST", "/api/api/organization/authorization/mergePermissionsGroup", body)

    # ---------- write ----------
    def update_function(self, dtos: list[dict]) -> Any:
        if not isinstance(dtos, list) or not dtos:
            raise PermissionScopeError("update_function requires a non-empty array DTO")
        schemas = [d.get("schemaCode") for d in dtos]
        self._assert_schemas(schemas)
        for d in dtos:
            if d.get("permissionGroupId"):
                self._assert_groups([d["permissionGroupId"]])
            if d.get("schemaCode") != d.get("functionCode") and d.get("functionCode") not in (None, ""):
                raise PermissionScopeError("functionCode must equal schemaCode for experiment models")
        return self._call("POST", "/api/api/system/permission/update_function", dtos, write=True)

    def update_group_and_functions(self, payload: dict) -> Any:
        if payload.get("appCode") != self.app_code:
            raise PermissionScopeError("group payload appCode mismatch")
        if payload.get("id"):
            self._assert_groups([payload["id"]])
        fps = payload.get("functionPermissions") or []
        self._assert_schemas([d.get("schemaCode") for d in fps])
        return self._call("POST", "/api/api/system/permission/updatePermissionGroupAndFunction", payload, write=True)

    def update_group_status(self, group_ids: list[str], enabled: bool) -> Any:
        self._assert_groups(group_ids)
        return self._call("POST", "/api/api/system/permission/updatePermissionGroupStatus",
                          [{"id": g, "enabled": bool(enabled)} for g in group_ids], write=True)

    def create_group(self, payload: dict) -> Any:
        if payload.get("appCode") != self.app_code:
            raise PermissionScopeError("create_group appCode mismatch")
        return self._call("POST", "/api/api/system/permission/create_group", payload, write=True)

    def copy_group(self, payload: dict) -> Any:
        if payload.get("appCode") != self.app_code:
            raise PermissionScopeError("copy_group appCode mismatch")
        return self._call("POST", "/api/api/system/permission/copy_group", payload, write=True)

    def delete_group(self, group_id: str) -> Any:
        self._assert_groups([group_id])
        return self._call("POST", "/api/api/system/permission/delete_group?id=" + group_id, None,
                          write=True, guard="destructive")

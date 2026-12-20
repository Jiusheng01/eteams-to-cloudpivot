# -*- coding: utf-8 -*-
"""只读安全护栏：写接口硬拒绝。

三层防线（任意一层判定为写就拒绝，绝不发请求）：
  1. 方法白名单：只允许 GET / POST；
  2. 路径前缀：必须以 /api/ 开头；
  3. 端点名：末段必须以只读动词前缀开头（get/find/query/list/check/...）；
  4. 显式黑名单：已知的写/变更端点（save*/update*/delete*/create*/add*/publish/import/copy/
     remove/submit/approve/reject/send/notify/upload/checkin/bind/unbind/... 出现在路径任意段）一律拒绝。

与共享网关 tools/eteams_api.mjs 的 checkReadOnly 语义保持一致并更严格（网关做兜底）。
"""
from __future__ import annotations

import re
from typing import Iterable

ALLOWED_METHODS = frozenset({"GET", "POST"})

READ_PREFIXES = (
    "get", "find", "query", "list", "check", "load", "read", "search", "count", "is", "has",
    "can", "show", "preview", "view", "fetch", "select", "describe", "exist", "exits", "detail",
    "tree", "page", "info", "stat", "calc", "test", "validate", "verify", "export", "download",
    "print", "render", "resolve", "parse", "lookup", "dict", "enum", "menu", "option", "all",
)
_READ_PREFIX_RE = re.compile(r"^(?:" + "|".join(sorted(READ_PREFIXES, key=len, reverse=True)) + r")", re.I)

# 需求中明确列出的写动词（作为末段开头出现即拒绝；未列入只读前缀时同样被第 3 层拒绝）
WRITE_VERBS = (
    "save", "update", "delete", "create", "add", "publish", "import", "copy", "remove",
    "submit", "approve", "reject", "send", "notify", "upload", "insert", "modify", "sync",
    "move", "enable", "disable", "restore", "execute", "trigger", "run", "reset", "clear",
    "batch", "apply", "commit", "bind", "unbind", "assign", "grant", "revoke", "change",
    "edit", "set", "del", "drop", "truncate", "write", "do",
)

# 显式黑名单：出现在完整 pathname 的任意位置（小写匹配）即拒绝
EXPLICIT_DENY_PATTERNS = [
    r"/save[a-z0-9_\-]*", r"/update[a-z0-9_\-]*", r"/delete[a-z0-9_\-]*", r"/del[a-z0-9_\-]*",
    r"/create[a-z0-9_\-]*", r"/add[a-z0-9_\-]*", r"/publish[a-z0-9_\-]*", r"/import[a-z0-9_\-]*",
    r"/copy[a-z0-9_\-]*", r"/remove[a-z0-9_\-]*", r"/submit[a-z0-9_\-]*", r"/approve[a-z0-9_\-]*",
    r"/reject[a-z0-9_\-]*", r"/send[a-z0-9_\-]*", r"/notify[a-z0-9_\-]*", r"/upload[a-z0-9_\-]*",
    r"/insert[a-z0-9_\-]*", r"/modify[a-z0-9_\-]*", r"/sync[a-z0-9_\-]*", r"/move[a-z0-9_\-]*",
    r"/enable[a-z0-9_\-]*", r"/disable[a-z0-9_\-]*", r"/restore[a-z0-9_\-]*", r"/execute[a-z0-9_\-]*",
    r"/trigger[a-z0-9_\-]*", r"/reset[a-z0-9_\-]*", r"/clear[a-z0-9_\-]*", r"/apply[a-z0-9_\-]*",
    r"/commit[a-z0-9_\-]*", r"/bind[a-z0-9_\-]*", r"/unbind[a-z0-9_\-]*", r"/assign[a-z0-9_\-]*",
    r"/grant[a-z0-9_\-]*", r"/revoke[a-z0-9_\-]*", r"/checkin\b", r"/deploy[a-z0-9_\-]*",
    r"/saveform", r"/saveformandlayout", r"/deleteform", r"/updateformstatus", r"/copyform",
    r"/xmlimport", r"/saveconditionset", r"/savefields", r"/addfield", r"/delfield", r"/publish",
]
_EXPLICIT_DENY_RE = re.compile("|".join(EXPLICIT_DENY_PATTERNS), re.I)

# 供 api-registry / 测试 / 文档引用的典型写接口（即使改名为只读前缀也会被显式黑名单拦截）
KNOWN_WRITE_ENDPOINTS = [
    ("POST", "/api/workflow/core/form/formmanage/saveForm"),
    ("POST", "/api/workflow/core/form/formmanage/saveFormAndLayout"),
    ("POST", "/api/workflow/core/form/formmanage/deleteForm"),
    ("POST", "/api/workflow/core/form/formmanage/updateFormStatus"),
    ("POST", "/api/workflow/core/form/formmanage/copyForm"),
    ("POST", "/api/workflow/core/form/formmanage/publish"),
    ("POST", "/api/workflow/pathdef/rule/condition/saveConditionSet"),
    ("POST", "/api/bs/workflow/pathdef/chart/checkin"),
    ("POST", "/api/bs/workflow/pathdef/baseSet/saveBaseSet"),
    ("POST", "/api/bs/workflow/pathdef/baseSet/xmlImport"),
    ("POST", "/api/form/datasources/saveOrUpdateDataTemplate"),
    ("POST", "/api/form/datasources/deleteDataTemplate"),
    ("POST", "/api/workflow/core/form/formmanage/addField"),
    ("POST", "/api/workflow/core/form/formmanage/delField"),
    ("POST", "/api/workflow/core/form/formmanage/saveFields"),
]


class WriteEndpointDenied(PermissionError):
    """请求被只读护栏拒绝（写接口 / 非白名单方法 / 非 /api/ 路径）。"""

    def __init__(self, method: str, path: str, reason: str):
        self.method, self.path, self.reason = method, path, reason
        super().__init__(f"WRITE_ENDPOINT_DENIED: {method} {path} -> {reason}")


def _leaf(pathname: str) -> str:
    segs = [s for s in pathname.split("/") if s]
    return segs[-1] if segs else ""


def check_readonly(method: str, path: str):
    """返回 None 表示允许；返回字符串表示拒绝原因。"""
    if not method or not isinstance(method, str):
        return "missing method"
    m = method.upper()
    if m not in ALLOWED_METHODS:
        return f"method not allowed: {m} (only GET/POST)"
    if not path or not isinstance(path, str):
        return "missing path"
    if not path.startswith("/api/"):
        return "path must start with /api/"
    pathname = path.split("?", 1)[0]
    if ".." in pathname or "//" in pathname.replace("https://", "").replace("http://", ""):
        return "suspicious path"
    if _EXPLICIT_DENY_RE.search(pathname):
        return "explicit write-endpoint blacklist matched"
    leaf = _leaf(pathname)
    if not leaf:
        return "empty endpoint"
    if not _READ_PREFIX_RE.match(leaf):
        return f"endpoint name does not start with a read-only verb: {leaf}"
    return None


def is_readonly(method: str, path: str) -> bool:
    return check_readonly(method, path) is None


def assert_readonly(method: str, path: str) -> None:
    reason = check_readonly(method, path)
    if reason:
        raise WriteEndpointDenied(method, path, reason)


def assert_requests_readonly(requests: Iterable) -> None:
    """requests: 可迭代的 dict {method, path} 或带 .method/.path 属性的对象。整批校验，任一不合规即抛异常。"""
    for r in requests:
        if isinstance(r, dict):
            method, path = r.get("method", "POST"), r.get("path", "")
        else:
            method, path = getattr(r, "method", "POST"), getattr(r, "path", "")
        assert_readonly(method, path)


def partition_requests(requests: Iterable) -> tuple:
    """把请求分成 (allowed, denied)；denied 项为 (request, reason)。"""
    allowed, denied = [], []
    for r in requests:
        method = r.get("method", "POST") if isinstance(r, dict) else getattr(r, "method", "POST")
        path = r.get("path", "") if isinstance(r, dict) else getattr(r, "path", "")
        reason = check_readonly(method, path)
        if reason:
            denied.append((r, reason))
        else:
            allowed.append(r)
    return allowed, denied

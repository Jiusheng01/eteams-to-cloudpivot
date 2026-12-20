# -*- coding: utf-8 -*-
"""校验器包：IR 结构校验、引用完整性、敏感信息扫描、采集验收。"""
from .validate import (  # noqa: F401
    validate_ir_document, check_referential_integrity, scan_sensitive, acceptance_summary,
)

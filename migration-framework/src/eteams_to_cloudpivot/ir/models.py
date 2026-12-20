"""Lightweight Source IR v3 object model registry + serializable envelope record.

The JSON Schema in schemas/source-ir-v3.schema.json is the normative structural
contract. This module provides the Python-side stable model descriptors and a
small dataclass for envelope serialization (dict-compatible canonical form).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .envelope import OBJECT_TYPES, SCHEMA_VERSION, SOURCE_PLATFORM

OBJECT_MODEL_REGISTRY: dict[str, dict[str, str]] = {
    "ApplicationIR": {"purpose": "源端模块应用索引（workflow / biaoge）", "key": "module"},
    "DataModelIR": {"purpose": "表单逻辑数据模型（主表，含全部字段 ID）", "key": "formId"},
    "FieldIR": {"purpose": "字段全量语义 + 原始 rawConfig 留存", "key": "fieldId"},
    "FormIR": {"purpose": "表单根对象（设计器、状态、计数）", "key": "formId"},
    "ControlIR": {"purpose": "控件实例（字段控件 / 子表控件 / 关联面板控件）", "key": "controlId"},
    "ControlPropertyIR": {"purpose": "控件语义属性（值 + 值类型 + 来源指针）", "key": "propertyKey"},
    "LayoutIR": {"purpose": "页面布局（分页/终端/组件计数 + 字段排序）", "key": "layoutId"},
    "SubtableIR": {"purpose": "普通内嵌子表（DataTable / DetailTable）", "key": "subTableId"},
    "RelatedPanelIR": {"purpose": "跨表 SubTableControl 关联面板（不是 DataTable）", "key": "panelId"},
    "RelationIR": {"purpose": "字段关系（关联明细 / 关联流程 / 其它关系）", "key": "relationId"},
    "FormulaIR": {"purpose": "字段公式引用与公式正文（可获取时）", "key": "formulaId"},
    "WorkflowIR": {"purpose": "审批流程根对象（基础设置 + 主表单绑定）", "key": "workflowId"},
    "WorkflowNodeIR": {"purpose": "流程节点（操作者组、规则、节点设置、字段权限）", "key": "nodeId"},
    "WorkflowEdgeIR": {"purpose": "流程连线（条件、默认、退回、动作）", "key": "edgeId"},
    "PermissionIR": {"purpose": "节点字段权限（读/写/禁用写/默认属性）", "key": "permissionId"},
    "ViewIR": {"purpose": "视图占位对象；本次视图配置未采集（not_modelled）", "key": "viewId"},
    "BusinessRuleIR": {"purpose": "业务规则（流程连线条件）或显式未建模占位", "key": "ruleId"},
    "DataRuleIR": {"purpose": "字段级校验 / 条件数据规则", "key": "ruleId"},
    "ActionIR": {"purpose": "节点菜单动作集合（tenants 菜单项原文摘要）", "key": "actionId"},
    "DependencyIR": {"purpose": "依赖图边（含 resolutionStatus）", "key": "dependencyId"},
    "MigrationPlanIR": {"purpose": "依赖拓扑驱动的只读迁移计划骨架（不写入目标）", "key": "planId"},
}

assert set(OBJECT_MODEL_REGISTRY) == set(OBJECT_TYPES)


@dataclass
class IRRecord:
    """A generic envelope record; unknown extension keys stay in extensions."""

    object_type: str
    resource_id: str
    resource_code: str | None = None
    name: str | None = None
    dependencies: list[dict] = field(default_factory=list)
    original_evidence: list[dict] = field(default_factory=list)
    normalization_status: str = "normalized"
    unsupported_properties: list[dict] = field(default_factory=list)
    validation_status: dict = field(default_factory=lambda: {"level": "not_verified", "isModelled": False, "basis": ""})
    extensions: dict = field(default_factory=dict)
    source_version: str = "1.0"
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        base: dict[str, Any] = {
            "schemaVersion": SCHEMA_VERSION,
            "objectType": self.object_type,
            "sourcePlatform": SOURCE_PLATFORM,
            "sourceVersion": self.source_version,
            "resourceId": self.resource_id,
            "resourceCode": self.resource_code,
            "name": self.name,
            "dependencies": self.dependencies,
            "originalEvidence": self.original_evidence,
            "normalizationStatus": self.normalization_status,
            "unsupportedProperties": self.unsupported_properties,
            "validationStatus": self.validation_status,
            "extensions": self.extensions,
        }
        base.update(self.payload)
        return base

    @classmethod
    def from_dict(cls, data: dict) -> "IRRecord":
        return cls(
            object_type=data.get("objectType", ""),
            resource_id=data.get("resourceId", ""),
            resource_code=data.get("resourceCode"),
            name=data.get("name"),
            dependencies=list(data.get("dependencies", [])),
            original_evidence=list(data.get("originalEvidence", [])),
            normalization_status=data.get("normalizationStatus", "normalized"),
            unsupported_properties=list(data.get("unsupportedProperties", [])),
            validation_status=data.get("validationStatus", {}),
            extensions=dict(data.get("extensions", {})),
            source_version=data.get("sourceVersion", "1.0"),
            payload={k: v for k, v in data.items() if k not in {
                "schemaVersion", "objectType", "sourcePlatform", "sourceVersion", "resourceId",
                "resourceCode", "name", "dependencies", "originalEvidence", "normalizationStatus",
                "unsupportedProperties", "validationStatus", "extensions"}},
        )

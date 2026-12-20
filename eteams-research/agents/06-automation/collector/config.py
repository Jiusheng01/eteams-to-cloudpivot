# -*- coding: utf-8 -*-
"""路径与常量配置。所有路径都可通过环境变量或 CLI 参数覆盖，不把个人桌面路径当唯一选项。

环境变量：
  ETEAMS_HOUSE_ROOT            自动化工作根目录（含 eteams-form-export / eteams-workflow-export / eteams-research）
  ETEAMS_FORM_EXPORT_ROOT      已导出的表单 raw 根（默认 <house>/eteams-form-export）
  ETEAMS_WORKFLOW_EXPORT_ROOT  已导出的流程根（含 workflows/<id>.json；默认按候选列表探测）
  ETEAMS_GATEWAY_SCRIPT        只读网关脚本（默认 <eteams-research>/tools/eteams_api.mjs）
  A06_WORK_DIR                 采集工作目录（默认 agents/06-automation/_work）
  A06_NODE_BIN                 node 可执行文件（默认 node）
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

COLLECTOR_DIR = Path(__file__).resolve().parent
AGENT_DIR = COLLECTOR_DIR.parent
RESEARCH_ROOT = AGENT_DIR.parent.parent            # .../eteams-research
DEFAULT_HOUSE_ROOT = RESEARCH_ROOT.parent          # .../自动化


def _env_path(name: str) -> Optional[Path]:
    v = os.environ.get(name)
    return Path(v).expanduser().resolve() if v else None


def default_house_root() -> Path:
    return _env_path("ETEAMS_HOUSE_ROOT") or DEFAULT_HOUSE_ROOT


def default_form_export_root(house: Optional[Path] = None) -> Path:
    return _env_path("ETEAMS_FORM_EXPORT_ROOT") or (house or default_house_root()) / "eteams-form-export"


def default_workflow_export_root(house: Optional[Path] = None) -> Optional[Path]:
    env = _env_path("ETEAMS_WORKFLOW_EXPORT_ROOT")
    if env:
        return env
    h = house or default_house_root()
    candidates = [
        h / "eteams-workflow-export",
        Path.home() / "Desktop" / "泛微" / "eteams-workflow-export",
        RESEARCH_ROOT / "eteams-workflow-export",
    ]
    for c in candidates:
        try:
            if (c / "workflows").is_dir() and any((c / "workflows").glob("*.json")):
                return c
        except OSError:
            continue
    # 返回第一个存在的目录（可能只有工具、没有 workflows）
    for c in candidates:
        if c.is_dir():
            return c
    return None


def default_gateway_script() -> Path:
    return _env_path("ETEAMS_GATEWAY_SCRIPT") or (RESEARCH_ROOT / "tools" / "eteams_api.mjs")


def default_work_dir() -> Path:
    return _env_path("A06_WORK_DIR") or (AGENT_DIR / "_work")


@dataclass
class Paths:
    house_root: Path = field(default_factory=default_house_root)
    form_export_root: Path = field(default_factory=default_form_export_root)
    workflow_export_root: Optional[Path] = field(default_factory=default_workflow_export_root)
    work_dir: Path = field(default_factory=default_work_dir)
    gateway_script: Path = field(default_factory=default_gateway_script)
    research_root: Path = field(default_factory=lambda: RESEARCH_ROOT)
    node_bin: str = field(default_factory=lambda: os.environ.get("A06_NODE_BIN") or "node")

    # ---- 派生目录 ----
    @property
    def raw_dir(self) -> Path:            # 采集器自己的原始响应归档（在线/离线复制）
        return self.work_dir / "raw"

    @property
    def normalized_dir(self) -> Path:     # 标准化 JSON
        return self.work_dir / "normalized"

    @property
    def ir_dir(self) -> Path:             # Source IR
        return self.work_dir / "ir"

    @property
    def snapshot_dir(self) -> Path:
        return self.work_dir / "snapshots"

    @property
    def report_dir(self) -> Path:
        return self.work_dir / "reports"

    @property
    def state_file(self) -> Path:
        return self.work_dir / "state.json"

    @property
    def manifest_file(self) -> Path:
        return self.work_dir / "manifest.json"

    @property
    def gateway_out_dir(self) -> Path:    # 真实只读调用的原始响应进入统一证据库
        return self.research_root / "evidence" / "api-calls" / "a06-automation"

    def ensure(self) -> "Paths":
        for d in (self.work_dir, self.raw_dir, self.normalized_dir, self.ir_dir, self.snapshot_dir, self.report_dir):
            d.mkdir(parents=True, exist_ok=True)
        return self

    def describe(self) -> dict:
        return {
            "houseRoot": str(self.house_root),
            "formExportRoot": str(self.form_export_root),
            "workflowExportRoot": str(self.workflow_export_root) if self.workflow_export_root else None,
            "workDir": str(self.work_dir),
            "gatewayScript": str(self.gateway_script),
            "gatewayScriptExists": self.gateway_script.exists(),
        }

    @classmethod
    def from_args(cls, args=None) -> "Paths":
        """从 argparse Namespace 构造；未给出的字段用环境变量/默认值。"""
        p = cls()
        if args is None:
            return p
        if getattr(args, "house_root", None):
            p.house_root = Path(args.house_root).expanduser().resolve()
        if getattr(args, "form_export_root", None):
            p.form_export_root = Path(args.form_export_root).expanduser().resolve()
        elif not os.environ.get("ETEAMS_FORM_EXPORT_ROOT") and getattr(args, "house_root", None):
            p.form_export_root = default_form_export_root(p.house_root)
        if getattr(args, "workflow_export_root", None):
            p.workflow_export_root = Path(args.workflow_export_root).expanduser().resolve()
        elif not os.environ.get("ETEAMS_WORKFLOW_EXPORT_ROOT") and getattr(args, "house_root", None):
            p.workflow_export_root = default_workflow_export_root(p.house_root)
        if getattr(args, "work_dir", None):
            p.work_dir = Path(args.work_dir).expanduser().resolve()
        if getattr(args, "gateway_script", None):
            p.gateway_script = Path(args.gateway_script).expanduser().resolve()
        if getattr(args, "node_bin", None):
            p.node_bin = args.node_bin
        return p


# ---------------- 领域常量（来自前端证据与已有采集器，不臆造） ----------------

MODULES = ("workflow", "biaoge")
API_MODULE = {"workflow": "workflow/core", "biaoge": "formdatareport"}
MODULE_NAMES = {"workflow": "工作流（流程表单）", "biaoge": "业务台账（表单报表）", "workflow-process": "审批流程定义"}

# 新版设计器(pageLayouts)里表示“子表/关联明细面板”的组件
NEW_SUBTABLE_TYPES = {"DetailTable", "SubTable", "DataTable"}
NEW_EMBEDDED_SUBTABLE_COMPONENT_KEYS = {"DataTable"}
NEW_RELATED_PANEL_COMPONENT_KEYS = {"SubTableControl"}
# 老版设计器(layoutDetail)里表示“内嵌子表 / 关联明细面板”的组件
OLD_EMBEDDED_SUBTABLE_TYPES = {"DataTable", "DetailTable"}
OLD_RELATED_PANEL_TYPES = {"SubTableControl"}

SUBTABLE_COMPONENT_KEYS = NEW_EMBEDDED_SUBTABLE_COMPONENT_KEYS | NEW_RELATED_PANEL_COMPONENT_KEYS | OLD_EMBEDDED_SUBTABLE_TYPES | OLD_RELATED_PANEL_TYPES

CONTAINER_TYPES = {
    "InternalContainer", "ColumnTwo", "ColumnThree", "MultiColumn", "Collapse",
    "TabControl", "Container", "Frame", "TbLayout", "ColumnPanel", "Fold", "SubLayout",
}
DECOR_TYPES = {"Paragraph", "DivideLine", "DividingLine", "SimpleText", "Monitor", "CustomPage"}

# 关联类控件：新版/老版共同可识别的类型（完整注册表由 agent 01/03 维护，这里只用于采集分类）
RELATION_TYPES = {
    "FormData", "FormComponent", "Workflow", "Customer", "CustomerComponent", "ContactComponent",
    "ClueComponent", "ChanceComponent", "ActivityComponent", "QuoteComponent", "CompetitorComponent",
    "WorkreportComponent", "AttendComponent", "Task", "Document", "RelateBrowser", "RelateTag",
}
BUTTON_TYPES = {"Button", "FormButton", "CustomButton"}

# 关系类型分类（仅采集期粗分类，最终语义以 agent 03 relation-type-registry 为准）
RELATION_KIND = {
    "FormComponent": "external_related_detail",
    "FormData": "external_related_detail",
    "Workflow": "related_workflow",
    "SubTableControl": "external_related_detail_panel",
    "Task": "related_task",
    "Document": "related_document",
}

# 设计器版本 / 验证等级（统一枚举，见 RESEARCH_BRIEF §4）
VERIFICATION_LEVELS = (
    "static_verified", "api_verified", "sample_verified", "cross_sample_verified",
    "inferred", "needs_dependency", "not_verified",
)

"""Shared path constants for the Agent 06 local-only toolchain."""
from __future__ import annotations

from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = AGENT_DIR.parents[3]
CLOUDPIVOT_DIR = WORKSPACE_ROOT / "cloudpivot-export"
PHASE3_DIR = CLOUDPIVOT_DIR / "research" / "phase3"
BATCH1_RESULT_DIR = CLOUDPIVOT_DIR / "batch1-result"
DESKTOP_ETEAMS_DIR = Path("C:/Users/imac/Desktop/泛微")


def rel_to_workspace(path) -> str:
    """POSIX path relative to the workspace root when inside it, else absolute."""
    p = Path(path).resolve()
    try:
        return p.relative_to(WORKSPACE_ROOT).as_posix()
    except ValueError:
        return str(p)


def display_path(path) -> str:
    return rel_to_workspace(path)


def resolve_input(path: str) -> Path:
    """Resolve absolute paths as-is and relative paths against the workspace root."""
    p = Path(path)
    if not p.is_absolute():
        p = WORKSPACE_ROOT / p
    return p.resolve()

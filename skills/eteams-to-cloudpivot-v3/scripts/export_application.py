"""Use the same application exporter from a checkout or an installed Skill."""

from pathlib import Path
import runpy
import sys


def main():
    skill = Path(__file__).resolve().parents[1]
    program = Path("engineering/eteams-app-export/export_application.py")
    for root in (skill / "assets/application-export", skill.parents[1]):
        exporter = root / program
        if exporter.is_file():
            runpy.run_path(str(exporter), run_name="__main__")
            return
    sys.exit("找不到统一采集器。请使用完整 Skill 安装包，或从完整仓库运行此命令。")


if __name__ == "__main__":
    main()

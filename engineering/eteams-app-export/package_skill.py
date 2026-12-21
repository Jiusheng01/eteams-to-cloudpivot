"""Build a standalone Skill ZIP with the canonical application-export scripts."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "skills/eteams-to-cloudpivot-v3"
EXPORTER_FILES = (
    "engineering/eteams-app-export/export_application.py",
    "engineering/eteams-app-export/capture.js",
    "engineering/eteams-workflow-export/exporter.js",
    "engineering/eteams-workflow-export/build_export.py",
    "skills/eteams-to-cloudpivot-v3/scripts/export_old_form.js",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    files = {}
    for directory in ("agents", "assets", "examples", "references", "schemas", "scripts", "tests"):
        for path in (SKILL / directory).rglob("*"):
            rel = path.relative_to(SKILL)
            if path.is_file() and not any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
                if rel.parts[:2] != ("assets", "application-export") and path.suffix not in (".pyc", ".pyo"):
                    files[rel.as_posix()] = path
    files["SKILL.md"] = SKILL / "SKILL.md"
    for entry in EXPORTER_FILES:
        files[f"assets/application-export/{entry}"] = REPO / entry
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    with ZipFile(args.out, "x", compression=ZIP_DEFLATED) as archive:
        for name, path in sorted(files.items()):
            archive.writestr(f"{SKILL.name}/{name}", path.read_bytes())


if __name__ == "__main__":
    main()

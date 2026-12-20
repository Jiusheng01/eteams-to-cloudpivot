"""Run the stdlib security unittest suite and write SECURITY_GATE_REPORT.json.

Usage (from migration-framework):
    python tests/security/build_security_report.py

Uses only the standard library.  Coverage is measured with stdlib trace; it
is reported for the security package only.  No network or platform call is
made: all fixtures are synthetic in-memory objects.
"""

from __future__ import annotations

import io
import json
import os
import platform
import sys
import time
import trace
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
SEC_DIR = SRC / "eteams_to_cloudpivot" / "security"
TESTS_DIR = Path(__file__).resolve().parent
REPORT_PATH = ROOT / "reports" / "SECURITY_GATE_REPORT.json"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

TEST_COMMAND = 'python -m unittest discover -s tests/security -p "test_*.py" -v'

REQUIREMENTS = [
    ("experiment_normal_write_allowed", [
        "test_security_gate.ScopeGuardTests.test_valid_lab_write_allowed_with_explicit_execution",
        "test_security_gate.RequestGuardTests.test_lab_create_normal_write_allowed",
        "test_security_gate.RequestGuardTests.test_form_update_with_hydration_allowed",
    ]),
    ("formal_resource_denied", [
        "test_security_gate.ResourceGuardTests.test_formal_ledger_resource_denied",
        "test_security_gate.RequestGuardTests.test_formal_resource_request_denied",
    ]),
    ("forged_lab_prefix_denied", [
        "test_security_gate.ResourceGuardTests.test_forged_lab_prefix_denied",
    ]),
    ("cross_app_write_denied", [
        "test_security_gate.ResourceGuardTests.test_cross_app_ownership_denied",
        "test_security_gate.RequestGuardTests.test_cross_app_request_denied",
        "test_security_gate.ImportGuardTests.test_import_cross_app_reference_denied",
    ]),
    ("unknown_ownership_denied", [
        "test_security_gate.ResourceGuardTests.test_unknown_ownership_denied",
        "test_security_gate.RequestGuardTests.test_unknown_resource_denied_in_request",
    ]),
    ("global_config_denied", [
        "test_security_gate.ResourceGuardTests.test_global_config_denied",
        "test_security_gate.RequestGuardTests.test_global_config_body_is_denied",
    ]),
    ("unsafe_import_denied", [
        "test_security_gate.ImportGuardTests.test_import_formal_collision_denied",
        "test_security_gate.ImportGuardTests.test_import_wrong_app_denied",
        "test_security_gate.ImportGuardTests.test_import_path_traversal_denied",
        "test_security_gate.ImportGuardTests.test_import_auto_trigger_denied",
        "test_security_gate.ImportGuardTests.test_import_needs_complete_ledger_proof",
        "test_security_gate.ImportGuardTests.test_import_lab_conflict_requires_explicit_overwrite",
    ]),
    ("hidden_formal_reference_found", [
        "test_security_gate.RequestGuardTests.test_hidden_formal_schema_reference_is_discovered",
        "test_security_gate.RequestGuardTests.test_hidden_reference_in_json_string_key_is_discovered",
    ]),
    ("credential_log_redaction", [
        "test_security_gate.RedactionAndAuditTests.test_recursive_redaction_preserves_structure",
        "test_security_gate.RedactionAndAuditTests.test_audit_logger_redacts_and_chains",
    ]),
    ("invalid_domain_denied", [
        "test_security_gate.ScopeGuardTests.test_invalid_domains_and_schemes_denied",
    ]),
]


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _executable_lines(path: Path) -> set[int]:
    source = path.read_text(encoding="utf-8")
    code = compile(source, str(path), "exec")
    lines: set[int] = set()

    def walk(co):
        for start, _end, lineno in co.co_lines():
            if lineno is not None:
                lines.add(lineno)
        for const in co.co_consts:
            if isinstance(const, types.CodeType):
                walk(const)

    walk(code)
    return lines


def main() -> int:
    # Trace discovery/import as well as execution so module-level lines count.
    loader = unittest.TestLoader()
    tracer = trace.Trace(count=1, trace=0, ignoredirs=[sys.prefix, sys.exec_prefix])
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=1)

    started = time.perf_counter()

    def discover_and_run():
        suite = loader.discover(str(TESTS_DIR), pattern="test_*.py", top_level_dir=str(TESTS_DIR))
        ids = sorted(test.id() for test in _iter_tests(suite))
        return ids, runner.run(suite)

    all_tests, result = tracer.runfunc(discover_and_run)
    duration = time.perf_counter() - started
    counts = tracer.results().counts

    failures = {test.id() for test, _tb in result.failures}
    errors = {test.id() for test, _tb in result.errors}
    skipped = {test.id() for test, _reason in result.skipped}
    expected_failures = {test.id() for test, _tb in result.expectedFailures}
    unexpected_successes = {test.id() for test in result.unexpectedSuccesses}

    test_results = []
    for test_id in all_tests:
        if test_id in failures:
            status = "FAIL"
        elif test_id in errors:
            status = "ERROR"
        elif test_id in skipped:
            status = "SKIPPED"
        elif test_id in expected_failures:
            status = "EXPECTED_FAILURE"
        elif test_id in unexpected_successes:
            status = "UNEXPECTED_SUCCESS"
        else:
            status = "PASS"
        test_results.append({"id": test_id, "status": status})

    passed_ids = {item["id"] for item in test_results if item["status"] == "PASS"}

    requirement_rows = []
    for name, ids in REQUIREMENTS:
        missing = [tid for tid in ids if tid not in all_tests]
        not_passed = [tid for tid in ids if tid not in passed_ids]
        requirement_rows.append({
            "scenario": name,
            "tests": ids,
            "covered": not missing and not not_passed,
            "missing_tests": missing,
            "not_passed": not_passed,
        })

    # Coverage of the security package only (stdlib trace counts).
    norm_sec = os.path.normcase(str(SEC_DIR.resolve()))
    executed: dict[str, set[int]] = {}
    for (filename, lineno), count in counts.items():
        if count <= 0:
            continue
        try:
            full = os.path.normcase(os.path.abspath(filename))
        except Exception:
            continue
        if full.startswith(norm_sec + os.sep) and full.endswith(".py"):
            executed.setdefault(os.path.basename(filename), set()).add(int(lineno))

    coverage_modules = []
    total_exec = 0
    total_hit = 0
    for path in sorted(SEC_DIR.glob("*.py")):
        lines = _executable_lines(path)
        hit = lines & executed.get(path.name, set())
        total_exec += len(lines)
        total_hit += len(hit)
        coverage_modules.append({
            "file": "src/eteams_to_cloudpivot/security/" + path.name,
            "executable_lines": len(lines),
            "executed_lines": len(hit),
            "line_coverage_percent": round(100.0 * len(hit) / len(lines), 2) if lines else 0.0,
            "missing_lines": sorted(lines - hit),
        })

    status = "PASS" if result.wasSuccessful() and all(r["covered"] for r in requirement_rows) else "FAIL"
    report = {
        "schema_version": "1.0",
        "report_type": "migration-security-gate",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "status": status,
        "scope": {
            "module_root": "migration-framework/src/eteams_to_cloudpivot/security/",
            "tests_root": "migration-framework/tests/security/",
            "policy": "migration-framework/security_policy.example.json",
            "target_origin": "https://cloudpivot.example.invalid",
            "authorised_laboratory": {"appCode": "cplab_exp_01", "namespace": "lab0"},
            "network_or_platform_calls": 0,
        },
        "test_command": TEST_COMMAND,
        "test_command_note": "Run from migration-framework. Standard library unittest only; tests insert src on sys.path.",
        "test_result": {
            "runner": "unittest",
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
            "expected_failures": len(result.expectedFailures),
            "unexpected_successes": len(result.unexpectedSuccesses),
            "successful": bool(result.wasSuccessful()),
            "exit_code": 0 if result.wasSuccessful() else 1,
            "duration_seconds": round(duration, 3),
            "tests": test_results,
        },
        "coverage": {
            "requirements": requirement_rows,
            "requirement_count": len(requirement_rows),
            "requirements_covered": sum(1 for r in requirement_rows if r["covered"]),
            "source_line_coverage": {
                "method": "stdlib trace.Trace(count=1) over discovery+run; executable lines from compile.co_lines",
                "files": coverage_modules,
                "total_executable_lines": total_exec,
                "total_executed_lines": total_hit,
                "total_line_coverage_percent": round(100.0 * total_hit / total_exec, 2) if total_exec else 0.0,
            },
        },
        "environment": {
            "python_version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
        },
        "notes": [
            "All tests use synthetic in-memory fixtures; no real credentials, network calls, or platform writes occur.",
            "Coverage excludes test files and third-party/stdlib code.",
            "A failed requirement matrix entry or unittest failure makes status FAIL.",
        ],
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("security gate report:", REPORT_PATH)
    print("status:", status)
    print("tests:", result.testsRun, "failures:", len(result.failures), "errors:", len(result.errors),
          "skipped:", len(result.skipped))
    print("requirements covered:", report["coverage"]["requirements_covered"], "/", len(requirement_rows))
    print("line coverage:", report["coverage"]["source_line_coverage"]["total_line_coverage_percent"], "%")
    if not result.wasSuccessful():
        print(stream.getvalue()[-8000:])
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

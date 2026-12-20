# INSTALLATION GUIDE — ROUND3 alpha build

**Version:** `v3.0.0-alpha` (ROUND3 build, 2026-12-20)  
**Status:** workspace-verified alpha; **no new independently installable Skill package or beta.1 ZIP is produced because full acceptance gates did not pass.**

## What is included in this delivery

- `MIGRATION_FINAL_REPORT.md`, `FORM_LAYOUT_VERIFICATION.md`, `APPLICATION_MIGRATION_ACCEPTANCE.md`
- `ROUND3_FINAL_STATUS.json`, `TEST_REPORT.json`, `REPAIR_EXECUTION_REPORT.json`, `REPAIR_PLAN.json`
- Cross-domain diff summaries and the 91-row field diff CSV
- Live-readback verification JSONs and before/after layout diffs
- One representative post-repair handover screenshot; the full screenshot set is in
  `migration-framework/closure/round3/evidence/screenshots/`

Authoritative source and complete evidence remain in `D:\奥哲迁移\自动化\migration-framework` (copy zips are provided separately only when listed in `DELIVERY_MANIFEST.json`).

## Reproduce the verification from the workspace

```powershell
$py = 'C:\Users\imac\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
Set-Location 'D:\奥哲迁移\自动化\migration-framework'
$env:PYTHONPATH = 'src'
& $py -X utf8 -m unittest discover -s tests/unit -p 'test_*.py' -q
& $py -X utf8 -m unittest discover -s tests/security -p 'test_*.py' -q
& $py -X utf8 -m unittest discover -s tests/regression -p '*.py' -q
```

Latest recorded run: **unit 184 + security 60 + regression 17 = 261/261 OK**.

Read-only verification of the final live state (requires the already logged-in Chrome/CDP session that was used for this workspace; no token/cookie is written):

```powershell
& $py -X utf8 closure\round3\tools\verify_layout_round3.py
& $py -X utf8 closure\round3\tools\verify_workflow_container_round3.py
```

The scripts read the frozen final snapshot `closure/runs/RUN-20261220-HR-R3-AFTER-WF-REPAIR/readback_snapshot.json`; they do not write the platform.

## Installation / upgrade / rollback (honest current state)

- The old `eteams-to-cloudpivot-v3.0.0-alpha.zip` at workspace root is a **pre-ROUND3** snapshot and is not self-contained for every CLI path (see `closure/round3/agents/a6/CLI_AND_GENERALITY_AUDIT.md`). Do not use it as evidence for the round3 layout module or fresh installation.
- A fresh-directory Skill install, WorkBuddy invocation and DSH Skill invocation have **not** been performed. Per instruction, beta.1/GA packaging is deferred until the P0/P1 gates pass.
- Rollback of this round's live changes: all operations are recorded in `closure/runs/RUN-20261220-HR-R3-*/` and `closure/round3/plans/*.json`. Do not blindly re-run old full-creation plans. Any rollback or further write must go through a new hash-bound plan, fresh state read, SecurityGate and readback.

## Safety

- Writes were limited to existing `hr_flow_mig_01` / `hrv1` / appId `35c475854fac4559a39f899fe05347a2`.
- No credentials, cookies, tokens or real approver names are included in this delivery.
- Do not point any future plan at a formal application; keep `Policy` allowlist exact and re-run dry-run/gate checks.

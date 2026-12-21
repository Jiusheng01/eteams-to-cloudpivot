# Command-line interface

eteams-to-cloudpivot 2.2.5 targets CloudPivot 8.6.51. It uses Python 3.10+ standard-library code. No network access, external Python packages, account or API key is required for conversion. Run from the skill directory, or use the absolute path to the script. On Windows substitute `py -3` for `python` if needed; quote paths containing spaces.

## Commands

For a capture JSON, an `applications.json` manifest, or an application export directory, use the primary entry point `python scripts/run.py INPUT --out audit`. It imports the bundled forms and reports related workflows for review. See [Unified application export](application-export.md) for input formats and conversion options.

Prefer a complete e-teams API JSON export for each form (new or old designer). Legacy WEF is supported as an alternative; do not provide both exports of the same form to the converter.

Inspect source configuration or native application:

```bash
python scripts/route_inputs.py "source.json" "native.zip"
python scripts/forms.py inspect "source.json" --template "native.zip"
python scripts/preflight.py "source.json" --base "base.zip"
```

Convert one form using a stable candidate code derived from its source ID (the historical `wef_` prefix is retained for backwards-compatible application identity):

```bash
python scripts/migrate.py "source.json" --base "base.zip" --out "result"
```

Inspect only:

```bash
python scripts/migrate.py "source.json" --base "base.zip" --out "audit" --mode inspect
```

Include separate native prototypes if needed:

```bash
python scripts/migrate.py "source.json" --base "base.zip" --native "controls.zip" --out "result"
```

Default `--mode convert` generates ZIP directly without confirmation; `draft` remains a legacy alias for permissive packaging. Neither authorizes live import. Pending differences remain in the report. Invalid base packages, missing required prototypes, and invalid references are not bypassed.

## Advanced usage

Supply several source files in any order; the CLI sorts known direct FormData dependencies. Repeated source IDs and cycles (including self-relations) are rejected instead of creating an unsafe guessed binding.

```bash
python scripts/migrate.py "contracts.json" "customers.json" --base "base.zip" --out "chain"
```

Use an independently reviewed migration plan for per-form application codes, selected list fields, source choice templates, formulas, selection mode and relation overrides:

```bash
python scripts/migrate.py --plan "reviewed-plan.json" --base "base.zip" --native "controls.zip" --out "candidates"
```

Plan format: [chain-packaging.md](chain-packaging.md). Relative source paths resolve from the plan directory. The CLI copies the effective plan into the new output directory with resolved input paths; the user's source plan is unchanged.

| Argument | Meaning |
| --- | --- |
| `sources ...` | One or more new/old API JSON files; legacy WEF is supported |
| `--plan PATH` | Reviewed plan instead of positional sources |
| `--base PATH` | Optional override; defaults to bundled CloudPivot 8.6.51 user-approved native reference ZIP |
| `--native PATH` | Optional native control sample ZIP; repeatable |
| `--out PATH` | New or empty output directory |
| `--mode convert/inspect/strict/draft` | Direct ZIP (default) / inspect only / require no pending differences / legacy permissive mode |
| `--code CODE` | Override candidate application code for a single source |
| `--stage-subtables` | Preserve external display-table columns without binding the source |
| `--visibility WEB MOBILE` | Exact, user-confirmed native visibility values; no default acknowledgement |
| `--version` | CLI version |

Without `--visibility` or the reviewed plan’s `expectedVisibility`, the packaging audit flags the inherited permission scope. Do not auto-confirm permissions. Candidate application codes are not checked against a live server.

## Outputs and exit codes

- Exit 0: inspection completed or candidate package generated; never means cloud import succeeded.
- Exit 2: preflight/structural failure or unresolved differences in strict mode. See the JSON status and output log.
- `migration-plan.json`: effective source mappings and candidate codes.
- `audit/migration-report.json`: full pending items and target plan.
- `audit.log`: underlying inspection output or errors.
- `packages/`: candidate application ZIP(s) and migration report, only when packaging proceeds.
- `packages.log`: packaging diagnostics, when attempted.

A failed inspection/packaging can leave diagnostics and partial results. Never import a partial dependency chain. Use a fresh directory after adjusting the plan. The wrapper never modifies source files, starts a browser, or contacts the target platform.

## Agent hosts

The archive contains a standard `eteams-to-cloudpivot/SKILL.md` directory. Install it with each host's local skill mechanism; keep the whole directory together.

- ChatGPT/Codex: invoke the installed skill and provide accessible local input files.
- WorkBuddy: upload the ZIP through its skill manager; grant only the needed workspace/file and Python permissions.
- DeepSeek Harness: extract the skill folder into a configured local root, e.g. project `.agents/skills/eteams-to-cloudpivot/` or `.dsh/skills/eteams-to-cloudpivot/`.
- Other Agent Skills hosts: use their documented local-skill loading mechanism.

Host compatibility requires Python invocation capability and access to inputs/outputs, not just recognizing SKILL.md. Cross-platform CLI design is not certification that a particular host or OS has been end-to-end tested. Use a small test form before a multi-form migration. Browser export scripts are separate interactive tasks.


## Bundled base

If `--base` is omitted, the CLI selects `assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip`. This is a user-approved full-control reference application, not a clean blank template. Preflight remains conservative and can block packaging until test-specific print/query/relation references are remapped or removed.


默认使用技能内置的云枢 8.6.51 全控件原生基包；只有需要覆盖基包时才传入 `--base`。内置包通过内容摘要精确识别，经过修改的副本不会继承内置信任。

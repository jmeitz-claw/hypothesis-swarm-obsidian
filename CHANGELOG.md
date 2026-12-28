# Changelog

All notable changes to Local-First Hypothesis Swarm. Pure Python standard library, Python 3.9+.

**Quick-start smoke test:** `pip install . && hypothesis-swarm rca ci-demo`

## v2.4 (User proof line comparison)

- **User-authored proof line.** Hypothesis notes can carry a "what would count as proof" line as `Proof: ...`, `What would count as proof: ...`, `Proof criterion: ...`, a `## Proof` / `## What would count as proof` section, or frontmatter `proof` / `proof_criterion` / `user_proof`. It is read before each cycle, stored as `user_proof`, never locked, and kept across cycles without replacing the swarm's `suggested_test`. A `Proof:` line written under `## Proof Criteria` is no longer absorbed into the locked criterion (previously it was, together with the `_none_` placeholder).
- **Harvest comparison.** When a hypothesis has a user proof line (or a v2.2 `proof_criteria`), Markdown and JSON harvests show `User proof`, `Swarm suggested test`, and a deterministic `proof_alignment` (`aligned` / `differs` / `user_only`) with a reason, plus a `Proof mismatches` summary and `proof_mismatches` in JSON. Output is unchanged when no proof line exists.
- **Loop context.** Proposer, critic, and synthesizer payloads include `user_proof_lines` when any exist, and their prompts say to read the line while still proposing an independent next test.

## v2.3.0 (Pre-Committed Executable Proof Gate)

- **Pre-Committed Proof Lock (`proof_gate.py`, `hypothesis-swarm proof-lock`).** Locks a hypothesis's `proof_criteria`, executable verification commands (expected exit code, optional stdout/stderr regex, timeout), `protected_test_files` (SHA-256 + Python AST per-test-function assertion inventory), and `protected_paths` globs into a tamper-evident `proof-lock.json` sealed with a canonical `lock_sha256` digest.
- **Executable Proof Gate & Anti-Reward-Hacking Audit (`hypothesis-swarm proof-verify`).** Verifies `lock_sha256` (`PG001`), protected test files & path globs (`PG002`–`PG003`), AST-level test-gaming (`PG004` deleted tests, `PG005` reduced assertions, `PG006` trivial/tautological assertions, `PG007` newly added skips/xfails, `PG008` broad exception swallowing, `PG009` widened mocks in pre-existing tests, `PG010` loosened numeric tolerances), non-Python diff skips (`PG012`), and runs pre-committed proof commands (`PG011`) with deterministic exit codes (`0` pass, `1` gate failed, `2` config/input error).
- **CI/CD & SARIF 2.1.0.** Emits `--out-json`, idempotent PR comment Markdown (`--out-md` with `<!-- hypothesis-swarm-proof-gate -->`), valid SARIF 2.1.0 (`--out-sarif`), and `--write-step-summary`. Ships fork-safe `ci-templates/proof-gate.yml`.
- **MCP Server (21 tools).** Adds `lock_proof_criteria` and `verify_proof_gate` to `mcp_server.py` (preserving all 19 existing tools; server version `2.3.0`).
- **Real-world OSS benchmark (`BENCHMARK_V2_3_OSS.md`).** On `pallets/click` (`fb0a8e1`), 6/6 clean PRs produced **0 false positives** and 15/15 planted reward-hacking/failure PRs were blocked (**1.0000 precision, 1.0000 recall, 1.0000 F1**, 317.5 ms mean latency including real `pytest` execution).
- **Verification:** 205/205 unit and adversarial tests pass with `-W error` on both Python 3.13.5 and Python 3.9.25.

## v2.2 (Obsidian pre-commitment and notes)

- **User-locked proof criteria (pre-commitment).** Hypothesis nodes gain optional `proof_criteria`, `proof_criteria_locked`, and `review_by` (ISO `YYYY-MM-DD`). Older stores load with safe defaults. A criterion supplied by the user (seed JSON, `set-proof`, MCP `set_proof_criteria`, or an edited note) is locked by default unless explicitly unlocked.
- **Obsidian round-trip.** Hypothesis notes render the fields in YAML frontmatter and a `## Proof Criteria (Locked)` / `## Proof Criteria` section. Edits to the section or frontmatter are read back before each save and cycle, so a user can write their own "what would count as proof" line before the loop looks for evidence.
- **Runtime guardrails.** Agent outputs that try to change `proof_criteria`, `proof_criteria_locked`, or `review_by` are stripped and recorded in `proof_criteria_audit`. A hypothesis with a locked criterion cannot become `supported` unless grounded supporting evidence addresses that criterion; the refusal is audited. Proposer, Critic, Synthesizer, and Prioritizer prompts state the same rule.
- **Harvest.** Markdown and JSON harvests show the proof-criteria badge (locked / unlocked / none), `review_by` with overdue / due / upcoming, and `stalled` / `insufficient_evidence` flags with a reason and the `missing_artifact` that would unlock the hypothesis.
- **User edits preserved.** Re-exporting node mirrors keeps custom frontmatter properties and user-written content (`## My Notes`, `<!-- user-notes:start -->` ... `<!-- user-notes:end -->`, other non-generated sections, trailing text).
- **Read-only notes ingestion.** `cli.py ingest-notes <folder>` (alias `import-vault`) and MCP tool `ingest_notes` import Markdown notes as provenance-backed evidence (path, relative path, `[[wikilinks]]`, headings, summary, mtime, sha256). Source notes are never modified; re-runs are deduplicated by relative path + content hash.

## v2.1 (Pro Bundle)

Everything in v2.0, plus:

- **GitHub Actions CI Auto-Triager.** `cli.py rca ci-triage` investigates a failing pull request and writes `pr_comment.md` and `ci_rca_report.json`; `cli.py rca ci-demo` runs the end-to-end demo. The drop-in workflow `ci-templates/hypothesis-swarm-rca.yml` keeps one PR comment per pull request (marker `<!-- hypothesis-swarm-rca-triage -->`), appends it to the job step summary, uses a bounded `fetch_depth` (default 50, `0` for full history), and is fork-safe (`pull_request`, minimal permissions). See `CI_TRIAGE_GUIDE.md`.
- **Counterfactual Revert Proof.** After bisect proves the first-bad commit, the same disposable worktree reverts that commit on the bad ref and re-runs the test: `proven_fix`, `still_failing`, or `conflict`. Merge commits are reverted with `-m 1` and their changed files are listed against the first parent.
- **Flaky-Test Repeat-Gate (`--flaky-retries N`).** Mixed pass/fail results on the bad ref stop the bisect and badge the PR comment `FLAKY_TEST`.
- **Injected Regression Tests (`--overlay-paths`).** Copies the current failing test files into older worktrees so tests added after the bug still bisect to the real breaking commit.
- **Unbuildable commit skipping (`--skip-exit-codes`, default 125)** and **per-commit setup hook (`--setup-cmd`)** for broken or dependency-changing commits.
- **Shallow-clone and range guards.** Shallow checkouts report `SHALLOW_CLONE`; an explicit range larger than `--max-commits` reports `RANGE_EXCEEDS_MAX_COMMITS` instead of silently dropping commits.
- **Lockfile Dependency-Drift Probe.** Read-only `cli.py rca probe-deps` and MCP tool `rca_run_dependency_probe` list dependency and lockfile changes. For `pyproject.toml`, only dependency sections and keys count; version, `requires-python`, license, and lint metadata bumps are ignored. PR comments show at most 5 drift bullets, followed by "… and N more".
- **Cross-Incident Failure Memory (`rca_memory.py`).** Records incidents with normalized failure signatures in local JSON and Obsidian notes with `[[wiki-links]]`, so recurring failures surface previously proven root causes. Optional local Ollama embeddings blend with lexical matching. MCP tools: `rca_search_incidents`, `rca_record_incident` (17 MCP tools total).
- **Installable package.** `pyproject.toml` installs the `hypothesis-swarm` command with `pip install .` or `pipx install .`.
- **Real-world benchmark.** On pallets/click issue #2939, bisect proved merge commit `262bdf02288d` across 38 mainline commits in 7 bisect steps, and the `-m 1` revert restored PASS. See `BENCHMARK_OSS.md`.
- **Verification:** 159/159 unit tests pass with `-W error` on Python 3.9 through 3.13.

## v2.0 (Pro Bundle)

- **Closed-Loop Telemetry Adapter (`telemetry.py`).** Experiment nodes get a metric, threshold, and read-only JSON / CSV / SQLite source; runs record grounded measurement evidence and update confidence through the runtime rules.
- **Local MCP server (`mcp_server.py`).** Stdio JSON-RPC 2.0 server for Cursor, Claude Code, and other MCP clients, with ready-to-edit configs in `mcp-configs/`.
- **Root-Cause Investigator (`rca.py`, `rca_probes.py`).** Competing root-cause hypotheses tested with read-only Git, log, stack-trace, and config-diff probes, plus a deterministic `git worktree` bisect that proves the first-bad commit in a disposable worktree, including silent logic bugs.
- **Verification:** 94 unit tests.

## v1.0

- **Core Kit and Pro Bundle.** Five-agent hypothesis loop (Proposer, Critic, Evidence Scout, Synthesizer, Prioritizer) over a local graph stored as JSON and Obsidian Markdown with YAML frontmatter and `[[wiki-links]]`.
- Runtime-enforced status rules, provenance grounding warnings, traceable confidence trails, and anti-thrash controls.
- Offline rule engine or local Ollama; optional schedulers for macOS launchd and cron.
- Domain packs: Personal Workflow in Core; Indie SaaS, Etsy, Local SEO, and Newsletter growth added in Pro.

# Changelog

All notable changes to Local-First Hypothesis Swarm. Pure Python standard library, Python 3.9+.

**Quick-start smoke test:** `pip install . && hypothesis-swarm rca ci-demo`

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

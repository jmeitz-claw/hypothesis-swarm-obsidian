# Local-First Hypothesis Swarm

**Hypothesis Swarm tests ideas on your own computer and saves ranked results, with confidence scores and evidence, as notes you can open in Obsidian.**

**[Get Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**: Core Kit v1.0 for $19, or Pro Bundle v2.4 for $49. This GitHub repository contains documentation, sample output, and the source of the free Lite edition in [lite/](lite/); the Core Kit and Pro Bundle engines are in the paid download.

The Pro Bundle also checks AI-authored pull requests and finds the commit responsible for a failing test.

Python 3.9 or newer. Uses only the Python standard library.

## Free version

Hypothesis Swarm Lite is a free, MIT-licensed edition. Install it from [PyPI](https://pypi.org/project/hypothesis-swarm/):

```bash
pip install hypothesis-swarm
hypothesis-swarm demo
```

Its source is in the [lite/](lite/) folder of this repository. The current version is Lite 2.4.1, a robustness and performance patch that adds `harvest --json`; see the [Lite README](lite/README.md).

## Quick start

Unzip either Core Kit v1.0 or Pro Bundle v2.4 and open a terminal in the extracted folder. Requires Python 3.9 or newer.

```bash
python3 cli.py --root runs/personal seed --seed domain_packs/05_personal_workflow/seed.json --notes domain_packs/05_personal_workflow/notes
python3 cli.py --root runs/personal run --cycles 1 --embed-backend tfidf
python3 cli.py --root runs/personal harvest --print
```

Writes runs/personal/data/harvest.md and harvest.json. Works offline in Core Kit v1.0 and Pro Bundle v2.4.

![Deterministic git worktree bisect demo](assets/v2-bisect-demo.gif)

## Benchmark at a glance

In the Pro benchmark on pallets/click, the Proof Gate passed 6/6 clean pull requests and blocked 15/15 planted reward-hacking or failure pull requests. Those planted cases are not a measure of naturally occurring failures. See [BENCHMARK_V2_3_OSS.md](BENCHMARK_V2_3_OSS.md).

## Core Kit vs. Pro Bundle

| | Core Kit ($19, v1.0) | Pro Bundle ($49, v2.4) |
|---|---|---|
| Swarm engine (Python source, all five role prompts) | Yes | Yes |
| QUICKSTART.md and full README | Yes | Yes |
| Single-buyer license | Yes | Yes |
| Obsidian starter vault (HOME dashboard + note template) | Yes | Yes |
| Schedulers (macOS launchd template + installer, cron example) | Yes | Yes |
| Unit test suite | Yes | Yes |
| Domain pack: 05 Personal Workflow (Deep-Work & Focus Blocks) | Yes | Yes |
| Domain pack: 01 Indie Product, Positioning & Pricing Validation | No | Yes |
| Domain pack: 02 Digital Product & Etsy Listing Optimization | No | Yes |
| Domain pack: 03 Local Service Business SEO & Lead Conversion | No | Yes |
| Domain pack: 04 Newsletter & Content Distribution Growth | No | Yes |
| v2.0 telemetry adapter, MCP server, and root-cause investigator | No | Yes |
| v2.1 GitHub Actions CI Auto-Triager and workflow template | No | Yes |
| v2.1 revert proof, flaky gate, dependency-drift probe, incident memory, `pyproject.toml` | No | Yes |
| v2.1 pallets/click #2939 benchmark walkthrough | No | Yes |
| v2.2 locked proof criteria, Obsidian note preservation, read-only vault import, stalled-lead reporting | No | Yes |
| v2.3 Pre-Committed Executable Proof Gate | No | Yes |
| v2.4 comparison of your proof line with the swarm's suggested test | No | Yes |
| Domain packs included | 1 | 5 |

Core Kit remains at v1.0.

**[Get Core Kit ($19) or Pro Bundle ($49) on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

## What's new in v2.4: your own proof line, shown beside the swarm's suggested test

Write your own "what would count as proof" line in a hypothesis note (`data/nodes/H-XXXX.md`) before or between cycles. The loop reads it at the start of the next cycle and keeps it on the hypothesis. It is **not** locked and does not change status rules; the swarm still proposes its own suggested next test.

Supported places to write it:

- A line in the note body: `Proof: ...`, `What would count as proof: ...`, `Proof criterion: ...` (a leading `- ` or `**bold**` label is fine). You can put it under the generated `## Proof Criteria` section or anywhere else in the note.
- A section: `## Proof` or `## What would count as proof`, with the line underneath.
- A YAML frontmatter property: `proof: "..."`, `proof_criterion: "..."`, or `user_proof: "..."`.

If the line you wrote is not already visible after the cycle, the note shows it under `## User proof` (with a hidden `<!-- user-proof -->` marker). Edit that text to change the line, or delete that section to remove it. If both a body line and a frontmatter property exist, the body line wins.

The harvest note and `harvest.json` then show, at the top of that hypothesis entry, **User proof**, **Swarm suggested test**, and **Proof alignment**: `aligned`, `DIFFERS`, or `USER ONLY` (you wrote a line but the swarm has no test of its own yet), with a short reason. Any `differs` / `user_only` entries are also listed in a **Proof mismatches** section at the top of the harvest. A v2.2 `proof_criteria` value counts as your proof line for this comparison when no separate proof line is written. The alignment check is a deterministic word-overlap heuristic (it also flags numbers that appear in your proof but not in the swarm's test), not a judgment of meaning. Hypotheses without a proof line produce the same harvest as before.

With a local LLM backend, the proposer, critic, and synthesizer receive your proof line as context and are told to still propose their own independent next test. The offline rule engine builds its suggested test from the hypothesis itself, so it never copies your line.

## Previous release: v2.3: Pre-Committed Executable Proof Gate

Lock the proof criteria, the executable test commands, and the protected test files **before** an AI agent changes code, then verify every pull request for reward hacking and test gaming.

- **Pre-committed proof lock.** `hypothesis-swarm proof-lock` (MCP tool `lock_proof_criteria`) seals a hypothesis's `proof_criteria`, executable verification commands (expected exit code, optional stdout/stderr regex, timeout), `protected_test_files` (SHA-256 plus a Python AST per-test-function assertion inventory), and `protected_paths` globs into a tamper-evident `proof-lock.json` sealed with a canonical `lock_sha256` digest.
- **Anti-reward-hacking audit.** `hypothesis-swarm proof-verify` (MCP tool `verify_proof_gate`) checks lock integrity (`PG001`), protected test files and path globs (`PG002`-`PG003`), deleted tests (`PG004`), reduced assertions (`PG005`), trivial or tautological assertions such as `assert True` (`PG006`), newly added skips or xfails (`PG007`), broad exception swallowing (`PG008`), widened mocks in pre-existing tests (`PG009`), loosened numeric tolerances (`PG010`), failed or timed-out proof commands (`PG011`), and non-Python diff skips (`PG012`). Exit codes: `0` pass, `1` gate blocked, `2` config or input error.
- **CI outputs.** JSON report, one idempotent PR comment (marker `<!-- hypothesis-swarm-proof-gate -->`), valid SARIF 2.1.0, and the job step summary. Fork-safe workflow: [`ci-templates/proof-gate.yml`](ci-templates/proof-gate.yml).
- **21 MCP tools:** the 19 tools from v2.2 plus `lock_proof_criteria` and `verify_proof_gate`.
- **Real-world benchmark on pallets/click:** 6/6 clean PRs produced 0 false positives, and 15/15 planted reward-hacking or failure PRs were blocked (1.0000 precision, 1.0000 recall, 1.0000 F1, 317.5 ms mean latency including real `pytest` runs). All 14 syntactically valid test-gaming PRs still passed `pytest` with exit 0. See [`BENCHMARK_V2_3_OSS.md`](BENCHMARK_V2_3_OSS.md).
- **Verified:** 205/205 unit and adversarial tests pass with `-W error` on Python 3.13.5 and 3.9.25 (Linux) and on macOS Python 3.9.6. Package version `2.3.0`. See [`CHANGELOG.md`](CHANGELOG.md).

## Previous release: v2.2

- **User-locked proof criteria (pre-commitment).** Hypothesis nodes gain optional `proof_criteria`, `proof_criteria_locked`, and `review_by` (ISO `YYYY-MM-DD`). Set them in seed JSON, with `python3 cli.py set-proof H-0002 --proof-criteria "..." --review-by 2027-01-15`, with the MCP tool `set_proof_criteria`, or by writing `## Proof Criteria` in the Obsidian note before the next cycle. A criterion you supply is locked by default.
- **Agents cannot move the goalposts.** Agent outputs that try to change `proof_criteria`, `proof_criteria_locked`, or `review_by` are stripped and recorded in `proof_criteria_audit`. A hypothesis with a locked criterion cannot become `supported` unless grounded supporting evidence addresses that criterion. The Proposer, Critic, Synthesizer, and Prioritizer prompts state the same rule.
- **Your Obsidian edits survive re-export.** Custom YAML frontmatter properties and user-written content (`## My Notes`, `<!-- user-notes:start -->` ... `<!-- user-notes:end -->`, other non-generated sections, and trailing text) are kept when node mirrors are rewritten on later cycles.
- **Read-only vault import.** `python3 cli.py ingest-notes <folder>` (alias `import-vault`) and the MCP tool `ingest_notes` import existing Markdown notes as provenance-backed evidence (path, `[[wikilinks]]`, headings, summary, mtime, sha256). Source notes are never modified, and re-runs skip unchanged notes.
- **Stalled-lead reporting.** Markdown and JSON harvests show the proof-criteria badge (locked / unlocked / none), `review_by` status (overdue / due / upcoming), and `stalled` / `insufficient_evidence` flags with a reason and the `missing_artifact` that would unlock the hypothesis.
- **19 MCP tools:** the 17 tools from v2.1 plus `set_proof_criteria` and `ingest_notes`.
- **Verified:** 192/192 unit tests pass with `-W error` on Python 3.13.5 and 3.9.25 (Linux) and on macOS Python 3.9.6. Package version `2.2.0`. See [`CHANGELOG.md`](CHANGELOG.md).

Sample v2.2 output (Personal Workflow starter pack, after locking a proof criterion on H-0002 and running a second cycle):

```
## 1. H-0002 (supported, confidence 0.73)
...
- **Proof criteria** [locked]: Two logged weeks where morning pre-meeting blocks finish the planned deep-work task on more days than post-standup blocks
  - Gate: passed. locked proof criteria addressed by grounded supporting evidence EV-0004
- **Review by:** 2027-01-15 (upcoming)
...
## Stalled or insufficient evidence

- H-0006 [insufficient_evidence]: no evidence attached
  - Needed: Evidence answering linked gap G-0003: Does batching notifications until the end of an afternoon block improve afternoon completion?
- H-0001 [stalled, insufficient_evidence]: no grounded supporting evidence; no new evidence for 1 cycle(s)
  - Needed: Evidence answering linked gap G-0004: Does the effect for H-0001 hold when task type and weekday are held constant?
```

- [`examples/sample-v2.2-harvest.md`](examples/sample-v2.2-harvest.md): the full harvest with proof-criteria badges, review dates, and the stalled section.
- [`examples/sample-v2.2-hypothesis-node.md`](examples/sample-v2.2-hypothesis-node.md): an Obsidian hypothesis node with `proof_criteria`, `proof_criteria_locked`, and `review_by` in frontmatter and a `## Proof Criteria (Locked)` section.

## Previous release: v2.1

- **Stack #4: GitHub Actions CI Auto-Triager.** When tests fail on a pull request, the triager runs the Root-Cause Investigator and the deterministic `git worktree` bisect, then upserts one PR comment with the proven first-bad commit. Later runs update that same comment (marked `<!-- hypothesis-swarm-rca-triage -->`) instead of adding new ones. The same Markdown is appended to `GITHUB_STEP_SUMMARY`, `SWARM_DIR` points at wherever you vendored the kit (default `.tools/hypothesis-swarm`), and the workflow fetches a bounded history (`fetch_depth` input, default `50`; set `0` for full history). A shallow clone that lacks the good ref reports `SHALLOW_CLONE` with fetch-depth guidance instead of guessing. Workflow: [`ci-templates/hypothesis-swarm-rca.yml`](ci-templates/hypothesis-swarm-rca.yml). Sample comment: [`examples/sample-ci-pr-comment.md`](examples/sample-ci-pr-comment.md). Setup: [`CI_TRIAGE_GUIDE.md`](CI_TRIAGE_GUIDE.md).
- **Counterfactual Revert Proof.** After bisect proves the first-bad commit, the same disposable worktree reverts that commit on the bad ref and re-runs the test, reporting `proven_fix`, `still_failing` (a second interacting regression), or `conflict`. Merge commits are reverted with `-m 1`, and their changed files are listed against the first parent.
- **Flaky-Test Repeat-Gate (`--flaky-retries N`).** Re-runs the test on the bad ref before bisecting. Mixed pass/fail results stop the bisect and badge the PR comment `FLAKY_TEST`, so no commit is blamed for a flaky test.
- **Injected Regression Tests (`--overlay-paths`).** Copies the current failing test file(s) into each older worktree, so a regression test added after the bug still bisects to the commit that introduced it.
- **Unbuildable commit skipping and setup hook.** Commits that exit with a skip code (default `125`) are skipped; if a skipped commit sits on the good/bad boundary the result is `ambiguous_range` with candidates listed. `--setup-cmd` can re-sync dependencies or build inside each disposable worktree.
- **Shallow-clone and range guards.** An explicit `good_ref..bad_ref` range larger than `--max-commits` reports `RANGE_EXCEEDS_MAX_COMMITS` instead of silently dropping commits.
- **Lockfile Dependency-Drift Probe.** Read-only `rca probe-deps` lists exact `+`/`-` dependency changes in `requirements*.txt`, `pyproject.toml`, `package-lock.json`, `uv.lock`, `Cargo.lock`, `go.sum`, and similar files. For `pyproject.toml`, only dependency sections and keys count, so routine `version`, `requires-python`, license, and lint metadata bumps are ignored. PR comments show at most 5 drift bullets.
- **Cross-Incident Failure Memory.** Records incidents with normalized failure signatures in local JSON and Obsidian notes with `[[wiki-links]]`, so a recurring failure surfaces previously proven root causes. Matching is lexical by default; optional local Ollama embeddings can be blended in, with lexical fallback.
- **17 MCP tools** in the local MCP server, including `rca_run_dependency_probe`, `rca_search_incidents`, and `rca_record_incident`.
- **Installable.** `pyproject.toml` (pure standard library, no dependencies) installs the `hypothesis-swarm` command with `pip install .` or `pipx install .`. Quick smoke test: `pip install . && hypothesis-swarm rca ci-demo`. See [`CHANGELOG.md`](CHANGELOG.md).
- **Verified:** 159/159 unit tests pass with `-W error` on Python 3.9 through 3.13. Pure Python standard library, zero external dependencies.

## Real-world open-source proof: pallets/click #2939

![pallets/click #2939 benchmark proof card](assets/click-2939-benchmark-card.png)

On the real historical regression in [pallets/click issue #2939](https://github.com/pallets/click/issues/2939), the CI triager bisected **38 mainline commits** in **7 bisect steps** (~2.3s) and proved first-bad merge commit `262bdf02288d` ("Raise an exception on end of input in CliRunner (#2934)"). The two-sided revert proof reverted that merge commit with `-m 1` on the bad ref and restored PASS (exit 0). The changed files are `CHANGES.rst`, `src/click/testing.py`, `tests/test_chain.py`, `tests/test_termui.py`, and `tests/test_utils.py`. 0 provenance warnings, and the target repository was left unchanged.

- Walkthrough: [`examples/benchmark-pallets-click-2939.md`](examples/benchmark-pallets-click-2939.md)
- Verified PR comment: [`examples/sample-click-2939-pr-comment.md`](examples/sample-click-2939-pr-comment.md)

## Previous release: v2.0

- **Local MCP server.** A standard-library MCP server (`swarm_mcp.py`, stdio JSON-RPC 2.0) exposed 14 tools so Cursor, Claude Code, and other MCP clients can read and extend the hypothesis graph and run investigations.
- **Closed-Loop Telemetry Adapter.** Experiment nodes get a small contract (metric, threshold, read-only JSON / CSV / SQLite source). Runs record grounded measurement evidence, update the experiment, and move confidence through the runtime rules.
- **Autonomous Root-Cause Investigator.** Competing root-cause hypotheses are tested against read-only Git, log, stack-trace, and config-diff probes.
- **Deterministic `git worktree` bisect.** Runs your failing test on commits checked out in a disposable detached worktree and proves the first-bad commit, including silent logic bugs whose traceback only names the test file. The worktree is removed afterwards and the target repository is left unchanged.

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
        N[Obsidian notes and gaps]
        T[Telemetry: JSON / CSV / SQLite]
        R[Git repo, logs, configs, failing test]
    end

    subgraph Engine[Hypothesis Swarm belief engine]
        C[5-agent cycle: Proposer, Critic, Evidence Scout, Synthesizer, Prioritizer]
        G[(Graph: JSON + Markdown wiki-links)]
        S[Runtime status rules and provenance grounding]
    end

    subgraph V2[v2.0 to v2.2 stacks]
        TA[Closed-Loop Telemetry Adapter]
        MCP[Local MCP server: 19 tools over stdio]
        RCA[Root-Cause Investigator]
        B[git worktree bisect in disposable worktree]
        CI[GitHub Actions CI Auto-Triager]
    end

    subgraph Clients
        O[Obsidian vault]
        A[Cursor / Claude Code agents]
    end

    N --> C --> G --> S
    T --> TA --> G
    R --> RCA --> G
    RCA --> B --> RCA
    CI --> RCA
    CI --> PC[Single upserted PR comment and step summary]
    A <--> MCP <--> G
    MCP --> RCA
    MCP --> TA
    G --> O
    G --> H[Ranked harvest and root-cause brief]
```

## What it does

Local-First Hypothesis Swarm turns your own notes and open questions into ranked, testable hypotheses. Each cycle picks a target and runs five agent roles:

| Role | Job in the cycle |
|---|---|
| **Proposer** | Drafts new candidate hypotheses from your notes, open gaps, and the seed bank. |
| **Critic** | Challenges each candidate: weak assumptions, vague predictions, untestable claims. |
| **Evidence Scout** | Searches your notes (and an optional, off-by-default external search hook) for passages that support or contradict each hypothesis. |
| **Synthesizer** | Weighs the evidence and critiques, updates the confidence score, and logs the reason for every change. |
| **Prioritizer** | Scores hypotheses on novelty, information gain, feasibility, and relevance, then ranks the leads for human review. |

Results are written as plain Markdown and JSON that open directly in Obsidian.

## Key features

- **Obsidian-native output.** Every hypothesis, gap, evidence item, and experiment is a Markdown file with YAML frontmatter and `[[wiki-links]]`, so the graph view, backlinks, and search all work out of the box.
- **Runtime-enforced status rules.** Status thresholds (supported, weakened, open, blocked) are applied in code, so a model cannot mislabel a hypothesis.
- **Provenance grounding warnings.** Evidence summaries that add claims not found in their source excerpt are flagged in the harvest.
- **Traceable confidence trails.** Confidence is a tracked belief score (0.05 to 0.95), not a probability. Every change records its cycle, previous and new value, reason, and the evidence and critique IDs behind it.
- **Anti-thrash controls.** Novelty checks, cooldowns, and semantic diversity keep the loop from circling the same idea.
- **Offline or local Ollama.** Runs fully offline with a built-in rule engine, or with a local Ollama model such as `qwen2.5-coder:14b`. No subscriptions, no API keys, no per-token costs.
- **Zero dependencies.** Python 3.9+ standard library only. No pip installs.
- **Autonomous scheduling (Core Kit and Pro Bundle).** Optional macOS launchd and cron templates run cycles on a timer.
- **CI-ready (Pro Bundle, v2.1).** Drop-in GitHub Actions workflow that triages failing pull requests and keeps exactly one root-cause comment per PR.
- **Agent-ready (Pro Bundle, v2.0).** MCP tools for Cursor and Claude Code, with test execution and bisect disabled until you start the server with `--allow-test-probes`.

## Developer quickstart (Pro Bundle v2.4)

From the unzipped Pro Bundle folder:

```bash
# 1. Silent-bug demo: proves the breaking commit even though the traceback only names the test file
python3 cli.py --root rca_demo_silent rca demo --mode silent-bug
```

To connect Cursor or Claude Code, use a config from `mcp-configs/`. Replace `/absolute/path/to/hypothesis-swarm` with the unzipped folder.

| Config | Purpose |
|---|---|
| [`mcp-configs/cursor-mcp-readonly.json`](mcp-configs/cursor-mcp-readonly.json) | Cursor (`~/.cursor/mcp.json`): read-only Git, log, and config probes. |
| [`mcp-configs/cursor-mcp-bisect.json`](mcp-configs/cursor-mcp-bisect.json) | Cursor: adds `--allow-test-probes` so the agent can run your test command and the deterministic bisect. |
| [`mcp-configs/claude-code-mcp.json`](mcp-configs/claude-code-mcp.json) | Claude Code project `.mcp.json`, read-only by default. |

```bash
# 2. First live investigation from the terminal (or ask your agent to call the rca_* tools)
python3 cli.py --root investigations/current rca start --auto \
  --symptom "Orders are priced far below the expected total since the last deploy" \
  --repo /absolute/path/to/your/repo \
  --test-cmd "python3 -m unittest" --allow-commands
python3 cli.py --root investigations/current rca brief
```

## Sample root-cause brief (v2.0 silent-bug demo)

The demo repository has a discount calculation that silently treats a percentage as a fraction. No exception is raised, and the failing assertion lives in `test_pricing.py`, so the traceback never names `pricing.py`.

```
## Deterministic Bisect Proof
Status: proven
First-bad commit: 3a58bb60d0 ('Simplify discount calculation in line_total'), changed files: pricing.py
Parent f641f9af56 passed (exit 0); commit 3a58bb60d0 failed (exit 1).
Cleanup: temp worktree removed = True; target repo unchanged = True.

## Leading root cause
H-0002 (confidence 0.79, status supported) - commit 3a58bb60d0

## Ruled-out hypotheses
H-0001 (weakened, confidence 0.24) - initial commit
H-0003 (weakened, confidence 0.24) - docs-only commit
H-0004 (weakened, confidence 0.26) - configuration or environment change

Provenance warnings: 0
```

Full brief: [`examples/sample-rca-brief-silent-bug.md`](examples/sample-rca-brief-silent-bug.md) and [`examples/sample-rca-brief-silent-bug.json`](examples/sample-rca-brief-silent-bug.json).

Verified: 192/192 unit tests pass with `-W error` on Python 3.9 through 3.13.

## Sample CI triage PR comment (v2.1)

`python3 cli.py rca ci-demo` runs the silent-bug fixture through the CI Auto-Triager and writes this comment. The workflow posts it once per pull request and updates it on later runs.

```markdown
<!-- hypothesis-swarm-rca-triage -->

## Hypothesis Swarm CI triage (PR #42)

**Status:** `PROVEN`
```

Full comment: [`examples/sample-ci-pr-comment.md`](examples/sample-ci-pr-comment.md). To add the triager to your repository, copy [`ci-templates/hypothesis-swarm-rca.yml`](ci-templates/hypothesis-swarm-rca.yml) to `.github/workflows/` and follow [`CI_TRIAGE_GUIDE.md`](CI_TRIAGE_GUIDE.md).

## Sample output

One offline cycle of the Personal Workflow starter pack (Deep-Work & Focus-Block Scheduling):

[![Sample harvest preview in Obsidian](assets/gumroad-harvest-preview.png)](https://meitzcraft7.gumroad.com/l/zsbrgn)

```
# Hypothesis Swarm harvest: Personal Deep-Work & Focus-Block Scheduling Optimization

## 1. H-0003 (supported, confidence 0.74)
Splitting afternoon deep work into two 45-minute blocks separated by a 10-minute
buffer completes more planned work than one 90-minute afternoon block on
meeting-heavy days.
- Trail: prior 0.50; c1 0.50->0.74 [EV-0006, EV-0007, C-0003]
- Evidence: 2 supporting, 0 contradicting, 0 mixed

## 2. H-0002 (supported, confidence 0.73)
Scheduling a 90-minute deep-work block in the morning, before the first calendar
meeting, raises completion of the planned deep-work task compared with starting
the block after standup.

## 3. H-0001 (weakened, confidence 0.40)
A single deep-work block longer than 120 minutes raises context-switch cost in
the following hour even when the main task gets finished.
```

Full sample files from that run:

- [`examples/sample-harvest.md`](examples/sample-harvest.md): the ranked harvest report, with confidence trails, evidence excerpts, key assumptions, and suggested next tests.
- [`examples/sample-harvest.json`](examples/sample-harvest.json): the same harvest as structured JSON.
- [`examples/sample-hypothesis-node.md`](examples/sample-hypothesis-node.md): one Obsidian hypothesis node with YAML frontmatter and `[[wiki-links]]`.

## Who it's for

- Developers using Cursor, Claude Code, or other MCP clients who want root causes proven with evidence.
- Obsidian users and researchers who want a private, traceable research loop.
- Indie founders validating positioning, pricing, and onboarding ideas.
- Etsy and digital-product sellers testing listings, bundles, and prices.
- Local service businesses and the marketers who work with them.
- Newsletter writers and content creators growing an audience.

## System requirements

- Python 3.9 or newer (macOS, Linux, or Windows).
- Git, for the v2.0 root-cause probes and bisect.
- Optional: GitHub Actions, for the v2.1 CI Auto-Triager.
- Optional: Ollama with a local model (default `qwen2.5-coder:14b`; about 16 GB of free memory recommended).
- Optional: Obsidian, to browse the graph.
- Optional: an MCP client such as Cursor or Claude Code.
- No internet connection, API keys, or pip packages required for offline mode.

## FAQ

**Do I need an AI subscription?**
No. Offline mode uses a built-in rule engine. For stronger reasoning you can point it at a local Ollama model at no extra cost.

**Does my data leave my computer?**
Not in offline mode or with local Ollama. The MCP server communicates with your editor over local stdio. The optional external search hook is off by default.

**Does the root-cause investigator modify my repository?**
No. Git, log, and config probes are read-only. The bisect uses a disposable `git worktree` that is removed afterwards, and the demo reports that the target repository is unchanged. Test and bisect probes only run when you opt in.

**Do I need to know Python?**
No. You run a few commands from the included quickstart guides. The source is included if you want to modify it.

**Is confidence a probability?**
No. It is a tracked belief score from 0.05 to 0.95 that moves with evidence and critiques, and every change is logged.

**Can I use the output commercially?**
Yes. You own the hypotheses and harvests you create, including for client work. You may not resell or redistribute the kit itself.

**Where is the source code?**
The free Lite edition's source is in [lite/](lite/). The Core Kit and Pro Bundle source, prompts, and domain packs ship in the Gumroad download.

## Get the kit

**[Local-First Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

## Related tools

| Tool | What it does |
| --- | --- |
| [PerfBisect](https://github.com/jmeitz-claw/perf-bisect) | Find the commit that made code slower. [Store page](https://meitzcraft7.gumroad.com/l/twbzdv). |
| [EvalDiff](https://github.com/jmeitz-claw/eval-diff) | Compare agent behavior before and after a model or prompt change. [Store page](https://meitzcraft7.gumroad.com/l/sazloi). |
| [MergeLease](https://github.com/jmeitz-claw/merge-lease) | Coordinate parallel coding agents across Git worktrees. [Store page](https://meitzcraft7.gumroad.com/l/kzzui). |

<details>
<summary>More tools from the same developer</summary>

- [Agent CI Suite v2](https://github.com/jmeitz-claw/agent-ci): Run MCP tool, replay, and loop checks together on each pull request. [Store page](https://meitzcraft7.gumroad.com/l/fbftpk).
- [MCPLock](https://github.com/jmeitz-claw/mcp-lock): Detect changed or suspicious tools used by AI agents. [Store page](https://meitzcraft7.gumroad.com/l/mjtrsw).
- [LoopLedger](https://github.com/jmeitz-claw/loop-ledger): Find repeated work and wasted tokens in agent runs. [Store page](https://meitzcraft7.gumroad.com/l/kjlksu).
- [TraceReplay](https://github.com/jmeitz-claw/trace-replay): Replay recorded agent runs offline and compare behavior. [Store page](https://meitzcraft7.gumroad.com/l/pqxldu).
- [SpliceLab](https://github.com/jmeitz-claw/splice-lab): Merge model weights, layers, and LoRA adapters offline. [Store page](https://meitzcraft7.gumroad.com/l/sxjmqq).
- [ToolGate](https://github.com/jmeitz-claw/tool-gate): Enforce permissions, spending limits, and secret redaction during tool calls. [Store page](https://meitzcraft7.gumroad.com/l/dgshdi).
- [ContextShield](https://github.com/jmeitz-claw/context-shield): Remove hidden instructions and secrets from text before an agent reads it. [Store page](https://meitzcraft7.gumroad.com/l/ykcrdj).

</details>

## License

The free Lite edition in [lite/](lite/) is MIT licensed; see [lite/LICENSE](lite/LICENSE). The Core Kit and Pro Bundle are proprietary. Buyers receive a single-buyer license under the LICENSE.txt included in the download. You may use the hypotheses and reports you create commercially, but you may not resell or redistribute the kit.

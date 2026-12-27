# Local-First Hypothesis Swarm

**A 5-agent hypothesis research loop for Obsidian and local Ollama, now with a local MCP server for Cursor and Claude Code and a root-cause investigator that proves which commit broke your build. Pure Python standard library, zero API bills, and a traceable evidence trail behind every claim.**

[![Get it on Gumroad](https://img.shields.io/badge/Get%20the%20kit-Gumroad-ff90e8)](https://meitzcraft7.gumroad.com/l/zsbrgn)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B%20stdlib-3776ab)
![Local-first](https://img.shields.io/badge/Local--first-offline%20or%20Ollama-2ea44f)
![Obsidian](https://img.shields.io/badge/Obsidian-Markdown%20%2B%20wiki--links-7c3aed)
![MCP](https://img.shields.io/badge/MCP-Cursor%20%7C%20Claude%20Code-111111)

[![Local-First Hypothesis Swarm cover](assets/gumroad-cover.png)](https://meitzcraft7.gumroad.com/l/zsbrgn)

> **Get the kit:** [Local-First Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn). Core Kit $39, Pro Bundle $79.
>
> This repository is a public showcase. It contains the overview, visuals, MCP config templates, and real sample output. The engine source code, role prompts, and domain packs are included in the paid download.

## What's new in v2.0

- **Local MCP server.** A standard-library MCP server (`swarm_mcp.py`, stdio JSON-RPC 2.0) exposes 14 tools so Cursor, Claude Code, and other MCP clients can read and extend the hypothesis graph and run investigations.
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

    subgraph V2[v2.0 stacks]
        TA[Closed-Loop Telemetry Adapter]
        MCP[Local MCP server: 14 tools over stdio]
        RCA[Root-Cause Investigator]
        B[git worktree bisect in disposable worktree]
    end

    subgraph Clients
        O[Obsidian vault]
        A[Cursor / Claude Code agents]
    end

    N --> C --> G --> S
    T --> TA --> G
    R --> RCA --> G
    RCA --> B --> RCA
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
- **Autonomous scheduling.** Optional macOS launchd and cron templates run cycles on a timer.
- **Agent-ready (v2.0).** MCP tools for Cursor and Claude Code, with test execution and bisect disabled until you start the server with `--allow-test-probes`.

## 60-second quickstart for developers (v2.0 Pro)

From the unzipped Pro Bundle folder:

```bash
# 1. Check the install: 94 tests, warnings treated as errors
python3 -W error -m unittest discover -s . -v

# 2. Silent-bug demo: proves the breaking commit even though the traceback only names the test file
python3 cli.py --root rca_demo_silent rca demo --mode silent-bug
```

```bash
# 3. Connect Cursor or Claude Code with a config from mcp-configs/
#    Replace /absolute/path/to/hypothesis-swarm with the unzipped folder.
```

| Config | Purpose |
|---|---|
| [`mcp-configs/cursor-mcp-readonly.json`](mcp-configs/cursor-mcp-readonly.json) | Cursor (`~/.cursor/mcp.json`): read-only Git, log, and config probes. |
| [`mcp-configs/cursor-mcp-bisect.json`](mcp-configs/cursor-mcp-bisect.json) | Cursor: adds `--allow-test-probes` so the agent can run your test command and the deterministic bisect. |
| [`mcp-configs/claude-code-mcp.json`](mcp-configs/claude-code-mcp.json) | Claude Code project `.mcp.json`, read-only by default. |

```bash
# 4. First live investigation from the terminal (or ask your agent to call the rca_* tools)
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

Verified: 94 unit tests pass with `-W error` on Python 3.9 through 3.13.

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

## Core Kit vs. Pro Bundle

| | Core Kit ($39) | Pro Bundle ($79) |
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
| Domain packs included | 1 | 5 |

**[Get Core Kit ($39) or Pro Bundle ($79) on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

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

**Why isn't the source code in this repository?**
This repo is a showcase of the product and its output. The full source, prompts, and domain packs ship in the Gumroad download.

## Get the kit

**[Local-First Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

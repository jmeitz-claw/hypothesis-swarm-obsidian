# Local-First Hypothesis Swarm

**A 5-agent hypothesis research loop for Obsidian and local Ollama. Pure Python standard library, zero API bills, and a traceable confidence trail behind every claim.**

[![Get it on Gumroad](https://img.shields.io/badge/Get%20the%20kit-Gumroad-ff90e8)](https://meitzcraft7.gumroad.com/l/zsbrgn)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B%20stdlib-3776ab)
![Local-first](https://img.shields.io/badge/Local--first-offline%20or%20Ollama-2ea44f)
![Obsidian](https://img.shields.io/badge/Obsidian-Markdown%20%2B%20wiki--links-7c3aed)

[![Local-First Hypothesis Swarm cover](assets/gumroad-cover.png)](https://meitzcraft7.gumroad.com/l/zsbrgn)

> **Get the kit:** [Local-First Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn). Core Kit $39, Pro Bundle $79.
>
> This repository is a public showcase. It contains the overview, visuals, and real sample output. The engine source code, role prompts, and domain packs are included in the paid download.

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
| Domain packs included | 1 | 5 |

**[Get Core Kit ($39) or Pro Bundle ($79) on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

## Who it's for

- Obsidian users and researchers who want a private, traceable research loop.
- Indie founders validating positioning, pricing, and onboarding ideas.
- Etsy and digital-product sellers testing listings, bundles, and prices.
- Local service businesses and the marketers who work with them.
- Newsletter writers and content creators growing an audience.

## System requirements

- Python 3.9 or newer (macOS, Linux, or Windows).
- Optional: Ollama with a local model (default `qwen2.5-coder:14b`; about 16 GB of free memory recommended).
- Optional: Obsidian, to browse the graph.
- No internet connection, API keys, or pip packages required for offline mode.

## FAQ

**Do I need an AI subscription?**
No. Offline mode uses a built-in rule engine. For stronger reasoning you can point it at a local Ollama model at no extra cost.

**Does my data leave my computer?**
Not in offline mode or with local Ollama. The optional external search hook is off by default.

**Do I need to know Python?**
No. You run a few commands from QUICKSTART.md. The source is included if you want to modify it.

**Is confidence a probability?**
No. It is a tracked belief score from 0.05 to 0.95 that moves with evidence and critiques, and every change is logged.

**Can I use the output commercially?**
Yes. You own the hypotheses and harvests you create, including for client work. You may not resell or redistribute the kit itself.

**Why isn't the source code in this repository?**
This repo is a showcase of the product and its output. The full source, prompts, and domain packs ship in the Gumroad download.

## Get the kit

**[Local-First Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn)**

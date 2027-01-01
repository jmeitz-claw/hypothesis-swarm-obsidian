# Hypothesis Swarm Lite

**Hypothesis Swarm tests ideas on your own computer and saves ranked results, with confidence scores and evidence, as notes you can open in Obsidian.**

This repository contains the source of the free, MIT-licensed **Hypothesis Swarm Lite** edition in [lite/](lite/).

Python 3.9 or newer. Uses only the Python standard library.

## Install and try it

Hypothesis Swarm Lite is available on [PyPI](https://pypi.org/project/hypothesis-swarm/).

```bash
pip install hypothesis-swarm
hypothesis-swarm demo
```

Or run it from this repository:

```bash
cd lite
python3 -m hypothesis_swarm_lite demo
```

The current version is Lite 2.4.1, a robustness and performance patch that adds `harvest --json`. See the [Lite README](lite/README.md) for all commands.

## Quick start

```bash
mkdir my-swarm && cd my-swarm
hypothesis-swarm seed
hypothesis-swarm inject-note --text "Does a morning focus block beat an afternoon one?"
hypothesis-swarm run --cycles 3
hypothesis-swarm harvest --print
```

## Sample output

One offline cycle of the bundled Personal Workflow example (Deep-Work & Focus-Block Scheduling):

![Sample harvest preview in Obsidian](assets/gumroad-harvest-preview.png)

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

## Paid editions

The paid Core Kit and Pro Bundle add features that are not in Lite, such as the MCP server, root-cause investigation, and more domain packs: [Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn).

## License

Hypothesis Swarm Lite is MIT licensed; see [lite/LICENSE](lite/LICENSE).

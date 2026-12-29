# Hypothesis Swarm Lite

A team of five offline agent roles that takes your notes and questions, proposes and tests hypotheses, tracks evidence and confidence, and writes a ranked Markdown and JSON report.

Free and MIT licensed. Runs locally on your computer with Python 3.9+ and no dependencies. No account, no telemetry.

## Quickstart

```bash
pip install hypothesis-swarm
hypothesis-swarm demo
mkdir my-swarm && cd my-swarm
hypothesis-swarm seed
hypothesis-swarm inject-note --text "Does a morning focus block beat an afternoon one?"
hypothesis-swarm run --cycles 3
hypothesis-swarm harvest --print
```

## What's included

- `hypothesis-swarm seed` starts from the bundled personal-workflow example or your own seed JSON and notes.
- `hypothesis-swarm run --cycles 3` runs the swarm offline (no API key needed).
- `hypothesis-swarm inject-note`, `ingest-notes FOLDER` and `import-vault FOLDER` add your own notes.
- `hypothesis-swarm harvest --print` writes and shows the ranked `harvest.md` and `harvest.json`.
- `hypothesis-swarm demo` seeds the example, runs 3 cycles and prints the harvest.

## Upgrade

The paid edition adds the MCP server, the telemetry adapter, root-cause investigation with git bisect, CI auto-triage, Proof Gate, incident memory and four more domain packs: [Hypothesis Swarm on Gumroad](https://meitzcraft7.gumroad.com/l/zsbrgn).

Source and docs: [https://github.com/jmeitz-claw/hypothesis-swarm-obsidian](https://github.com/jmeitz-claw/hypothesis-swarm-obsidian)

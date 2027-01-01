# Hypothesis Swarm Lite

A team of five offline agent roles that takes your notes and questions, proposes and tests hypotheses, tracks evidence and confidence, and writes a ranked Markdown and JSON report.

Free and MIT licensed. Runs locally on your computer with Python 3.9+ and no dependencies. No account, no telemetry.

## Quickstart

Hypothesis Swarm Lite is available on [PyPI](https://pypi.org/project/hypothesis-swarm/).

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

## Machine-readable harvest for agents and CI

`harvest --json` prints the ranked harvest as JSON on stdout (the same content as `data/harvest.json`):
ranked hypotheses with confidence, status, the full confidence trail and the evidence IDs behind each
change, evidence summaries with sources, provenance warnings, open gaps and stalled leads. Use it from
scripts, CI jobs, or coding agents (Claude Code, Cursor) that need to read results without parsing Markdown.

```bash
hypothesis-swarm --root ./my-runtime seed
hypothesis-swarm --root ./my-runtime harvest --json --limit 5
```

## v2.4.1 (robustness patch, 2026-12-29)

- Free edition: removed the pre-committed proof criteria setter and the proof-criteria gate (paid Proof Gate / `set-proof`). Lite ignores proof criteria in seeds, proposals and note edits, and stored criteria never change a hypothesis status or the harvest.


Clean errors instead of tracebacks for malformed seeds, configs and graph files; `--cycles` capped and `--interval` validated; broken symlinks and a runtime inside the vault no longer break vault import; user `.md` files in `data/nodes` kept; a runtime lock for concurrent runs; confidence updates cite all referenced evidence; non-UTF-8 notes and read-only folders handled; faster saves. New: `harvest --json`.

## Concurrent runs and the runtime lock

Writers on one runtime (CLI commands, and in Pro the MCP server) take a lock on `data/.lock`, so overlapping runs wait instead of overwriting each other. A command waits up to 120 seconds for the lock, then exits with a clean error. Change the wait with the global `--lock-timeout SECONDS` option (before the command) or the `HSWARM_LOCK_TIMEOUT` environment variable; `0` fails immediately if the runtime is busy. If a writer is killed mid-save, the OS releases the lock, and temporary `.tmp-*.part` files it left behind are removed by a later save once they are more than 10 minutes old.

## History archive

When a saved graph has more than 200 entries in `critiques`, `exploration_log` or `rejections`, the runtime keeps the newest 100 entries of that collection in `data/graph.json` and appends the older ones to `data/history_archive.jsonl`. Each archive line contains a `collection` and its original `entry`. `GraphStore.history(collection)` returns the complete chronological history. Archived critiques, including blocking ones, still count, and confidence updates can still cite them.

Nodes and their complete `evidence_trail` stay in `data/graph.json`, so confidence history and evidence provenance remain together. Include `data/history_archive.jsonl` when backing up or moving a runtime. Reseeding with `seed --force` starts a new history; earlier archive lines remain in the file but are no longer read as part of the new graph.

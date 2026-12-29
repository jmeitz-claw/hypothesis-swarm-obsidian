"""hypothesis-swarm command line interface (free Lite edition)."""
from __future__ import annotations

import argparse
import json
import os
import sys

from .graph_store import GraphError, GraphStore
from .harvest import write_harvest
from .seed_example import seed
from .embeddings import attach_index
from .search_adapter import make_search
from .swarm import OfflineHeuristicBackend, OpenAICompatibleBackend, Swarm

__version__ = "2.4.1"

UPGRADE = ("Hypothesis Swarm Lite is free and MIT licensed. The Pro bundle adds the MCP server, telemetry adapter, "
           "root-cause investigation with git bisect, CI auto-triage, Proof Gate, incident memory and four more "
           "domain packs: https://meitzcraft7.gumroad.com/l/zsbrgn")
PAID_COMMANDS = {
    "rca": "root-cause investigation, git bisect and CI auto-triage",
    "telemetry": "the telemetry adapter",
    "run-telemetry": "the telemetry adapter",
    "proof-lock": "Proof Gate",
    "proof-verify": "Proof Gate",
    "set-proof": "pre-committed proof criteria management (Pro)",
    "mcp": "the MCP server",
}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="hypothesis-swarm", description="Local-first Hypothesis Swarm (Lite)",
                                 epilog=UPGRADE)
    ap.add_argument("--version", action="version", version="hypothesis-swarm " + __version__ + " (lite)")
    ap.add_argument("--root", default=".", help="runtime root holding domain_config.json and data/ (default: current directory)")
    ap.add_argument("--lock-timeout", type=float, default=None,
                    help="seconds to wait for the runtime lock held by another process "
                         "(default 120, or the HSWARM_LOCK_TIMEOUT environment variable)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("seed", help="create a fresh graph from a domain seed (default: the personal-workflow example)")
    p.add_argument("--seed", default=None, help="seed JSON (default: bundled personal-workflow example)")
    p.add_argument("--notes", default=None, help="folder of local notes (default: bundled example notes)")
    p.add_argument("--force", action="store_true", help="overwrite an existing graph")

    p = sub.add_parser("run", help="run swarm cycles")
    p.add_argument("--cycles", type=int, default=1)
    p.add_argument("--interval", type=float, default=None, help="seconds to wait between cycles")
    p.add_argument("--continuous", action="store_true", help="run until Ctrl-C (scheduled loop)")
    p.add_argument("--backend", choices=["offline", "llm"], default="offline")
    p.add_argument("--embed-backend", choices=["tfidf", "ollama", "jaccard"], default="tfidf",
                   help="similarity index for novelty and diversity (default tfidf)")
    p.add_argument("--search", choices=["none", "file", "wikipedia"], default="none",
                   help="external search provider for the Evidence Scout (default none)")
    p.add_argument("--search-file", default=None, help="JSON results file for --search file")

    p = sub.add_parser("inject-note", help="add a user note (questions ending in ? become gaps)")
    p.add_argument("--file", default=None)
    p.add_argument("--text", default=None)
    p.add_argument("--title", default="")
    p.add_argument("--tags", default="")

    p = sub.add_parser("harvest", help="write data/harvest.json and data/harvest.md")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--print", action="store_true", help="print the Markdown harvest")
    p.add_argument("--json", action="store_true",
                      help="print the ranked harvest as JSON on stdout (for agents, scripts and CI)")

    sub.add_parser("show-prompts", help="print rendered prompt templates")

    for name in ("ingest-notes", "import-vault"):
        p = sub.add_parser(name, help="read-only import of a folder of Markdown notes as provenance-backed evidence")
        p.add_argument("folder")
        p.add_argument("--hypothesis", default=None, help="attach every imported note to this hypothesis")

    p = sub.add_parser("demo", help="seed the personal-workflow example in a folder, run 3 cycles and print the harvest")
    p.add_argument("--dir", default="hypothesis-swarm-demo", help="folder for the demo run (default ./hypothesis-swarm-demo)")
    p.add_argument("--cycles", type=int, default=3)
    return ap


def run_demo(target: str, cycles: int) -> int:
    target = os.path.abspath(target)
    os.makedirs(target, exist_ok=True)
    st = seed(target, None, None, force=True)
    print("seeded %s: %d gaps, %d notes" % (target, len(st.nodes_of_type("gap")), len(st.state["notes"])))
    st = GraphStore(target).load()
    attach_index(st, "tfidf")
    traces = Swarm(st, OfflineHeuristicBackend()).run(cycles=cycles)
    for t in traces:
        tgt = (t["steps"].get("1_select") or {}).get("target")
        print("cycle %d: target=%s top=%s" % (t["cycle"], tgt["id"] if tgt else None, t.get("harvest_top")))
    hv = write_harvest(st, limit=10)
    md = os.path.join(st.data_dir, "harvest.md")
    with open(md, encoding="utf-8") as fh:
        print(fh.read())
    print("harvest: %s and %s (%d hypotheses)" % (md, os.path.join(st.data_dir, "harvest.json"), len(hv["hypotheses"])))
    return 0 if hv["hypotheses"] else 1


MAX_CYCLES = 100000


def _check_run_flags(a):
    import math
    c = getattr(a, "cycles", None)
    if isinstance(c, int) and a.cmd in ("run", "demo"):
        if c < 0:
            return "--cycles must be 0 or more (got %d)" % c
        if c > MAX_CYCLES:
            return "--cycles must be %d or less (got %d); use --continuous for an open-ended loop" % (MAX_CYCLES, c)
    iv = getattr(a, "interval", None)
    if iv is not None and (math.isnan(iv) or math.isinf(iv) or iv < 0):
        return "--interval must be a finite number of seconds, 0 or more (got %s)" % iv
    return None


def main(argv=None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    # --root may precede the command
    idx = 0
    if len(args_list) >= 2 and args_list[0] == "--root":
        idx = 2
    elif args_list and args_list[0].startswith("--root="):
        idx = 1
    if len(args_list) > idx and args_list[idx] in PAID_COMMANDS:
        cmd = args_list[idx]
        print("'%s' (%s) is part of Hypothesis Swarm Pro: https://meitzcraft7.gumroad.com/l/zsbrgn"
              % (cmd, PAID_COMMANDS[cmd]), file=sys.stderr)
        return 2
    ap = build_parser()
    a = ap.parse_args(args_list)
    root = os.path.abspath(a.root)
    err = _check_run_flags(a)
    if err:
        print("hypothesis-swarm: error: %s" % err, file=sys.stderr)
        return 2
    from .graph_store import runtime_lock
    if a.lock_timeout is not None:
        import math
        if not math.isfinite(a.lock_timeout) or a.lock_timeout < 0:
            print("hypothesis-swarm: error: --lock-timeout must be a finite number of seconds, 0 or more (got %s)"
                  % a.lock_timeout, file=sys.stderr)
            return 2
        os.environ["HSWARM_LOCK_TIMEOUT"] = repr(a.lock_timeout)
    try:
      with runtime_lock(root if a.cmd != "demo" else os.path.abspath(a.dir)):
          if a.cmd == "seed":
              st = seed(root, a.seed, a.notes, force=a.force)
              print("seeded %s: %d gaps, %d notes" % (root, len(st.nodes_of_type("gap")), len(st.state["notes"])))
              return 0
          if a.cmd == "demo":
              return run_demo(a.dir, a.cycles)
          st = GraphStore(root).load()
          if a.cmd == "run":
              if a.cycles < 0:
                  print("hypothesis-swarm: error: --cycles must be 0 or more (got %d)" % a.cycles, file=sys.stderr)
                  return 2
              backend = OpenAICompatibleBackend() if a.backend == "llm" else OfflineHeuristicBackend()
              interval = a.interval
              if a.continuous and interval is None:
                  interval = 3600.0
              idx2 = attach_index(st, a.embed_backend)
              adapter = make_search(a.search, st.data_dir, a.search_file)
              traces = Swarm(st, backend, search_adapter=adapter).run(cycles=a.cycles, interval=interval,
                                                                      continuous=a.continuous)
              for t in traces:
                  tgt = (t["steps"].get("1_select") or {}).get("target")
                  print("cycle %d: target=%s top=%s" % (t["cycle"], tgt["id"] if tgt else None, t.get("harvest_top")))
              if getattr(idx2, "fallback_events", None):
                  print("embedding backend fell back to tfidf: %s" % idx2.fallback_events[0])
              if isinstance(backend, OpenAICompatibleBackend) and backend.fallbacks:
                  print("LLM fallbacks to offline: %d" % len(backend.fallbacks))
              return 0
          if a.cmd == "inject-note":
              if a.file:
                  with open(a.file, encoding="utf-8") as fh:
                      text = fh.read()
                  title = a.title or os.path.basename(a.file)
              elif a.text:
                  text, title = a.text, a.title
              else:
                  print("provide --file or --text", file=sys.stderr)
                  return 2
              tags = [t.strip() for t in a.tags.split(",") if t.strip()]
              rec = st.inject_user_note(text, title=title, tags=tags)
              print(json.dumps(rec, indent=2))
              return 0
          if a.cmd == "harvest":
              if a.limit < 1:
                  print("hypothesis-swarm: error: --limit must be 1 or more (got %d)" % a.limit, file=sys.stderr)
                  return 2
              hv = write_harvest(st, limit=a.limit)
              if getattr(a, "json", False):
                  print(json.dumps(hv, indent=2, ensure_ascii=False))
              elif a.print:
                  with open(os.path.join(st.data_dir, "harvest.md"), encoding="utf-8") as fh:
                      print(fh.read())
              else:
                  print("wrote %s (%d hypotheses)" % (os.path.join(st.data_dir, "harvest.md"), len(hv["hypotheses"])))
              return 0
          if a.cmd in ("ingest-notes", "import-vault"):
              try:
                  res = st.ingest_notes_folder(a.folder, hypothesis_id=a.hypothesis)
              except Exception as exc:
                  print("ingest error: %s" % exc, file=sys.stderr)
                  return 2
              write_harvest(st)
              print(json.dumps(res, indent=2))
              return 0
          if a.cmd == "show-prompts":
              from . import prompts
              for role, text in prompts.all_prompts(st.config).items():
                  print("=" * 20, role, "=" * 20)
                  print(text)
              return 0
    except KeyboardInterrupt:
        print("hypothesis-swarm: interrupted", file=sys.stderr)
        return 130
    except UnicodeEncodeError as exc:
        print("hypothesis-swarm: error: text cannot be encoded as UTF-8 (%s)" % exc, file=sys.stderr)
        return 2
    except UnicodeDecodeError as exc:
        print("hypothesis-swarm: error: file is not valid UTF-8 text (%s)" % exc, file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print("hypothesis-swarm: error: seed or input file is not valid JSON: %s" % exc, file=sys.stderr)
        return 2
    except GraphError as exc:
        print("hypothesis-swarm: error: %s" % exc, file=sys.stderr)
        return 2
    except RecursionError:
        print("hypothesis-swarm: error: input is nested too deeply to parse", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print("hypothesis-swarm: error: %s" % exc, file=sys.stderr)
        return 2
    except (TypeError, AttributeError, KeyError) as exc:
        print("hypothesis-swarm: error: invalid input: %s" % exc, file=sys.stderr)
        return 2
    return 1

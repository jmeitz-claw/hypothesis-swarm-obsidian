"""Seed a runtime root from a domain seed JSON and a folder of local notes."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from typing import Optional

from .graph_store import GraphStore, _atomic_write
from .schema import DomainConfig, SchemaError

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SEED = os.path.join(HERE, "examples", "deep_work_seed.json")
DEFAULT_NOTES = os.path.join(HERE, "examples", "user_notes")


def _seed_backup(root: str):
    """Copy the runtime's data/ folder and domain_config.json aside before a forced reseed.

    Returns None when there is nothing to protect. The copy lives next to the runtime so the
    restore is a same-filesystem operation.
    """
    root = os.path.abspath(root)
    data = os.path.join(root, "data")
    cfg = os.path.join(root, "domain_config.json")
    parent = os.path.dirname(root) or "."
    # A documented root such as runs/personal may sit under a directory that does not exist yet.
    os.makedirs(parent, exist_ok=True)
    bak = tempfile.mkdtemp(prefix=".hswarm-seed-backup-", dir=parent)
    if os.path.isdir(data):
        shutil.copytree(data, os.path.join(bak, "data"), symlinks=True,
                        ignore=shutil.ignore_patterns(".lock"))
    if os.path.exists(cfg):
        shutil.copy2(cfg, os.path.join(bak, "domain_config.json"))
    return bak


def _seed_restore(root: str, bak: str) -> None:
    """Put back the runtime saved by _seed_backup (keeps the live data/.lock file in place)."""
    root = os.path.abspath(root)
    data = os.path.join(root, "data")
    cfg = os.path.join(root, "domain_config.json")
    bdata = os.path.join(bak, "data")
    bcfg = os.path.join(bak, "domain_config.json")
    if os.path.isdir(data):
        for fn in os.listdir(data):
            if fn == ".lock":
                continue
            p = os.path.join(data, fn)
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
        if os.path.isdir(bdata):
            for fn in os.listdir(bdata):
                src = os.path.join(bdata, fn)
                dst = os.path.join(data, fn)
                if os.path.isdir(src) and not os.path.islink(src):
                    shutil.copytree(src, dst, symlinks=True)
                else:
                    shutil.copy2(src, dst, follow_symlinks=False)
    elif os.path.isdir(bdata):
        shutil.copytree(bdata, data, symlinks=True)
    if os.path.exists(bcfg):
        shutil.copy2(bcfg, cfg)
    elif os.path.exists(cfg):
        os.remove(cfg)


def seed(root: str, seed_path: Optional[str] = None, notes_dir: Optional[str] = None, force: bool = False) -> GraphStore:
    """Seed a runtime. All-or-nothing: if anything fails after the runtime was touched, the
    previous runtime (graph, config, notes, mirrors) is restored before the error is raised."""
    graph = os.path.join(os.path.abspath(root), "data", "graph.json")
    bak = _seed_backup(root) if force or not os.path.exists(graph) else None
    try:
        return _seed_impl(root, seed_path, notes_dir, force)
    except BaseException:
        if bak is not None:
            try:
                _seed_restore(root, bak)
            except OSError:
                pass
        raise
    finally:
        if bak is not None:
            shutil.rmtree(bak, ignore_errors=True)


def _seed_impl(root: str, seed_path: Optional[str] = None, notes_dir: Optional[str] = None, force: bool = False) -> GraphStore:
    seed_path = seed_path or DEFAULT_SEED
    notes_dir = notes_dir or DEFAULT_NOTES
    with open(seed_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise SchemaError("seed file %s must be a JSON object, got %s" % (seed_path, type(raw).__name__))
    if not str(raw.get("domain_name") or "").strip():
        raise SchemaError("seed file %s is missing 'domain_name'" % seed_path)
    try:
        cfg = DomainConfig.from_dict(raw)
    except (TypeError, AttributeError, KeyError) as exc:
        raise SchemaError("seed file %s is not a valid domain seed: %s" % (seed_path, exc))
    store = GraphStore(root)
    store.initialize(cfg, overwrite=force)
    store._defer_depth = getattr(store, "_defer_depth", 0) + 1  # one write for the whole seed
    if notes_dir and os.path.isdir(notes_dir):
        for fn in sorted(os.listdir(notes_dir)):
            if fn.endswith((".md", ".txt")):
                src = os.path.join(notes_dir, fn)
                dst = os.path.join(store.notes_dir, fn)
                # copy bytes exactly (notes need not be UTF-8) and replace the destination atomically
                fd, tmp = tempfile.mkstemp(dir=store.notes_dir, prefix=".tmp-", suffix=".part")
                try:
                    with os.fdopen(fd, "wb") as out, open(src, "rb") as inp:
                        shutil.copyfileobj(inp, out)
                    os.chmod(tmp, 0o644)
                    os.replace(tmp, dst)
                except BaseException:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise
                store.state["notes"].append({"id": "seed-" + fn, "file": fn, "title": fn, "source": "seed"})
    for g in raw.get("initial_gaps", []):
        store.add_gap(g["question"], context=g.get("context", ""), domain_tags=g.get("domain_tags"),
                      priority_score=float(g.get("priority_score", 0.5)), enforce_novelty=False)
    for h in raw.get("initial_hypotheses", []):
        store.propose_hypothesis(h["statement"], key_assumptions=h.get("key_assumptions"),
                                 predicted_outcome=h.get("predicted_outcome", ""), domain_tags=h.get("domain_tags"),
                                 suggested_test=h.get("suggested_test", ""), enforce_novelty=False,
                                 proof_criteria=h.get("proof_criteria", ""), review_by=h.get("review_by", ""),
                                 proof_criteria_locked=h.get("proof_criteria_locked"))
    # keep extra seed keys (e.g. proposal_bank) that the typed config does not model
    merged = dict(raw)
    merged.update(cfg.to_dict())
    _atomic_write(store.config_path, json.dumps(merged, indent=2))
    store._defer_depth -= 1
    store._deferred_dirty = False
    store.save()
    return store

"""Seed a runtime root from a domain seed JSON and a folder of local notes."""
from __future__ import annotations

import json
import os
import shutil
from typing import Optional

from .graph_store import GraphStore
from .schema import DomainConfig, SchemaError

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SEED = os.path.join(HERE, "examples", "deep_work_seed.json")
DEFAULT_NOTES = os.path.join(HERE, "examples", "user_notes")


def seed(root: str, seed_path: Optional[str] = None, notes_dir: Optional[str] = None, force: bool = False) -> GraphStore:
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
    if notes_dir and os.path.isdir(notes_dir):
        for fn in sorted(os.listdir(notes_dir)):
            if fn.endswith((".md", ".txt")):
                shutil.copyfile(os.path.join(notes_dir, fn), os.path.join(store.notes_dir, fn))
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
    with open(store.config_path, "w", encoding="utf-8") as fh:
        json.dump(merged, fh, indent=2)
    store.save()
    return store

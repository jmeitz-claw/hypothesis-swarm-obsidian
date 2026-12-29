"""Prompt templates for the five agent roles.

The canonical text lives in prompts/<role>.md so a user can edit prompts
without touching code. This module loads them and renders {{placeholders}}
from the domain config.
"""
from __future__ import annotations

import os
import sys
import re
from typing import Dict

def _find_prompts_dir() -> str:
    """Prompt templates ship inside this package (hypothesis_swarm_lite/prompts)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


PROMPTS_DIR = _find_prompts_dir()

ROLES = ("proposer", "critic", "evidence_scout", "synthesizer", "prioritizer")


def load_template(role: str) -> str:
    if role not in ROLES:
        raise KeyError("unknown role %r" % (role,))
    with open(os.path.join(PROMPTS_DIR, role + ".md"), encoding="utf-8") as fh:
        return fh.read()


def render(role: str, variables: Dict[str, object]) -> str:
    text = load_template(role)

    def sub(m: "re.Match[str]") -> str:
        key = m.group(1)
        return str(variables.get(key, m.group(0)))

    return re.sub(r"\{\{\s*([a-z_]+)\s*\}\}", sub, text)


def template_variables(config) -> Dict[str, object]:
    w = config.relevance_weights
    a = config.anti_thrash
    return {
        "domain_name": config.domain_name,
        "constraints": "\n".join("- " + c for c in config.constraints) or "- (none)",
        "max_new": config.max_new_hypotheses_per_cycle,
        "supported_threshold": config.status_thresholds.get("supported", 0.65),
        "weakened_threshold": config.status_thresholds.get("weakened", 0.40),
        "w_novelty": round(w.get("novelty", 0), 3),
        "w_info_gain": round(w.get("info_gain", 0), 3),
        "w_feasibility": round(w.get("feasibility", 0), 3),
        "w_relevance": round(w.get("relevance", 0), 3),
        "cooldown_cycles": a.get("cooldown_cycles", 2),
        "diversity_buckets": a.get("diversity_buckets", 3),
    }


def all_prompts(config=None) -> Dict[str, str]:
    if config is None:
        return {r: load_template(r) for r in ROLES}
    v = template_variables(config)
    return {r: render(r, v) for r in ROLES}


PROPOSER = load_template("proposer")
CRITIC = load_template("critic")
EVIDENCE_SCOUT = load_template("evidence_scout")
SYNTHESIZER = load_template("synthesizer")
PRIORITIZER = load_template("prioritizer")

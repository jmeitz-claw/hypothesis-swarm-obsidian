"""Typed schema for the Hypothesis Swarm graph.

Standard library only. Every node/edge is a dataclass that round-trips to
plain JSON (to_dict / from_dict) so the canonical store stays a single
readable graph.json file.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------- enums ---
NODE_TYPES = ("hypothesis", "evidence", "experiment", "gap")

HYPOTHESIS_STATUSES = ("open", "supported", "weakened", "blocked")
EVIDENCE_DIRECTIONS = ("supports", "contradicts", "mixed")
EXPERIMENT_STATUSES = ("proposed", "running", "completed", "abandoned")
GAP_STATUSES = ("open", "addressed", "deferred")

EDGE_TYPES = (
    "REFINES",        # child hypothesis -> parent hypothesis it refines
    "DERIVES_FROM",   # hypothesis -> hypothesis/concept it was derived from
    "SUPPORTS",       # evidence -> hypothesis
    "CONTRADICTS",    # evidence -> hypothesis
    "TESTS",          # experiment -> hypothesis
    "ADDRESSES_GAP",  # hypothesis -> gap
    "SPAWNS_GAP",     # hypothesis/critique -> new gap
    "ALTERNATIVE_TO", # hypothesis -> competing hypothesis
)

STATUS_BY_TYPE = {
    "hypothesis": HYPOTHESIS_STATUSES,
    "experiment": EXPERIMENT_STATUSES,
    "gap": GAP_STATUSES,
    "evidence": (),  # evidence has no lifecycle status
}

ID_PREFIX = {"hypothesis": "H", "evidence": "EV", "experiment": "X", "gap": "G"}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(x)))


class SchemaError(ValueError):
    pass


# ---------------------------------------------------------------- nodes ---
@dataclass
class Hypothesis:
    id: str
    statement: str
    domain_tags: List[str] = field(default_factory=list)
    key_assumptions: List[str] = field(default_factory=list)
    predicted_outcome: str = ""
    confidence: float = 0.5
    evidence_trail: List[Dict[str, Any]] = field(default_factory=list)
    status: str = "open"
    parent_ids: List[str] = field(default_factory=list)
    child_ids: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    last_explored_at: Optional[str] = None
    last_explored_cycle: Optional[int] = None
    addresses_gap: Optional[str] = None
    suggested_test: str = ""
    priority_score: float = 0.0
    priority_breakdown: Dict[str, float] = field(default_factory=dict)
    status_history: List[Dict[str, Any]] = field(default_factory=list)
    # v2.2: user pre-commitment. A user-supplied proof_criteria is locked by default;
    # agents may never overwrite or weaken a locked criterion (enforced at runtime).
    proof_criteria: str = ""
    proof_criteria_locked: bool = False
    review_by: str = ""  # optional ISO date YYYY-MM-DD
    type: str = "hypothesis"

    def validate(self) -> None:
        if not self.statement.strip():
            raise SchemaError("hypothesis statement must be non-empty")
        if self.status not in HYPOTHESIS_STATUSES:
            raise SchemaError("bad hypothesis status %r" % (self.status,))
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise SchemaError("confidence must be within 0..1")


@dataclass
class Evidence:
    id: str
    source: str
    evidence_type: str = "observation"   # observation | note | measurement | literature | user_note | critique
    direction: str = "supports"          # supports | contradicts | mixed
    strength: float = 0.5                # 0..1
    summary: str = ""
    provenance: Dict[str, Any] = field(default_factory=dict)
    hypothesis_ids: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)
    provenance_warnings: List[str] = field(default_factory=list)  # summary-vs-excerpt grounding flags
    type: str = "evidence"

    def validate(self) -> None:
        if self.direction not in EVIDENCE_DIRECTIONS:
            raise SchemaError("bad evidence direction %r" % (self.direction,))
        if not 0.0 <= float(self.strength) <= 1.0:
            raise SchemaError("evidence strength must be within 0..1")
        if not self.source:
            raise SchemaError("evidence source is required for provenance")


@dataclass
class Experiment:
    id: str
    hypothesis_id: str
    design_outline: str
    variables: Dict[str, Any] = field(default_factory=dict)
    metrics: List[str] = field(default_factory=list)
    status: str = "proposed"
    created_at: str = field(default_factory=now_iso)
    type: str = "experiment"

    def validate(self) -> None:
        if self.status not in EXPERIMENT_STATUSES:
            raise SchemaError("bad experiment status %r" % (self.status,))


@dataclass
class Gap:
    id: str
    question: str
    context: str = ""
    domain_tags: List[str] = field(default_factory=list)
    priority_score: float = 0.5
    status: str = "open"
    last_explored_at: Optional[str] = None
    last_explored_cycle: Optional[int] = None
    created_at: str = field(default_factory=now_iso)
    spawned_by: Optional[str] = None
    priority_breakdown: Dict[str, float] = field(default_factory=dict)
    status_history: List[Dict[str, Any]] = field(default_factory=list)
    type: str = "gap"

    def validate(self) -> None:
        if self.status not in GAP_STATUSES:
            raise SchemaError("bad gap status %r" % (self.status,))
        if not self.question.strip():
            raise SchemaError("gap question must be non-empty")


@dataclass
class Edge:
    id: str
    source: str
    target: str
    type: str
    created_at: str = field(default_factory=now_iso)
    meta: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if self.type not in EDGE_TYPES:
            raise SchemaError("bad edge type %r" % (self.type,))


NODE_CLASSES = {
    "hypothesis": Hypothesis,
    "evidence": Evidence,
    "experiment": Experiment,
    "gap": Gap,
}


def node_from_dict(d: Dict[str, Any]):
    cls = NODE_CLASSES.get(d.get("type"))
    if cls is None:
        raise SchemaError("unknown node type %r" % (d.get("type"),))
    names = {f.name for f in dataclasses.fields(cls)}
    obj = cls(**{k: v for k, v in d.items() if k in names})
    obj.validate()
    return obj


def to_dict(obj) -> Dict[str, Any]:
    return dataclasses.asdict(obj)


# --------------------------------------------------------- domain config ---
DEFAULT_WEIGHTS = {"novelty": 0.25, "info_gain": 0.30, "feasibility": 0.20, "relevance": 0.25}
DEFAULT_ANTI_THRASH = {"novelty_threshold": 0.30, "cooldown_cycles": 2, "diversity_buckets": 3}


@dataclass
class DomainConfig:
    domain_name: str
    description: str = ""
    initial_concepts: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    relevance_terms: List[str] = field(default_factory=list)
    relevance_weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    anti_thrash: Dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_ANTI_THRASH))
    status_thresholds: Dict[str, float] = field(default_factory=lambda: {"supported": 0.65, "weakened": 0.40})
    max_new_hypotheses_per_cycle: int = 3
    notes_dir: str = "notes"

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DomainConfig":
        names = {f.name for f in dataclasses.fields(cls)}
        cfg = cls(**{k: v for k, v in d.items() if k in names})
        w = dict(DEFAULT_WEIGHTS)
        w.update(cfg.relevance_weights or {})
        total = sum(max(0.0, float(v)) for v in w.values()) or 1.0
        cfg.relevance_weights = {k: max(0.0, float(v)) / total for k, v in w.items()}
        a = dict(DEFAULT_ANTI_THRASH)
        a.update(cfg.anti_thrash or {})
        cfg.anti_thrash = a
        if not cfg.domain_name:
            raise SchemaError("domain_name is required")
        return cfg

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

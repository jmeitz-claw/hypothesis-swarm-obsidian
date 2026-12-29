"""Operational loop, agent backends, and anti-thrash engine for the Hypothesis Swarm.

Cycle:
  1. select target (gap or high-priority open hypothesis) with cooldown + diversity
  2. Proposer -> new/refined hypotheses; Critic -> critiques
  3. Evidence Scout -> supporting/contradicting evidence from local notes (or external)
  4. Synthesizer -> graph updates with confidence provenance, links, statuses, gaps, experiments
  5. Prioritizer -> re-score the open frontier
  then harvest ranked leads.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import prompts
from .graph_store import proof_criteria_gate,  GraphStore, NoveltyRejected, _stem, features, jaccard, tokenize, _atomic_write
from .harvest import write_harvest
from .schema import EDGE_TYPES, clamp, now_iso

MEDICAL_TERMS = re.compile(
    r"\b(dos(e|age|ing)|medication|prescri\w*|mg\b|milligram\w*|supplement\w*|diagnos\w*|treatment protocol)\b",
    re.I,
)

POSITIVE = {"finished", "finish", "completed", "complete", "completion", "improved", "improve", "higher",
            "more", "better", "increased", "increase", "uninterrupted", "easier"}
NEGATIVE = {"interrupted", "interruption", "interruptions", "lower", "fewer", "worse", "fragmented",
            "abandoned", "decreased", "less", "switches", "rarely"}


INCREASE = {"improv", "increas", "rais", "higher", "more", "better", "easier"}
DECREASE = {"reduc", "lower", "fewer", "decreas", "less", "wors"}
GOOD_OUTCOME = {"finish", "complet", "easier", "better", "improv", "uninterrupted"}
BAD_OUTCOME = {"interrupt", "fragment", "abandon", "switch", "cost"}


def _stems(text: str) -> List[str]:
    # polarity words such as "more"/"less" are stopwords for similarity, but must be kept here
    return [_stem(t) for t in re.findall(r"[a-z0-9]+", (text or "").lower())]


def _direction_of_change(text: str) -> int:
    toks = _stems(text)
    inc = sum(1 for t in toks if t in INCREASE)
    dec = sum(1 for t in toks if t in DECREASE)
    return (inc > dec) - (dec > inc)


def _outcome_quality(text: str) -> int:
    """+1 if the text describes a good outcome, -1 for a bad one, 0 if unclear."""
    toks = _stems(text)
    good = sum(1 for t in toks if t in GOOD_OUTCOME)
    bad = sum(1 for t in toks if t in BAD_OUTCOME)
    # "fewer context switches" / "reduces interruptions" is good; "more context switches" is bad
    change = _direction_of_change(text)
    if bad:
        # a cost going down is good, a cost going up is bad
        return -change if change else -1
    if good:
        # "finished fewer tasks" is bad; otherwise a good-outcome word means good
        return -1 if change < 0 else 1
    return 0


def _desirability(text: str) -> int:
    """Net desirability: outcome quality if stated, otherwise direction of change."""
    q = _outcome_quality(text)
    return q if q else _direction_of_change(text)


def judge_direction(hypothesis: str, sentence: str) -> str:
    """Does the note sentence support or contradict the hypothesis?

    Primary signal: does the sentence report a good or bad outcome, compared with
    whether the hypothesis predicts a good or bad outcome. Falls back to comparing
    direction-of-change words. Contrast clauses ("but ...") that disagree -> mixed.
    """
    hq = _outcome_quality(hypothesis)
    if hq == 0:
        hq = _direction_of_change(hypothesis) or 1
    parts = re.split(r"\b(?:but|however|although)\b", sentence, flags=re.I)
    vals = [_desirability(x) for x in parts]
    nz = [v for v in vals if v]
    if not nz:
        return "mixed"
    if len(set(nz)) > 1:
        return "mixed"
    return "supports" if nz[0] == hq else "contradicts"


# =============================================================== backends ===
def _user_proof_lines(hyps: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """User-authored proof lines (v2.4) for the hypotheses in this step, if any.

    Only hypotheses that have one are listed, so payloads for notes without a user
    proof line are unchanged. The line is context: the swarm still proposes its own
    suggested next test independently.
    """
    out = []
    for h in hyps:
        up = str(h.get("user_proof") or "").strip()
        if up:
            out.append({"hypothesis_id": h["id"], "user_proof": up,
                        "swarm_suggested_test": h.get("suggested_test", ""),
                        "note": "User-written proof line. Read it, but propose your own independent next test; "
                                "do not copy this line unless it really is the best test."})
    return out


def _user_proof_payload(hyps: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    lines = _user_proof_lines(hyps)
    return {"user_proof_lines": lines} if lines else {}


PROOF_FIELDS = ("proof_criteria", "proof_criteria_locked", "review_by")


def guard_agent_proof_fields(store: GraphStore, role: str, out: Any) -> List[Dict[str, Any]]:
    """Runtime guard: agents may not write proof_criteria / lock / review_by on existing hypotheses.

    Any agent-proposed value is stripped from the output before it is applied. When it would
    change a stored value (always, for a locked criterion), an audit note is recorded on the
    hypothesis. Returns the list of rejected attempts.
    """
    rejected: List[Dict[str, Any]] = []
    if not isinstance(out, dict):
        return rejected
    nodes = store.state.get("nodes", {})

    def check(item: Any, hid: Optional[str]) -> None:
        if not isinstance(item, dict):
            return
        present = [k for k in PROOF_FIELDS if k in item]
        if not present:
            return
        vals = {k: item.pop(k) for k in present}
        if not hid or hid not in nodes or nodes[hid].get("type") != "hypothesis":
            if any(v not in (None, "", False) for v in vals.values()):
                rejected.append({"role": role, "hypothesis_id": hid, "ignored": vals,
                                 "reason": "agents cannot pre-commit proof criteria; only the user can"})
            return
        res = store.agent_update_proof_criteria(hid, actor=role, **vals)
        if res["reason"] != "no change":
            rejected.append({"role": role, "hypothesis_id": hid, "ignored": vals, "reason": res["reason"]})

    for key in ("proposals", "critiques", "confidence_updates", "attach_evidence", "experiments", "scores",
                "hypothesis_updates", "updates", "status_changes"):
        for item in out.get(key, []) or []:
            if not isinstance(item, dict):
                continue
            hid = item.get("hypothesis_id") or item.get("id") or item.get("node_id")
            if key == "proposals":
                hid = None  # proposals create new hypotheses; ids refer to parents
            check(item, hid if isinstance(hid, str) else None)
    check(out, out.get("hypothesis_id") if isinstance(out.get("hypothesis_id"), str) else None)
    return rejected


class LLMBackend:
    """Interface: call(role, system_prompt, payload) -> dict (parsed JSON)."""

    name = "base"

    def call(self, role: str, system_prompt: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class BackendError(RuntimeError):
    pass


def _sentences(text: str) -> List[str]:
    text = re.sub(r"^#+.*$", "", text, flags=re.M)
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) > 25]


class OfflineHeuristicBackend(LLMBackend):
    """Deterministic, zero-API-key backend that exercises every role with rules.

    It is intentionally simple: it turns observations in the local notes into
    candidate hypotheses, critiques them with generic methodological checks,
    matches note sentences to hypotheses by token overlap, and applies a
    transparent confidence formula. Swap in OpenAICompatibleBackend for real
    language-model reasoning; the loop and contracts are identical.
    """

    name = "offline"

    # ---------------------------------------------------------- proposer
    def _propose(self, p: Dict[str, Any]) -> Dict[str, Any]:
        target = p["target"]
        concepts = p.get("initial_concepts", [])
        max_new = int(p.get("max_new", 3))
        proposals: List[Dict[str, Any]] = []
        bank = p.get("proposal_bank") or []
        if bank:
            ttext = (target.get("question") or target.get("statement") or "") + " " + (target.get("context") or "")
            tf = features(ttext)
            def bank_score(b):
                kw = features(" ".join(b.get("gap_keywords", [])))
                return 2 * len(kw & tf) + len(features(b["statement"]) & tf)
            existing = [e["statement"] for e in p.get("existing_hypotheses", [])]
            thr = float(p.get("novelty_threshold") or 0.30)
            fresh_bank = [b for b in bank if all(1.0 - jaccard(features(b["statement"]), features(x)) >= thr for x in existing)]
            ranked = sorted(fresh_bank or bank, key=lambda b: (-bank_score(b), b["statement"]))
            for b in ranked[:max_new]:
                prop = dict(b)
                prop.pop("gap_keywords", None)
                if target["type"] == "gap":
                    prop.update({"parent_ids": [], "relation": "DERIVES_FROM", "addresses_gap": target["id"]})
                else:
                    prop.update({"parent_ids": [target["id"]], "relation": prop.get("relation", "REFINES"),
                                 "addresses_gap": target.get("addresses_gap")})
                prop.setdefault("rationale", "Candidate from the domain proposal bank, matched to the target.")
                proposals.append(prop)
            return {"proposals": proposals, "new_gaps": []}
        if target["type"] == "gap":
            q = target.get("question", "")
            qf = features(q + " " + (target.get("context") or ""))
            cands = []
            for note in p.get("corpus", []):
                for s in _sentences(note["text"]):
                    if s.endswith("?"):
                        continue
                    overlap = len(features(s) & qf)
                    cands.append((overlap, note["source"], s))
            cands.sort(key=lambda x: (-x[0], x[1], x[2]))
            seen_src: Dict[str, int] = {}
            for overlap, src, s in cands:
                if overlap == 0:
                    continue
                if seen_src.get(src, 0) >= 2:
                    continue
                stmt = self._sentence_to_hypothesis(s)
                if not stmt:
                    continue
                seen_src[src] = seen_src.get(src, 0) + 1
                tags = self._tags(stmt, concepts, target.get("domain_tags", []))
                proposals.append({
                    "statement": stmt,
                    "key_assumptions": [
                        "The local notes are representative of typical weeks.",
                        "Task completion counts are a fair proxy for deep-work output.",
                        "Other conditions (task type, workload) were roughly comparable.",
                    ],
                    "predicted_outcome": "Under the stated condition, the completion measure moves in the stated direction.",
                    "domain_tags": tags,
                    "parent_ids": [],
                    "relation": "DERIVES_FROM",
                    "addresses_gap": target["id"],
                    "suggested_test": "Compare completion counts across matched days with and without the condition for two weeks.",
                    "rationale": "Drawn from observation in %s overlapping the gap." % src,
                    "_source": src,
                })
                if len(proposals) >= max_new:
                    break
            if not proposals and concepts:
                c = concepts[0]
                proposals.append({
                    "statement": "Changing %s measurably changes the outcome asked about in: %s" % (c, q),
                    "key_assumptions": ["%s can be varied independently." % c],
                    "predicted_outcome": "A measurable difference appears when %s changes." % c,
                    "domain_tags": target.get("domain_tags", []) or ["general"],
                    "parent_ids": [], "relation": "DERIVES_FROM", "addresses_gap": target["id"],
                    "suggested_test": "Vary %s while holding other conditions fixed." % c,
                    "rationale": "Fallback proposal from initial concepts.",
                })
        else:
            stmt0 = target.get("statement", "")
            base_tags = target.get("domain_tags", [])
            variants = []
            for c in concepts:
                if features(c) & features(stmt0):
                    continue
                variants.append(c)
            for c in variants[:max_new]:
                proposals.append({
                    "statement": "%s, specifically when %s is taken into account" % (stmt0.rstrip("."), c),
                    "key_assumptions": list(target.get("key_assumptions", [])) + ["%s moderates the effect." % c],
                    "predicted_outcome": target.get("predicted_outcome", ""),
                    "domain_tags": list(dict.fromkeys(base_tags + [self._slug(c)])),
                    "parent_ids": [target["id"]],
                    "relation": "REFINES",
                    "addresses_gap": target.get("addresses_gap"),
                    "suggested_test": "Repeat the parent test while stratifying by %s." % c,
                    "rationale": "Refinement adding moderator %s." % c,
                })
        return {"proposals": proposals, "new_gaps": []}

    @staticmethod
    def _slug(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:32]

    def _tags(self, stmt: str, concepts: List[str], fallback: List[str]) -> List[str]:
        sf = features(stmt)
        scored = sorted(((len(features(c) & sf), c) for c in concepts), key=lambda x: -x[0])
        tags = [self._slug(c) for n, c in scored if n > 0][:2]
        return tags or list(fallback) or ["general"]

    @staticmethod
    def _sentence_to_hypothesis(s: str) -> Optional[str]:
        s = s.strip().rstrip(".")
        low = s.lower()
        if low.startswith(("this does not", "constraint", "note:")):
            return None
        m = re.match(r"^(?:on\s+(?:weekdays|days|mornings|afternoons)\s+)?(when|if)\s+(.+?),\s+(.+)$", s, flags=re.I)
        if not m:
            m2 = re.match(r"^on\s+(.+?),\s+(.+)$", s, flags=re.I)
            if m2:
                cond, outcome = m2.group(1), m2.group(2)
                return "When %s, %s." % (cond, outcome[0].lower() + outcome[1:])
        if m:
            cond, outcome = m.group(2), m.group(3)
            return "When %s, %s." % (cond, outcome[0].lower() + outcome[1:])
        if len(s.split()) < 6:
            return None
        return s[0].upper() + s[1:] + "."

    # ------------------------------------------------------------ critic
    def _critic(self, p: Dict[str, Any]) -> Dict[str, Any]:
        out = []
        for h in p["hypotheses"]:
            stmt = h["statement"]
            weak, alts, controls, logic, viol = [], [], [], [], []
            if re.search(r"\b\d+\s+of\s+\d+\b", stmt):
                weak.append("Statement embeds counts from a small personal sample; treat as a lead, not a measured effect.")
            if not re.search(r"\b(when|if|compared|than|specifically)\b", stmt, re.I):
                weak.append("No explicit comparison condition; the claim may be hard to falsify.")
            alts.append("Differences may come from task type, workload, or day-of-week rather than the proposed condition.")
            controls.append("Hold task type and weekday mix constant across compared conditions.")
            controls.append("Record interruptions so they are not mistaken for the condition's effect.")
            if MEDICAL_TERMS.search(stmt):
                viol.append("Statement touches medical/dosing/treatment territory, which is out of scope.")
            severity = "blocking" if viol else ("medium" if weak else "low")
            adj = {"blocking": -0.15, "medium": -0.05, "low": -0.02}[severity]
            out.append({
                "hypothesis_id": h["id"], "weak_points": weak, "alternative_explanations": alts,
                "missing_controls": controls, "logical_issues": logic, "constraint_violations": viol,
                "severity": severity, "confidence_adjustment": adj,
                "follow_up_questions": [
                    "Does the effect for %s hold when task type and weekday are held constant?" % h["id"]],
                "verdict": "%s severity: %d weak point(s); main confounder is task mix." % (severity, len(weak)),
            })
        return {"critiques": out}

    # ---------------------------------------------------- evidence scout
    def _scout(self, p: Dict[str, Any]) -> Dict[str, Any]:
        results = []
        for h in p["hypotheses"]:
            hf = features(h["statement"])
            htoks = set(tokenize(h["statement"]))
            items = []
            for note in p.get("corpus", []):
                for s in _sentences(note["text"]):
                    sf = features(s)
                    overlap = len(hf & sf)
                    denom = max(1, min(len(hf), len(sf)))
                    rel = overlap / denom
                    if overlap < 2 or rel < 0.22 or s.lower().startswith(("constraint", "this does not", "note:")):
                        continue
                    direction = judge_direction(h["statement"], s)
                    strength = round(clamp(0.25 + 0.6 * rel + (0.1 if re.search(r"\d", s) else 0.0)), 3)
                    items.append({
                        "source": note["source"], "evidence_type": "user_note" if "N-" in note["source"] else "note",
                        "direction": direction, "strength": strength,
                        "summary": s, "relevance": round(rel, 3),
                        "provenance": {"excerpt": s, "retrieved_by": "evidence_scout",
                                       "method": "local_notes_token_overlap", "backend": self.name},
                    })
            for ext in p.get("external_results", []):
                if ext.get("hypothesis_id") == h["id"]:
                    items.append(ext)
            items.sort(key=lambda x: (-x.get("relevance", 0), x["source"]))
            results.append({"hypothesis_id": h["id"], "items": items[:4]})
        return {"evidence": results, "notes": "local corpus only" if not p.get("external_results") else "local + external"}

    # ------------------------------------------------------- synthesizer
    def _synth(self, p: Dict[str, Any]) -> Dict[str, Any]:
        attach, updates, statuses, gaps, experiments = [], [], [], [], []
        crit_by_h = {c["hypothesis_id"]: c for c in p.get("critiques", [])}
        ev_by_h = {e["hypothesis_id"]: e["items"] for e in p.get("evidence", [])}
        for h in p["hypotheses"]:
            items = ev_by_h.get(h["id"], [])
            prior = {(e["source"], e["summary"]) for e in p.get("existing_evidence", []) if e.get("hypothesis_id") == h["id"]}
            fresh = [it for it in items if (it["source"], it["summary"]) not in prior]
            start = len(attach)
            for it in fresh:
                attach.append({
                    "hypothesis_id": h["id"], "source": it["source"], "evidence_type": it.get("evidence_type", "note"),
                    "direction": it["direction"], "strength": it["strength"], "summary": it["summary"],
                    "provenance": it.get("provenance", {}),
                })
            refs = list(range(start, len(attach)))
            crit = crit_by_h.get(h["id"])
            delta = 0.0
            sup = con = mix = 0
            for it in fresh:
                if it["direction"] == "supports":
                    delta += 0.20 * it["strength"]; sup += 1
                elif it["direction"] == "contradicts":
                    delta -= 0.20 * it["strength"]; con += 1
                else:
                    mix += 1
            if crit and (fresh or not prior):
                delta += float(crit.get("confidence_adjustment", 0.0))
            items = fresh
            new = round(clamp(float(h["confidence"]) + delta, 0.05, 0.95), 4)
            updates.append({
                "hypothesis_id": h["id"], "new_confidence": new,
                "reason": "evidence: %d support, %d contradict, %d mixed; critique adjustment %s" % (
                    sup, con, mix, crit.get("confidence_adjustment") if crit else 0.0),
                "evidence_refs": refs, "critique_ids": [crit["id"]] if crit and crit.get("id") else [],
            })
            if crit and crit.get("severity") == "blocking":
                st = "blocked"
            elif items and new >= p.get("supported_threshold", 0.65) and sup > con:
                st = "supported"
            elif items and (new <= p.get("weakened_threshold", 0.40) or con > sup):
                st = "weakened"
            else:
                st = "open"
            statuses.append({"node_id": h["id"], "new_status": st, "reason": "synthesizer rule on confidence %.3f" % new})
            if mix or (sup and con) or (crit and crit.get("severity") in ("medium", "high")):
                q = (crit or {}).get("follow_up_questions") or []
                if q:
                    gaps.append({"question": q[0], "domain_tags": h.get("domain_tags", []), "spawned_by": h["id"]})
            experiments.append({
                "hypothesis_id": h["id"],
                "design_outline": h.get("suggested_test") or "Compare the outcome with and without the stated condition on matched days.",
                "variables": {"independent": ["stated condition present vs absent"],
                              "dependent": ["planned deep-work tasks completed"],
                              "controls": ["task type", "weekday", "interruption count"]},
                "metrics": ["completion rate", "context switches in the following hour"],
            })
        links = []
        hs = p["hypotheses"]
        for i in range(len(hs)):
            for j in range(i + 1, len(hs)):
                links.append({"source": hs[j]["id"], "target": hs[i]["id"], "type": "ALTERNATIVE_TO"})
        gap_status = []
        tgt = p.get("target") or {}
        if tgt.get("type") == "gap" and any(ev_by_h.get(h["id"]) for h in hs):
            gap_status.append({"node_id": tgt["id"], "new_status": "addressed",
                               "reason": "at least one addressing hypothesis received evidence"})
        return {"attach_evidence": attach, "confidence_updates": updates,
                "status_changes": statuses + gap_status, "links": links, "new_gaps": gaps,
                "experiments": experiments}

    # ------------------------------------------------------- prioritizer
    def _prioritize(self, p: Dict[str, Any]) -> Dict[str, Any]:
        w = p["weights"]
        rel_terms = features(" ".join(p.get("relevance_terms", [])))
        recent_ids = {r["node_id"] for r in p.get("recent_exploration", [])}
        recent_text = " ".join(r.get("text", "") for r in p.get("recent_exploration", []))
        rf = features(recent_text)
        cooldown = int(p.get("cooldown_cycles", 2))
        cycle = int(p.get("cycle", 0))
        scores = []
        for it in p["frontier"]:
            tf = features(it["text"])
            novelty = 1.0 - jaccard(tf, rf) if rf else 1.0
            if it["type"] == "hypothesis":
                conf = float(it.get("confidence", 0.5))
                info = (1.0 - abs(conf - 0.5) * 2.0) * (1.0 if it.get("evidence_count", 0) < 3 else 0.7)
                feas = 0.8 if it.get("suggested_test") else 0.6
            else:
                info = 0.85
                feas = 0.7
            relevance = min(1.0, len(tf & rel_terms) / 3.0) if rel_terms else 0.5
            comp = {"novelty": round(novelty, 4), "info_gain": round(clamp(info), 4),
                    "feasibility": round(feas, 4), "relevance": round(relevance, 4)}
            score = sum(float(w.get(k, 0)) * v for k, v in comp.items())
            lec = it.get("last_explored_cycle")
            cooled = lec is not None and (cycle - int(lec)) <= cooldown
            scores.append({"id": it["id"], "components": comp, "score": round(score, 4),
                           "cooled_down": cooled, "rationale": "weighted sum of novelty, info gain, feasibility, relevance"})
        scores.sort(key=lambda s: (-s["score"], s["id"]))
        return {"scores": scores, "recommended_next": [s["id"] for s in scores if not s["cooled_down"]][:3]}

    def call(self, role: str, system_prompt: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        fn = {"proposer": self._propose, "critic": self._critic, "evidence_scout": self._scout,
              "synthesizer": self._synth, "prioritizer": self._prioritize}.get(role)
        if fn is None:
            raise BackendError("unknown role %s" % role)
        return fn(payload)



ROLE_REQUIRED_LISTS = {
    "proposer": "proposals",
    "critic": "critiques",
    "evidence_scout": "evidence",
    "synthesizer": None,  # any of the synthesizer action lists
    "prioritizer": "scores",
}
SYNTH_LISTS = ("attach_evidence", "confidence_updates", "status_changes", "links", "new_gaps", "experiments")


def validate_role_output(role: str, out: Any) -> Optional[str]:
    """Return None if the payload matches the role's output contract, else a short problem description."""
    if not isinstance(out, dict):
        return "output is not a JSON object"
    if role == "synthesizer":
        present = [k for k in SYNTH_LISTS if k in out]
        if not present:
            return "missing all synthesizer action lists %s" % (SYNTH_LISTS,)
        for k in present:
            if not isinstance(out[k], list):
                return "%s must be a list" % k
        for a in out.get("attach_evidence", []) or []:
            if not isinstance(a, dict) or "hypothesis_id" not in a or "direction" not in a:
                return "attach_evidence items need hypothesis_id and direction"
        for u in out.get("confidence_updates", []) or []:
            if not isinstance(u, dict) or "hypothesis_id" not in u or "new_confidence" not in u:
                return "confidence_updates items need hypothesis_id and new_confidence"
        return None
    key = ROLE_REQUIRED_LISTS.get(role)
    if key is None:
        return None
    if key not in out:
        return "missing key %r" % key
    if not isinstance(out[key], list):
        return "%r must be a list" % key
    if role == "prioritizer":
        for s_ in out[key]:
            if not isinstance(s_, dict) or "id" not in s_ or "score" not in s_:
                return "scores items need id and score"
    if role == "proposer":
        for s_ in out[key]:
            if not isinstance(s_, dict) or not str(s_.get("statement", "")).strip():
                return "proposals items need a statement"
    return None


class OpenAICompatibleBackend(LLMBackend):
    """Chat-completions backend for Ollama or any OpenAI-compatible API (stdlib urllib).

    Environment variables:
      HSWARM_LLM_BASE_URL  default http://127.0.0.1:11434/v1  (Ollama)
      HSWARM_LLM_MODEL     default qwen2.5-coder:14b
      HSWARM_LLM_API_KEY   optional bearer token (never logged)
      HSWARM_LLM_TIMEOUT   seconds, default 120
    Falls back to OfflineHeuristicBackend per call if the request fails or the
    reply is not valid JSON, and records the fallback in self.fallbacks.
    """

    name = "openai-compatible"

    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None,
                 fallback: Optional[LLMBackend] = None):
        self.base_url = (base_url or os.environ.get("HSWARM_LLM_BASE_URL", "http://127.0.0.1:11434/v1")).rstrip("/")
        self.model = model or os.environ.get("HSWARM_LLM_MODEL", "qwen2.5-coder:14b")
        self.timeout = float(os.environ.get("HSWARM_LLM_TIMEOUT", "120"))
        self.fallback = fallback or OfflineHeuristicBackend()
        self.fallbacks: List[Dict[str, str]] = []

    @staticmethod
    def extract_json(text: str) -> Dict[str, Any]:
        text = text.strip()
        fence = chr(96) * 3
        text = re.sub(r"^(?:" + fence + r"|~~~)(?:json)?|(?:" + fence + r"|~~~)$", "", text, flags=re.M).strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start >= 0 and end > start:
                return json.loads(text[start:end + 1])
            raise

    def call(self, role: str, system_prompt: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps({
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        key = os.environ.get("HSWARM_LLM_API_KEY")
        if key:
            headers["Authorization"] = "Bearer " + key
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            out = self.extract_json(content)
            problem = validate_role_output(role, out)
            if problem:
                raise ValueError("malformed %s output: %s" % (role, problem))
            out["_backend"] = "llm"
            return out
        except (urllib.error.URLError, KeyError, ValueError, TypeError, TimeoutError, OSError,
                json.JSONDecodeError) as exc:
            self.fallbacks.append({"role": role, "error": type(exc).__name__ + ": " + str(exc)[:200]})
            out = self.fallback.call(role, system_prompt, payload)
            out["_backend"] = "offline-fallback"
            return out



GENERIC_TERMS = {"deep", "work", "deep_work", "task", "block", "focu", "focus", "plan", "complet", "finish"}


def content_overlap(a: str, b: str) -> float:
    """Share of the hypothesis's distinctive word stems that appear in the result text."""
    ha = {t for t in features(a) if "_" not in t} - GENERIC_TERMS
    hb = {t for t in features(b) if "_" not in t}
    if not ha:
        return 0.0
    return len(ha & hb) / len(ha)


def external_result_to_evidence(h: Dict[str, Any], r: Dict[str, Any]) -> Dict[str, Any]:
    """Turn a search result into an Evidence Scout item, keeping full provenance."""
    excerpt = (r.get("excerpt") or r.get("title") or "").strip()
    direction = r.get("direction") if r.get("direction") in ("supports", "contradicts", "mixed") else None
    item_dir = direction if isinstance(direction, str) else judge_direction(h["statement"], excerpt + " " + r.get("title", ""))
    hf = features(h["statement"])
    rel = len(hf & features(excerpt + " " + r.get("title", ""))) / max(1, len(hf))
    return {
        "hypothesis_id": h["id"],
        "source": r.get("url") or r.get("title") or "external",
        "evidence_type": "literature",
        "direction": item_dir,
        "strength": round(clamp(0.3 + 0.4 * min(1.0, rel * 2)), 3),
        "summary": (r.get("title") + ": " if r.get("title") else "") + excerpt,
        "relevance": round(0.5 + 0.5 * min(1.0, rel * 2), 3),  # external items ranked alongside notes
        "provenance": {
            "url": r.get("url", ""),
            "title": r.get("title", ""),
            "excerpt": excerpt,
            "retrieved_at": r.get("retrieved_at"),
            "method": r.get("method", "external_search"),
            "query": r.get("query", h["statement"]),
            "retrieved_by": "evidence_scout",
            "cache_hit": bool(r.get("cache_hit", False)),
        },
    }


# ============================================================ anti-thrash ===
SEMANTIC_CLUSTER_THRESHOLD = 0.45


def bucket_of(node: Dict[str, Any]) -> str:
    tags = node.get("domain_tags") or []
    return tags[0] if tags else "general"


def on_cooldown(node: Dict[str, Any], cycle: int, cooldown: int) -> bool:
    lec = node.get("last_explored_cycle")
    return lec is not None and (cycle - int(lec)) <= cooldown


def select_target(store: GraphStore, cycle: int) -> Dict[str, Any]:
    """Pick the next gap or open hypothesis.

    Anti-thrash:
      - cooldown: skip nodes explored within the last cooldown_cycles cycles
        (relaxed only if every candidate is cooling down);
      - diversity: among the top diversity_buckets buckets (by best score),
        prefer a bucket not used in the most recent exploration.
    """
    cfg = store.config
    cooldown = int(cfg.anti_thrash.get("cooldown_cycles", 2))
    k_buckets = max(1, int(cfg.anti_thrash.get("diversity_buckets", 3)))
    cands = [g for g in store.nodes_of_type("gap") if g["status"] == "open"]
    cands += [h for h in store.nodes_of_type("hypothesis") if h["status"] == "open" and h.get("priority_score", 0) > 0]
    info: Dict[str, Any] = {"candidates": len(cands), "cooldown_relaxed": False}
    if not cands:
        return {"target": None, "info": info}
    fresh = [c for c in cands if not on_cooldown(c, cycle, cooldown)]
    if not fresh:
        fresh = cands
        info["cooldown_relaxed"] = True
    # semantic diversity: penalize candidates that are similar (per the active index)
    # to items explored in the last cooldown window.
    recent_texts = []
    exploration = store.state.get("exploration_log", [])
    if store.state.get("history_archive") is not None and (
            not exploration or cycle - int(exploration[0]["cycle"]) <= max(1, cooldown)):
        exploration = store.history("exploration_log")
    for r in exploration:
        if cycle - int(r["cycle"]) <= max(1, cooldown):
            n = store.state["nodes"].get(r["node_id"])
            if n:
                recent_texts.append(n.get("question") or n.get("statement") or "")
    penalties: Dict[str, float] = {}
    adjusted: Dict[str, float] = {}
    for c in fresh:
        text = c.get("question") or c.get("statement") or ""
        sim = max([store.index.similarity(text, t) for t in recent_texts] or [0.0])
        penalties[c["id"]] = round(sim, 4)
        adjusted[c["id"]] = float(c.get("priority_score", 0)) * (1.0 - 0.5 * sim)
    fresh.sort(key=lambda c: (-adjusted[c["id"]], c["id"]))
    info["semantic_similarity_to_recent"] = penalties
    info["embed_backend"] = getattr(store, "embed_backend", getattr(store.index, "name", "jaccard"))
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    semantic = getattr(store.index, "name", "jaccard") != "jaccard"
    reps: List[Tuple[str, str]] = []  # (bucket label, representative text) for semantic clusters
    for c in fresh:
        if semantic:
            text = c.get("question") or c.get("statement") or ""
            label = None
            for lab, rep in reps:
                if store.index.similarity(text, rep) >= SEMANTIC_CLUSTER_THRESHOLD:
                    label = lab
                    break
            if label is None:
                label = "sem:" + c["id"]
                reps.append((label, text))
            buckets.setdefault(label, []).append(c)
        else:
            buckets.setdefault(bucket_of(c), []).append(c)
    info["bucketing"] = "semantic" if semantic else "tag"
    ranked_buckets = sorted(buckets, key=lambda b: (-adjusted[buckets[b][0]["id"]], b))[:k_buckets]
    log = store.state.get("exploration_log", [])
    last_bucket = log[-1]["bucket"] if log else None
    chosen_bucket = ranked_buckets[0]
    if last_bucket in ranked_buckets and len(ranked_buckets) > 1:
        for b in ranked_buckets:
            if b != last_bucket:
                chosen_bucket = b
                break
        info["diversity_shift"] = {"from": ranked_buckets[0], "to": chosen_bucket}
    target = buckets[chosen_bucket][0]
    info.update({"eligible": len(fresh), "buckets_considered": ranked_buckets, "chosen_bucket": chosen_bucket})
    return {"target": target, "info": info}


def evidence_direction_counts(store: GraphStore, hypothesis_id: str) -> Tuple[int, int]:
    """(supporting_count, contradicting_count) over evidence attached to a hypothesis."""
    ev = store.evidence_for(hypothesis_id)
    return (sum(1 for e in ev if e.get("direction") == "supports"),
            sum(1 for e in ev if e.get("direction") == "contradicts"))


def canonical_hypothesis_status(store: GraphStore, hypothesis_id: str) -> Dict[str, Any]:
    """Deterministic hypothesis status from graph state and domain status thresholds.

    blocked   if any critique on the hypothesis has severity == "blocking"
    supported if confidence >= supported threshold AND supporting > contradicting
    weakened  if confidence <= weakened threshold OR contradicting > supporting
    open      otherwise
    """
    h = store.get(hypothesis_id)
    cfg = store.config
    th = (cfg.status_thresholds if cfg else None) or {}
    sup_th = float(th.get("supported", 0.65))
    weak_th = float(th.get("weakened", 0.40))
    sup, con = evidence_direction_counts(store, hypothesis_id)
    conf = float(h.get("confidence", 0.5))
    blocking = [c["id"] for c in store.critiques_for(hypothesis_id) if c.get("severity") == "blocking"]
    if blocking:
        status, why = "blocked", "blocking critique(s) " + ", ".join(blocking)
    elif conf >= sup_th and sup > con:
        status, why = "supported", "confidence %.2f >= %.2f and supporting > contradicting" % (conf, sup_th)
        gate = proof_criteria_gate(store, hypothesis_id)
        if not gate["ok"]:
            status, why = "open", "pre-commitment gate: " + gate["reason"]
    elif conf <= weak_th or con > sup:
        status, why = "weakened", "confidence %.2f <= %.2f or contradicting > supporting" % (conf, weak_th)
    else:
        status, why = "open", "no threshold or evidence-balance rule triggered"
    return {"status": status, "reason": why, "confidence": conf, "supporting": sup, "contradicting": con,
            "blocking_critiques": blocking}


# =================================================================== loop ===
class Swarm:
    def __init__(self, store: GraphStore, backend: Optional[LLMBackend] = None, external_search=None,
                 search_adapter=None):
        self.store = store
        self.backend = backend or OfflineHeuristicBackend()
        self.external_search = external_search  # optional callable(hypothesis) -> list of evidence items
        self.search_adapter = search_adapter  # optional CachedSearchAdapter
        self.cycles_dir = os.path.join(store.data_dir, "cycles")
        self.trace_path = os.path.join(store.data_dir, "trace.log")

    def _call(self, role: str, system_prompt: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Call a role and remember which backend actually answered (llm / offline / offline-fallback)."""
        try:
            out = self.backend.call(role, system_prompt, payload)
            problem = validate_role_output(role, out) if self.backend.name != "offline" else None
        except Exception as exc:  # backend bug or transport error that escaped
            out, problem = None, type(exc).__name__ + ": " + str(exc)[:160]
        if problem:
            self._log("[warn] %s output invalid (%s); using offline backend for this role" % (role, problem))
            out = OfflineHeuristicBackend().call(role, system_prompt, payload)
            out["_backend"] = "offline-fallback"
        rejected = guard_agent_proof_fields(self.store, role, out)
        if rejected:
            self.proof_guard_log = getattr(self, "proof_guard_log", [])
            self.proof_guard_log.extend(rejected)
            for r in rejected:
                self._log("[warn] proof-criteria guard: %s" % r["reason"])
        used = out.get("_backend") or ("offline" if self.backend.name == "offline" else self.backend.name)
        if used == "openai-compatible":
            used = "llm"
        self.role_backends[role] = used
        return out

    def _log(self, msg: str) -> None:
        os.makedirs(self.store.data_dir, exist_ok=True)
        # append-only log; if a write fails partway, remove the partial line
        data = (msg + "\n").encode("utf-8")
        with open(self.trace_path, "a+b") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            try:
                fh.write(data)
                fh.flush()
            except BaseException:
                try:
                    fh.truncate(size)
                    fh.flush()
                except OSError:
                    pass
                raise

    def _scout_with_external(self, s_in: Dict[str, Any]) -> Dict[str, Any]:
        """Run the Evidence Scout, then merge external search items so the per-hypothesis
        cap on note sentences cannot crowd them out. External items keep their provenance."""
        base_in = dict(s_in, external_results=[])
        out = self._call("evidence_scout", self._prompt("evidence_scout"), base_in)
        by_h = {e.get("hypothesis_id"): e for e in out.get("evidence", []) or [] if isinstance(e, dict)}
        for ext in s_in.get("external_results", []):
            hid = ext.get("hypothesis_id")
            if hid not in by_h:
                by_h[hid] = {"hypothesis_id": hid, "items": []}
                out.setdefault("evidence", []).append(by_h[hid])
            item = {k: v for k, v in ext.items() if k != "hypothesis_id"}
            if not any(i.get("source") == item.get("source") and i.get("summary") == item.get("summary")
                       for i in by_h[hid]["items"]):
                by_h[hid]["items"].append(item)
        out["notes"] = "local + external"
        return out

    def _proposal_bank(self) -> List[Dict[str, Any]]:
        try:
            with open(self.store.config_path, encoding="utf-8") as fh:
                return json.load(fh).get("proposal_bank", []) or []
        except (OSError, ValueError):
            return []

    def _prompt(self, role: str) -> str:
        return prompts.render(role, prompts.template_variables(self.store.config))

    def run_cycle(self) -> Dict[str, Any]:
        with self.store.deferred_saves():
            return self._run_cycle()

    def _run_cycle(self) -> Dict[str, Any]:
        st = self.store
        self.proof_guard_log = []
        st.sync_from_markdown()  # read user-written proof criteria before the loop looks for evidence
        st.state["cycle"] = st.cycle + 1
        cycle = st.cycle
        st.save()
        trace: Dict[str, Any] = {"cycle": cycle, "started_at": now_iso(), "backend": self.backend.name, "steps": {},
                                 "backend_used": {},
                                 "embed_backend": getattr(st, "embed_backend", getattr(st.index, "name", "jaccard"))}
        self.role_backends: Dict[str, str] = {}
        self._log("=== cycle %d start (%s) backend=%s ===" % (cycle, trace["started_at"], self.backend.name))

        # ---- step 1: select target
        sel = select_target(st, cycle)
        target = sel["target"]
        trace["steps"]["1_select"] = {"selection": sel["info"],
                                      "target": {"id": target["id"], "type": target["type"],
                                                 "text": target.get("question") or target.get("statement")} if target else None}
        if target is None:
            self._log("[1] no open frontier items; cycle ends")
            trace["ended"] = "no_frontier"
            return self._finish(trace)
        st.mark_explored(target["id"], sel["info"].get("chosen_bucket") or bucket_of(target))
        self._log("[1] target %s (%s, bucket=%s): %s" % (target["id"], target["type"], bucket_of(target),
                                                     target.get("question") or target.get("statement")))

        related = st.read_related_nodes(target["id"], depth=1)
        corpus = st.load_notes()
        cfg = st.config

        # ---- step 2a: proposer
        p_in = {
            "cycle": cycle,
            "target": dict({k: target.get(k) for k in ("id", "type", "question", "context", "statement", "domain_tags",
                                                  "key_assumptions", "predicted_outcome", "addresses_gap")},
                           **({"proof_criteria": target.get("proof_criteria", ""),
                               "proof_criteria_locked": bool(target.get("proof_criteria_locked", False)),
                               "review_by": target.get("review_by", "")} if target["type"] == "hypothesis" else {})),
            "related_nodes": [{"id": n["id"], "type": n["type"], "statement": n.get("statement") or n.get("question"),
                               "status": n.get("status")} for n in related["nodes"]],
            "existing_hypotheses": [{"id": h["id"], "statement": h["statement"],
                                     "proof_criteria": h.get("proof_criteria", ""),
                                     "proof_criteria_locked": bool(h.get("proof_criteria_locked", False))}
                                    for h in st.nodes_of_type("hypothesis")],
            **_user_proof_payload(st.nodes_of_type("hypothesis")),
            "initial_concepts": cfg.initial_concepts,
            "corpus": corpus,
            "max_new": cfg.max_new_hypotheses_per_cycle,
            "novelty_threshold": cfg.anti_thrash.get("novelty_threshold"),
            "proposal_bank": self._proposal_bank(),
        }
        p_out = self._call("proposer", self._prompt("proposer"), p_in)
        accepted, rejected = [], []
        for prop in p_out.get("proposals", [])[: cfg.max_new_hypotheses_per_cycle]:
            stmt = str(prop.get("statement", "")).strip()
            if MEDICAL_TERMS.search(stmt):
                rejected.append({"statement": stmt, "reason": "out-of-scope medical/dosing/treatment content"})
                continue
            parents = list(prop.get("parent_ids") or [])
            if target["type"] == "hypothesis" and target["id"] not in parents:
                parents.append(target["id"])
            gap_id = prop.get("addresses_gap") or (target["id"] if target["type"] == "gap" else target.get("addresses_gap"))
            try:
                h = st.propose_hypothesis(
                    stmt, key_assumptions=prop.get("key_assumptions"), predicted_outcome=prop.get("predicted_outcome", ""),
                    domain_tags=prop.get("domain_tags"), parent_ids=parents, addresses_gap=gap_id,
                    suggested_test=prop.get("suggested_test", ""), relation=prop.get("relation", "REFINES"))
                accepted.append(h["id"])
            except NoveltyRejected as exc:
                rejected.append({"statement": stmt, "reason": str(exc), "similar_id": exc.similar_id})
        for g in p_out.get("new_gaps", []) or []:
            st.add_gap(g.get("question", ""), domain_tags=g.get("domain_tags"), spawned_by=target["id"])
        # a gap whose candidate hypotheses all duplicate existing ones is covered by those hypotheses
        covered_by = []
        if target["type"] == "gap" and not accepted:
            gtext = target.get("question", "") + " " + (target.get("context") or "")
            scored = [(len(features(r["statement"]) & features(gtext)), r.get("similar_id")) for r in rejected if r.get("similar_id")]
            best = max([n for n, _ in scored] or [0])
            for n, sid in scored:  # only duplicates that match the gap about as well as the best one
                if sid not in covered_by and n >= 3 and n >= 0.75 * best:
                    covered_by.append(sid)
                    st.add_edge(sid, target["id"], "ADDRESSES_GAP")
            if covered_by:
                st.change_status(target["id"], "addressed",
                                 reason="candidate hypotheses duplicate existing " + ", ".join(covered_by))
                self._log("[2a] gap %s already covered by %s; marked addressed" % (target["id"], covered_by))
        trace["steps"]["2a_proposer"] = {"proposed": len(p_out.get("proposals", [])), "accepted": accepted,
                                         "rejected": rejected, "gap_covered_by_existing": covered_by,
                                         "backend": p_out.get("_backend", self.backend.name)}
        self._log("[2a] proposer: %d proposed, accepted %s, rejected %d" % (
            len(p_out.get("proposals", [])), accepted, len(rejected)))
        for r in rejected:
            self._log("     rejected: %s (%s)" % (r["statement"][:90], r["reason"]))

        hyps = [st.get(h) for h in accepted]
        if target["type"] == "hypothesis":
            hyps = [target] + hyps  # re-evaluate the explored hypothesis with fresh evidence too

        # ---- step 2b: critic
        c_in = {"cycle": cycle, "hypotheses": [dict({k: h.get(k) for k in ("id", "statement", "key_assumptions",
                                                                        "predicted_outcome", "suggested_test")},
                                                   proof_criteria=h.get("proof_criteria", ""),
                                                   proof_criteria_locked=bool(h.get("proof_criteria_locked", False)),
                                                   review_by=h.get("review_by", "")) for h in hyps],
                **_user_proof_payload(st.nodes_of_type("hypothesis")),
                "related_nodes": p_in["related_nodes"], "constraints": cfg.constraints}
        c_out = self._call("critic", self._prompt("critic"), c_in) if hyps else {"critiques": []}
        critiques = []
        valid_ids = {h["id"] for h in hyps}
        for c in c_out.get("critiques", []) or []:
            if c.get("hypothesis_id") in valid_ids:
                rec = st.add_critique(c["hypothesis_id"], {k: v for k, v in c.items() if k != "hypothesis_id"})
                critiques.append(rec)
        trace["steps"]["2b_critic"] = [{"id": c["id"], "hypothesis_id": c["hypothesis_id"], "severity": c.get("severity"),
                                        "confidence_adjustment": c.get("confidence_adjustment"),
                                        "verdict": c.get("verdict")} for c in critiques]
        self._log("[2b] critic: %d critiques %s" % (len(critiques), [(c["id"], c["hypothesis_id"], c.get("severity")) for c in critiques]))

        # ---- step 3: evidence scout
        external = []
        if self.external_search:
            for h in hyps:
                external.extend(self.external_search(h) or [])
        search_log = []
        if self.search_adapter is not None:
            for h in hyps:
                for r in self.search_adapter.search(h["statement"], limit=2):
                    item = external_result_to_evidence(h, r)
                    if content_overlap(h["statement"], item["summary"]) < 0.2:
                        continue  # loosely related external hit; do not attach as evidence
                    external.append(item)
                    search_log.append({"hypothesis_id": h["id"], "url": r.get("url"), "title": r.get("title"),
                                       "cache_hit": r.get("cache_hit", False)})
        s_in = {"cycle": cycle, "hypotheses": [{"id": h["id"], "statement": h["statement"],
                                                 "predicted_outcome": h.get("predicted_outcome", "")} for h in hyps],
                "corpus": corpus, "external_results": external}
        if external and hyps:
            s_out = self._scout_with_external(s_in)
        else:
            s_out = self._call("evidence_scout", self._prompt("evidence_scout"), s_in) if hyps else {"evidence": []}
        trace["steps"]["3_evidence_scout"] = {"corpus_files": [n["source"] for n in corpus],
                                              "external_search": {"provider": self.search_adapter.provider.name if self.search_adapter else "none",
                                                                  "results": search_log},
                                              "results": [{"hypothesis_id": e.get("hypothesis_id"),
                                                           "items": [{"source": i.get("source"), "direction": i.get("direction"),
                                                                      "strength": i.get("strength"), "summary": i.get("summary")}
                                                                     for i in e.get("items", [])]}
                                                          for e in s_out.get("evidence", []) or []]}
        self._log("[3] evidence scout: %s" % [(e.get("hypothesis_id"), len(e.get("items", []))) for e in s_out.get("evidence", []) or []])

        # ---- step 4: synthesizer (proposes), runtime (validates + applies)
        y_in = {"cycle": cycle, "target": {"id": target["id"], "type": target["type"]},
                "hypotheses": [{"id": h["id"], "statement": h["statement"], "confidence": h["confidence"],
                                "status": h["status"], "domain_tags": h.get("domain_tags", []),
                                "suggested_test": h.get("suggested_test", ""),
                                "proof_criteria": h.get("proof_criteria", ""),
                                "proof_criteria_locked": bool(h.get("proof_criteria_locked", False)),
                                "review_by": h.get("review_by", "")} for h in hyps],
                **_user_proof_payload(st.nodes_of_type("hypothesis")),
                "critiques": critiques, "evidence": s_out.get("evidence", []),
                "existing_evidence": [{"hypothesis_id": h["id"], "source": e["source"], "summary": e["summary"]}
                                      for h in hyps for e in st.evidence_for(h["id"])],
                "supported_threshold": cfg.status_thresholds.get("supported", 0.65),
                "weakened_threshold": cfg.status_thresholds.get("weakened", 0.40)}
        y_out = self._call("synthesizer", self._prompt("synthesizer"), y_in)
        applied = self._apply_synthesis(y_out, hyps, critiques, cycle, target=target)
        trace["steps"]["4_synthesizer"] = applied
        self._log("[4] synthesizer: attached %d evidence, %d confidence updates, statuses %s, new gaps %s, experiments %s" % (
            len(applied["evidence_attached"]), len(applied["confidence_updates"]),
            [(s["node_id"], s["new_status"]) for s in applied["status_changes"]], applied["new_gaps"], applied["experiments"]))

        # ---- step 5: prioritizer
        frontier = []
        for g in st.nodes_of_type("gap"):
            if g["status"] == "open":
                frontier.append({"id": g["id"], "type": "gap", "text": g["question"], "domain_tags": g.get("domain_tags", []),
                                 "last_explored_cycle": g.get("last_explored_cycle")})
        for h in st.nodes_of_type("hypothesis"):
            if h["status"] in ("open", "supported", "weakened"):
                frontier.append({"id": h["id"], "type": "hypothesis", "text": h["statement"], "confidence": h["confidence"],
                                 "status": h["status"], "evidence_count": len(st.evidence_for(h["id"])),
                                 "suggested_test": h.get("suggested_test", ""), "domain_tags": h.get("domain_tags", []),
                                 "last_explored_cycle": h.get("last_explored_cycle"),
                                 "proof_criteria": h.get("proof_criteria", ""),
                                 "proof_criteria_locked": bool(h.get("proof_criteria_locked", False)),
                                 "review_by": h.get("review_by", "")})
        recent = []
        for r in st.state.get("exploration_log", [])[-3:]:
            n = st.state["nodes"].get(r["node_id"], {})
            recent.append(dict(r, text=n.get("question") or n.get("statement") or ""))
        z_in = {"cycle": cycle, "frontier": frontier, "recent_exploration": recent,
                "relevance_terms": cfg.relevance_terms + cfg.initial_concepts, "weights": cfg.relevance_weights,
                "cooldown_cycles": cfg.anti_thrash.get("cooldown_cycles", 2),
                "diversity_buckets": cfg.anti_thrash.get("diversity_buckets", 3)}
        z_out = self._call("prioritizer", self._prompt("prioritizer"), z_in)
        frontier_ids = {f["id"] for f in frontier}
        scored = []
        for s in z_out.get("scores", []) or []:
            if s.get("id") in frontier_ids:
                n = st.get(s["id"])
                n["priority_score"] = round(clamp(float(s.get("score", 0))), 4)
                n["priority_breakdown"] = s.get("components", {})
                scored.append({"id": s["id"], "score": n["priority_score"], "components": n["priority_breakdown"],
                               "cooled_down": s.get("cooled_down", False)})
        st.save()
        scored.sort(key=lambda x: (-x["score"], x["id"]))
        trace["steps"]["5_prioritizer"] = {"weights": cfg.relevance_weights, "scores": scored,
                                           "recommended_next": z_out.get("recommended_next", [])}
        self._log("[5] prioritizer: %s" % [(s["id"], s["score"]) for s in scored])
        return self._finish(trace)

    def _apply_synthesis(self, y: Dict[str, Any], hyps: List[Dict[str, Any]], critiques: List[Dict[str, Any]],
                         cycle: int, target: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        st = self.store
        valid = {h["id"] for h in hyps}
        crit_ids = {c["id"] for c in critiques}
        attached: Dict[str, List[str]] = {}
        attached_log = []
        ref_index: Dict[int, Tuple[str, str]] = {}  # position in attach_evidence -> (evidence id, hypothesis id)
        for i, a in enumerate(y.get("attach_evidence", []) or []):
            hid = a.get("hypothesis_id")
            if hid not in valid or a.get("direction") not in ("supports", "contradicts", "mixed"):
                continue
            try:
                ev = st.attach_evidence(hid, source=str(a.get("source", "")), direction=a["direction"],
                                        strength=float(a.get("strength", 0.5)), summary=str(a.get("summary", "")),
                                        evidence_type=a.get("evidence_type", "note"), provenance=a.get("provenance") or {})
            except Exception as exc:  # invalid item: skip, keep cycle alive
                attached_log.append({"skipped": a.get("summary", "")[:80], "error": str(exc)})
                continue
            attached.setdefault(hid, [])
            if ev["id"] not in attached[hid]:
                attached[hid].append(ev["id"])
            ref_index[i] = (ev["id"], hid)
            rec = {"evidence_id": ev["id"], "hypothesis_id": hid, "direction": ev["direction"],
                   "strength": ev["strength"], "source": ev["source"]}
            pw = list(ev.get("provenance_warnings") or [])
            if pw:
                rec["provenance_warnings"] = pw
                self._log("[warn] provenance %s (%s): %s" % (ev["id"], hid, "; ".join(pw)))
            attached_log.append(rec)
        updates_log = []
        for u in y.get("confidence_updates", []) or []:
            hid = u.get("hypothesis_id")
            if hid not in valid:
                continue
            ids = attached.get(hid, [])
            refs = u.get("evidence_refs")
            # evidence_refs are positions in the synthesizer's attach_evidence list (global across
            # hypotheses). Resolve them through the attach order, and only keep evidence that
            # belongs to this hypothesis, so provenance never drops or borrows items.
            ev_ids = []
            if isinstance(refs, list):
                for r in refs:
                    if isinstance(r, bool) or not isinstance(r, int):
                        continue
                    hit = ref_index.get(r)
                    if hit and hit[1] == hid and hit[0] not in ev_ids:
                        ev_ids.append(hit[0])
            if not ev_ids:
                explicit = [e for e in (u.get("evidence_ids") or []) if isinstance(e, str)
                            and st.state["nodes"].get(e, {}).get("type") == "evidence"
                            and hid in st.state["nodes"][e].get("hypothesis_ids", [])]
                ev_ids = explicit or ids
            cids = [c for c in (u.get("critique_ids") or []) if c in crit_ids]
            if not cids:
                cids = [c["id"] for c in critiques if c["hypothesis_id"] == hid]
            try:
                new = float(u.get("new_confidence"))
            except (TypeError, ValueError):
                continue
            h = st.update_confidence(hid, clamp(new, 0.05, 0.95), reason=str(u.get("reason") or "synthesizer update"),
                                     evidence_ids=ev_ids, critique_ids=cids)
            t = h["evidence_trail"][-1]
            updates_log.append({"hypothesis_id": hid, "previous": t["previous"], "new": t["new"], "reason": t["reason"],
                                "evidence_ids": t["evidence_ids"], "critique_ids": t["critique_ids"]})
        status_log = []
        status_overrides = []
        # Non-hypothesis status changes (gaps, experiments) are applied as proposed, as before.
        proposed_h: Dict[str, Dict[str, Any]] = {}
        for s in y.get("status_changes", []) or []:
            nid = s.get("node_id")
            n = st.state["nodes"].get(nid)
            if not n:
                continue
            if n["type"] == "hypothesis":
                if nid in valid and nid not in proposed_h:
                    proposed_h[nid] = s
                continue
            try:
                st.change_status(nid, s.get("new_status"), reason=str(s.get("reason", "")))
                status_log.append({"node_id": nid, "new_status": n["status"], "reason": s.get("reason", "")})
            except Exception:
                continue
        # Gap rule (as before): a targeted gap is addressed once an addressing hypothesis has evidence.
        if target is not None and target.get("type") == "gap":
            g = st.state["nodes"].get(target["id"])
            if g and g.get("status") == "open":
                addressing = [h["id"] for h in st.nodes_of_type("hypothesis")
                              if h.get("addresses_gap") == g["id"] and st.evidence_for(h["id"])]
                addressing += [e["source"] for e in st.edges_for(g["id"])
                               if e.get("type") == "ADDRESSES_GAP" and e.get("target") == g["id"]
                               and st.state["nodes"].get(e["source"], {}).get("type") == "hypothesis"
                               and st.evidence_for(e["source"]) and e["source"] not in addressing]
                if addressing:
                    st.change_status(g["id"], "addressed",
                                     reason="addressing hypothesis with evidence: " + ", ".join(addressing))
                    if not any(x["node_id"] == g["id"] for x in status_log):
                        status_log.append({"node_id": g["id"], "new_status": "addressed",
                                           "reason": "runtime: addressing hypothesis has evidence"})
        # Hypothesis statuses are computed by the runtime, never taken from the model.
        touched = [hid for hid in valid]
        for hid in sorted(touched):
            h = st.get(hid)
            canon = canonical_hypothesis_status(st, hid)
            enforced = canon["status"]
            prop = proposed_h.get(hid)
            proposed = prop.get("new_status") if prop else None
            before = h.get("status")
            counts = "+%d/-%d" % (canon["supporting"], canon["contradicting"])
            if before != enforced:
                st.change_status(hid, enforced, reason="runtime rule: " + canon["reason"])
            entry = {"node_id": hid, "new_status": enforced, "reason": "runtime rule: " + canon["reason"],
                     "model_proposed": proposed, "previous_status": before}
            if proposed is not None and proposed != enforced:
                msg = "status override %s: model proposed %s, runtime enforced %s (conf=%.2f, %s)" % (
                    hid, proposed, enforced, canon["confidence"], counts)
                self._log("[warn] " + msg)
                h.setdefault("status_history", []).append({
                    "at": now_iso(), "cycle": cycle, "from": before, "to": enforced,
                    "reason": msg, "override": True, "model_proposed": proposed, "runtime_enforced": enforced,
                    "confidence": round(canon["confidence"], 4), "supporting": canon["supporting"],
                    "contradicting": canon["contradicting"]})
                entry["override"] = msg
                status_overrides.append({"hypothesis_id": hid, "model_proposed": proposed,
                                         "runtime_enforced": enforced, "confidence": round(canon["confidence"], 4),
                                         "supporting": canon["supporting"], "contradicting": canon["contradicting"],
                                         "message": msg})
            if before != enforced or entry.get("override") or proposed is not None:
                status_log.append(entry)
        st.save()
        links_log = []
        for l in y.get("links", []) or []:
            if l.get("type") in EDGE_TYPES and l.get("source") in st.state["nodes"] and l.get("target") in st.state["nodes"]:
                e = st.add_edge(l["source"], l["target"], l["type"])
                links_log.append({"source": e["source"], "type": e["type"], "target": e["target"]})
        gaps_log = []
        for g in y.get("new_gaps", []) or []:
            ng = st.add_gap(g.get("question", ""), context="spawned in cycle %d" % cycle, domain_tags=g.get("domain_tags"),
                            priority_score=0.5, spawned_by=g.get("spawned_by"))
            if ng:
                gaps_log.append(ng["id"])
        exp_log = []
        for x in y.get("experiments", []) or []:
            if x.get("hypothesis_id") in valid:
                ex = st.add_experiment(x["hypothesis_id"], x.get("design_outline", ""), x.get("variables"), x.get("metrics"))
                exp_log.append(ex["id"])
                h = st.get(x["hypothesis_id"])
                if not h.get("suggested_test"):
                    h["suggested_test"] = ex["design_outline"]
        st.save()
        return {"evidence_attached": attached_log, "confidence_updates": updates_log, "status_changes": status_log,
                "status_overrides": status_overrides,
                "links": links_log, "new_gaps": gaps_log, "experiments": exp_log}

    def _finish(self, trace: Dict[str, Any]) -> Dict[str, Any]:
        trace["finished_at"] = now_iso()
        if getattr(self, "proof_guard_log", None):
            trace["proof_criteria_guard"] = list(self.proof_guard_log)
        trace["backend_used"] = dict(getattr(self, "role_backends", {}))
        for role, used in trace["backend_used"].items():
            self._log("[backend] %s -> backend_used=%s" % (role, used))
        os.makedirs(self.cycles_dir, exist_ok=True)
        path = os.path.join(self.cycles_dir, "cycle-%04d.json" % trace["cycle"])
        _atomic_write(path, json.dumps(trace, indent=2, ensure_ascii=False))
        harvest = write_harvest(self.store)
        trace["harvest_top"] = [{"rank": h["rank"], "id": h["id"], "confidence": h["confidence"]}
                                for h in harvest["hypotheses"][:5]]
        _atomic_write(path, json.dumps(trace, indent=2, ensure_ascii=False))
        self._log("=== cycle %d end; harvest top: %s ===" % (trace["cycle"], trace["harvest_top"]))
        return trace

    def run(self, cycles: int = 1, interval: Optional[float] = None, continuous: bool = False) -> List[Dict[str, Any]]:
        traces = []
        n = 0
        try:
            while continuous or n < cycles:
                traces.append(self.run_cycle())
                n += 1
                if interval and (continuous or n < cycles):
                    time.sleep(interval)
        except KeyboardInterrupt:
            self._log("stopped by user after %d cycle(s)" % n)
        return traces

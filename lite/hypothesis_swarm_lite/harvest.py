"""Harvest: ranked leads for human review, as JSON and Markdown."""
from __future__ import annotations

import json
import os
from .graph_store import _atomic_write  # noqa: E402
from typing import Any, Dict, List

STATUS_ORDER = {"supported": 0, "open": 1, "weakened": 2, "blocked": 3}


def _trail_summary(trail: List[Dict[str, Any]]) -> str:
    parts = []
    for e in trail:
        if e.get("previous") is None:
            parts.append("prior %.2f" % e.get("new", 0.5))
        else:
            refs = ",".join(e.get("evidence_ids", []) + e.get("critique_ids", [])) or "no refs"
            parts.append("c%s %.2f->%.2f [%s]" % (e.get("cycle"), e.get("previous"), e.get("new"), refs))
    return "; ".join(parts)


def _ev_item(e: Dict[str, Any]) -> Dict[str, Any]:
    item = {"id": e["id"], "source": e["source"], "strength": e["strength"], "summary": e["summary"]}
    if e.get("provenance_warnings"):
        item["provenance_warnings"] = list(e["provenance_warnings"])
    return item


def _grounded(e: Dict[str, Any]) -> bool:
    prov = e.get("provenance") or {}
    has_src = bool(str(prov.get("excerpt") or "").strip() or str(prov.get("title") or "").strip())
    return has_src and not e.get("provenance_warnings")


def _linked_gaps(store, h: Dict[str, Any]) -> List[Dict[str, Any]]:
    ids = []
    if h.get("addresses_gap"):
        ids.append(h["addresses_gap"])
    for e in store.edges_for(h["id"]):
        for other in (e["source"], e["target"]):
            if other != h["id"] and other not in ids:
                ids.append(other)
    gaps = []
    for gid in ids:
        g = store.state["nodes"].get(gid)
        if g and g.get("type") == "gap":
            gaps.append(g)
    return gaps


def progress_assessment(store, h: Dict[str, Any], today=None) -> Dict[str, Any]:
    """Explain whether a hypothesis is stalled / lacks evidence and what would unlock it."""
    from .graph_store import proof_criteria_gate
    from .obsidian_notes import review_status
    ev = store.evidence_for(h["id"])
    grounded_sup = [e for e in ev if e.get("direction") == "supports" and _grounded(e)]
    cycle = int(store.cycle)
    pc = str(h.get("proof_criteria") or "")
    locked = bool(h.get("proof_criteria_locked", False)) and bool(pc)
    gate = proof_criteria_gate(store, h["id"])
    last_ev_cycle = None
    for e in ev:
        c = (e.get("provenance") or {}).get("attached_cycle")
        if isinstance(c, int):
            last_ev_cycle = c if last_ev_cycle is None else max(last_ev_cycle, c)
    created_cycle = None
    for t in store.full_evidence_trail(h["id"]) or []:
        if t.get("previous") is None and isinstance(t.get("cycle"), int):
            created_cycle = t["cycle"]
            break
    if created_cycle is None:
        created_cycle = 0
    reasons = []
    insufficient = False
    if not ev:
        insufficient = True
        reasons.append("no evidence attached")
    elif not grounded_sup and h["status"] != "supported":
        insufficient = True
        reasons.append("no grounded supporting evidence" if not any(e.get("direction") == "supports" for e in ev)
                       else "supporting evidence is ungrounded (provenance warnings or no stored excerpt)")
    if locked and not gate["ok"]:
        insufficient = True
        reasons.append(gate["reason"])
    stalled = False
    if h["status"] != "supported":
        idle_since = last_ev_cycle if last_ev_cycle is not None else created_cycle
        idle = cycle - int(idle_since)
        if insufficient and idle >= 1:
            stalled = True
            reasons.append("no new evidence for %d cycle(s)" % idle)
        elif idle >= 2:
            stalled = True
            reasons.append("no new evidence for %d cycle(s)" % idle)
        if h["status"] == "blocked":
            stalled = True
            reasons.append("blocked by a blocking critique")
    rb = str(h.get("review_by") or "")
    rb_state = review_status(rb, today)
    if rb_state == "overdue" and h["status"] != "supported":
        stalled = True
        reasons.append("review_by %s is overdue" % rb)
    missing = ""
    if stalled or insufficient:
        if locked and not gate["ok"]:
            missing = "Grounded supporting evidence that addresses the locked proof criteria: %s" % pc
        else:
            gaps = [g for g in _linked_gaps(store, h) if g.get("status") == "open"] or _linked_gaps(store, h)
            if gaps:
                missing = "Evidence answering linked gap %s: %s" % (gaps[0]["id"], gaps[0].get("question", ""))
            elif h.get("suggested_test"):
                missing = "Result of the suggested next test: %s" % h["suggested_test"]
            else:
                missing = "A grounded observation or measurement that bears on this hypothesis."
    flags = []
    if stalled:
        flags.append("stalled")
    if insufficient:
        flags.append("insufficient_evidence")
    return {
        "stalled": stalled,
        "insufficient_evidence": insufficient,
        "progress_flags": flags,
        "stall_reason": "; ".join(dict.fromkeys(reasons)) if (stalled or insufficient) else "",
        "missing_artifact": missing,
        "proof_criteria": pc,
        "proof_criteria_locked": bool(h.get("proof_criteria_locked", False)),
        "proof_criteria_badge": ("locked" if locked else ("unlocked" if pc else "none")),
        "proof_criteria_gate": {"passed": gate["ok"], "reason": gate["reason"],
                                "evidence_ids": gate.get("evidence_ids", [])} if gate.get("applies") else None,
        "review_by": rb,
        "review_status": rb_state,
    }


def build_harvest(store, limit: int = 10, include_blocked: bool = False) -> Dict[str, Any]:
    rows = []
    for h in store.nodes_of_type("hypothesis"):
        if h["status"] == "blocked" and not include_blocked:
            continue
        ev = store.evidence_for(h["id"])
        sup = [e for e in ev if e["direction"] == "supports"]
        con = [e for e in ev if e["direction"] == "contradicts"]
        mix = [e for e in ev if e["direction"] == "mixed"]
        exps = [x for x in store.nodes_of_type("experiment") if x["hypothesis_id"] == h["id"]]
        own_test = h.get("suggested_test") or (exps[0]["design_outline"] if exps else "")
        next_test = own_test or "Design a small comparison test."
        # ranking: status tier, then priority, then confidence, then evidence balance
        balance = sum(e["strength"] for e in sup) - sum(e["strength"] for e in con)
        rows.append({
            "id": h["id"],
            "statement": h["statement"],
            "status": h["status"],
            "confidence": round(float(h["confidence"]), 4),
            "priority_score": round(float(h.get("priority_score", 0)), 4),
            "priority_breakdown": h.get("priority_breakdown", {}),
            "confidence_trail_summary": _trail_summary(store.full_evidence_trail(h["id"])),
            "confidence_trail": store.full_evidence_trail(h["id"]),
            "evidence_summary": {
                "supporting": len(sup), "contradicting": len(con), "mixed": len(mix),
                "supporting_items": [_ev_item(e) for e in sup],
                "contradicting_items": [_ev_item(e) for e in con],
                "mixed_items": [_ev_item(e) for e in mix],
            },
            "provenance_warnings": [{"evidence_id": e["id"], "warnings": list(e.get("provenance_warnings") or [])}
                                    for e in ev if e.get("provenance_warnings")],
            "key_assumptions": h.get("key_assumptions", []),
            "predicted_outcome": h.get("predicted_outcome", ""),
            "suggested_next_test": next_test,
            "experiment_ids": [x["id"] for x in exps],
            "addresses_gap": h.get("addresses_gap"),
            "parent_ids": h.get("parent_ids", []),
            "domain_tags": h.get("domain_tags", []),
            "_balance": balance,
        })
        rows[-1].update(progress_assessment(store, h))
    rows.sort(key=lambda r: (STATUS_ORDER.get(r["status"], 9), -r["priority_score"], -r["confidence"], -r["_balance"], r["id"]))
    out = []
    for i, r in enumerate(rows[:limit], 1):
        r.pop("_balance")
        out.append(dict(rank=i, **r))
    all_rows = rows
    gaps = sorted([g for g in store.nodes_of_type("gap") if g["status"] == "open"],
                  key=lambda g: (-float(g.get("priority_score", 0)), g["id"]))
    result = {
        "domain": store.config.domain_name if store.config else "",
        "cycle": store.cycle,
        "generated_note": "Leads for human review. Confidence is a tracked belief score, not a measured probability.",
        "hypotheses": out,
        "open_gaps": [{"id": g["id"], "question": g["question"], "priority_score": g.get("priority_score"),
                       "domain_tags": g.get("domain_tags", [])} for g in gaps],
        "counts": {t: len(store.nodes_of_type(t)) for t in ("hypothesis", "evidence", "experiment", "gap")},
        "stalled": [{"id": r["id"], "flags": r["progress_flags"], "reason": r["stall_reason"],
                     "missing_artifact": r["missing_artifact"]}
                    for r in all_rows if r["stalled"] or r["insufficient_evidence"]],
    }
    return result


def harvest_markdown(hv: Dict[str, Any]) -> str:
    L = ["# Hypothesis Swarm harvest: %s" % hv["domain"], "",
         "After cycle %s. %s" % (hv["cycle"], hv["generated_note"]), "",
         "Graph counts: " + ", ".join("%s %d" % (k, v) for k, v in hv["counts"].items()), ""]
    if not hv["hypotheses"]:
        L.append("_No hypotheses yet._")
    for r in hv["hypotheses"]:
        es = r["evidence_summary"]
        L += ["## %d. %s (%s, confidence %.2f)" % (r["rank"], r["id"], r["status"], r["confidence"]), "",
              r["statement"], ""]
        L += ["- **Confidence:** %.2f. Trail: %s" % (r["confidence"], r["confidence_trail_summary"]),
              "- **Priority:** %.3f %s" % (r["priority_score"], json.dumps(r["priority_breakdown"]) if r["priority_breakdown"] else ""),
              "- **Evidence:** %d supporting, %d contradicting, %d mixed" % (es["supporting"], es["contradicting"], es["mixed"])]
        for label, key in (("Supports", "supporting_items"), ("Contradicts", "contradicting_items"), ("Mixed", "mixed_items")):
            for e in es[key]:
                L.append("  - %s %s (%s, strength %.2f): %s" % (label, e["id"], e["source"], e["strength"], e["summary"]))
                for w in e.get("provenance_warnings", []) or []:
                    L.append("    - WARNING provenance %s: %s" % (e["id"], w))
        if r.get("proof_criteria") or r.get("review_by"):
            badge = r.get("proof_criteria_badge", "none")
            L.append("- **Proof criteria** [%s]: %s" % (badge, r.get("proof_criteria") or "_none_"))
            gate = r.get("proof_criteria_gate")
            if gate:
                L.append("  - Gate: %s. %s" % ("passed" if gate["passed"] else "not yet met", gate["reason"]))
        if r.get("review_by"):
            L.append("- **Review by:** %s (%s)" % (r["review_by"], r.get("review_status") or "upcoming"))
        if r.get("stalled") or r.get("insufficient_evidence"):
            L.append("- **Progress:** %s. %s" % (", ".join(r.get("progress_flags", [])), r.get("stall_reason", "")))
            if r.get("missing_artifact"):
                L.append("  - Missing artifact: %s" % r["missing_artifact"])
        L.append("- **Key assumptions:**")
        L += ["  - " + a for a in r["key_assumptions"]] or ["  - none recorded"]
        L.append("- **Suggested next test:** %s%s" % (r["suggested_next_test"],
                 (" (experiments: %s)" % ", ".join(r["experiment_ids"])) if r["experiment_ids"] else ""))
        L.append("")
    stalled_rows = hv.get("stalled") or []
    if stalled_rows:
        L += ["## Stalled or insufficient evidence", ""]
        for x in stalled_rows:
            L.append("- %s [%s]: %s" % (x["id"], ", ".join(x["flags"]), x["reason"]))
            if x.get("missing_artifact"):
                L.append("  - Needed: %s" % x["missing_artifact"])
        L.append("")
    L += ["## Open gaps on the frontier", ""]
    for g in hv["open_gaps"]:
        L.append("- %s (priority %.3f): %s" % (g["id"], float(g["priority_score"] or 0), g["question"]))
    if not hv["open_gaps"]:
        L.append("_none_")
    L.append("")
    return "\n".join(L)


def write_harvest(store, limit: int = 10) -> Dict[str, Any]:
    hv = build_harvest(store, limit=limit)
    # atomic: a crash or disk-full mid-write must not leave a truncated harvest.json / harvest.md
    _atomic_write(os.path.join(store.data_dir, "harvest.json"), json.dumps(hv, indent=2, ensure_ascii=False))
    _atomic_write(os.path.join(store.data_dir, "harvest.md"), harvest_markdown(hv))
    return hv

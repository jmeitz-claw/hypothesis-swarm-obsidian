"""Persistent, local-first graph runtime for the Hypothesis Swarm.

Canonical state:   <root>/data/graph.json
Human mirror:      <root>/data/nodes/<id>.md   (YAML frontmatter, Obsidian-friendly)
Notes corpus:      <root>/data/notes/*.md|*.txt (read by the Evidence Scout)
Cycle traces:      <root>/data/cycles/cycle-NNNN.json and <root>/data/trace.log
History archive:   <root>/data/history_archive.jsonl (older critiques, exploration log, rejections)

All mutations go through GraphStore methods, which validate input, persist
atomically (temp file + rename) and refresh the Markdown mirror.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .obsidian_notes import (
    describe_note, find_user_proof, insert_user_proof_echo, iter_markdown_files, merge_preserved,
    normalize_review_by, read_note_proof_fields, strip_user_proof_echo,
)
from .schema import (
    EDGE_TYPES, ID_PREFIX, STATUS_BY_TYPE, DomainConfig, Edge, Evidence,
    Experiment, Gap, Hypothesis, SchemaError, clamp, node_from_dict, now_iso,
    to_dict,
)

STOPWORDS = set("""a an the and or but if then than of to in on at by for with from as is are was were be been
being it its this that these those i my me we our you your they their he she his her do does did done can could
should would will may might must not no so such into over under about after before during between each any all
more most less least very just also only same other which who whom what when where why how there here up down out
""".split())


def tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in STOPWORDS and len(t) > 1]


def _stem(tok: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(tok) > 4 and tok.endswith(suf):
            return tok[: -len(suf)]
    return tok


def features(text: str) -> set:
    """Normalized token + word-bigram shingle set used by the MVP similarity index."""
    toks = [_stem(t) for t in tokenize(text)]
    feats = set(toks)
    feats.update(toks[i] + "_" + toks[i + 1] for i in range(len(toks) - 1))
    return feats


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class EmbeddingIndex:
    """Similarity interface. Swap in real embeddings by subclassing and overriding
    similarity()/nearest(); the rest of the runtime only uses this interface."""

    def similarity(self, text_a: str, text_b: str) -> float:
        raise NotImplementedError

    def nearest(self, text: str, corpus: Dict[str, str], k: int = 5) -> List[Tuple[str, float]]:
        scored = [(nid, self.similarity(text, t)) for nid, t in corpus.items()]
        scored.sort(key=lambda x: (-x[1], x[0]))
        return scored[:k]


class JaccardIndex(EmbeddingIndex):
    """Deterministic, dependency-free stand-in for an embedding index."""

    def similarity(self, text_a: str, text_b: str) -> float:
        return jaccard(features(text_a), features(text_b))


# --------------------------------------------- evidence grounding check ---
NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20",
    "thirty": "30", "forty": "40", "sixty": "60", "ninety": "90",
}
# Comparative / contrast markers: a summary using one of these is making a comparison claim.
COMPARISON_MARKERS = {
    "than", "versus", "vs", "compared", "comparison", "relative", "whereas", "unlike", "against",
    "outperform", "outperformed", "beat", "beats", "better", "worse", "higher", "lower", "more", "less",
    "fewer", "greater", "smaller", "longer", "shorter", "faster", "slower", "difference", "differ",
}
GROUNDING_MIN_OVERLAP = 0.5


def _numbers(text: str) -> List[str]:
    out = []
    low = (text or "").lower()
    for m in re.findall(r"\d+(?:\.\d+)?", low):
        out.append(m.rstrip("0").rstrip(".") if "." in m else m)
    for w, d in NUMBER_WORDS.items():
        if re.search(r"\b" + w + r"\b", low):
            out.append(d)
    return out


def check_evidence_grounding(summary: str, excerpt: str, extra_grounding: str = "") -> List[str]:
    """Lightweight check that an evidence summary is grounded in its stored excerpt.

    Flags (a) numbers in the summary that are absent from the excerpt, (b) distinctive
    content terms in the summary that are absent from the excerpt when the summary makes a
    comparison the excerpt does not, or when most summary terms are new, and (c) low
    content-token overlap. Returns human-readable warnings (empty when grounded).
    Evidence is never dropped; warnings are only recorded for review.
    """
    summary = (summary or "").strip()
    excerpt = (excerpt or "").strip()
    if not summary or not excerpt:
        return []
    ground = excerpt + (" " + extra_grounding if extra_grounding else "")
    warnings: List[str] = []

    g_nums = set(_numbers(ground))
    missing_nums = [n for n in dict.fromkeys(_numbers(summary)) if n not in g_nums]
    if missing_nums:
        warnings.append("summary cites number(s) not in excerpt: " + ", ".join(missing_nums))

    g_stems = {_stem(t) for t in re.findall(r"[a-z0-9]+", ground.lower())}
    s_stems: List[str] = []
    for t in tokenize(summary):
        st = _stem(t)
        if st not in s_stems:
            s_stems.append(st)
    unsupported = [t for t in s_stems if t not in g_stems and not t.isdigit()]
    raw_summary_words = set(re.findall(r"[a-z]+", summary.lower()))
    raw_ground_words = set(re.findall(r"[a-z]+", ground.lower()))
    summary_compares = bool(raw_summary_words & COMPARISON_MARKERS)
    ground_compares = bool(raw_ground_words & COMPARISON_MARKERS)
    if unsupported:
        if summary_compares and not ground_compares:
            warnings.append("summary makes a comparison using term(s) not in excerpt: " + ", ".join(unsupported[:6]))
        elif len(unsupported) >= 2 and len(unsupported) >= 0.5 * max(1, len(s_stems)):
            warnings.append("summary introduces term(s) not in excerpt: " + ", ".join(unsupported[:6]))

    if s_stems:
        overlap = len([t for t in s_stems if t in g_stems]) / len(s_stems)
        if overlap < GROUNDING_MIN_OVERLAP and not any("overlap" in w for w in warnings):
            warnings.append("low overlap between summary and excerpt (%.2f of summary terms found)" % overlap)
    return warnings


class GraphError(RuntimeError):
    pass


class NoveltyRejected(GraphError):
    def __init__(self, statement: str, similar_id: str, similarity: float, novelty: float, threshold: float):
        super().__init__(
            "novelty %.3f below threshold %.3f (most similar %s, similarity %.3f)"
            % (novelty, threshold, similar_id, similarity)
        )
        self.statement = statement
        self.similar_id = similar_id
        self.similarity = similarity
        self.novelty = novelty
        self.threshold = threshold



# ------------------------------------------------------------- runtime lock ---
_HELD_LOCKS: Dict[str, List[Any]] = {}  # lock path -> [depth, file handle]


def _try_lock(fh: Any) -> bool:
    try:
        import fcntl  # POSIX
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False
    except ImportError:  # pragma: no cover - Windows
        import msvcrt
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False


def _unlock(fh: Any) -> None:
    try:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except ImportError:  # pragma: no cover - Windows
        import msvcrt
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass


LOCK_TIMEOUT_DEFAULT = 120.0
LOCK_TIMEOUT_ENV = "HSWARM_LOCK_TIMEOUT"


def lock_timeout_seconds() -> float:
    """Seconds a writer waits for the runtime lock held by another process.

    Default 120. Override with the HSWARM_LOCK_TIMEOUT environment variable (finite number >= 0;
    0 means fail immediately if the runtime is busy). Invalid values raise GraphError.
    """
    raw = os.environ.get(LOCK_TIMEOUT_ENV)
    if raw is None or not raw.strip():
        return LOCK_TIMEOUT_DEFAULT
    import math
    try:
        val = float(raw)
    except ValueError:
        raise GraphError("%s must be a number of seconds (got %r)" % (LOCK_TIMEOUT_ENV, raw))
    if not math.isfinite(val) or val < 0:
        raise GraphError("%s must be a finite number of seconds, 0 or more (got %r)" % (LOCK_TIMEOUT_ENV, raw))
    return val


class runtime_lock:
    """Cross-process lock for one runtime root (data/.lock).

    Concurrent writers (two CLI runs, a CLI run and the MCP server) otherwise load the same
    graph, overwrite each other's changes and can crash while mirrors are rewritten.
    Re-entrant within one process/thread of control; waits up to `timeout` seconds (default 120, or HSWARM_LOCK_TIMEOUT), then
    raises GraphError. The OS releases the lock automatically if the holder dies.
    """

    def __init__(self, root: str, timeout: Optional[float] = None):
        self.root = os.path.abspath(root)
        self.path = os.path.join(self.root, "data", ".lock")
        self.timeout = lock_timeout_seconds() if timeout is None else timeout
        self.active = False

    def __enter__(self) -> "runtime_lock":
        held = _HELD_LOCKS.get(self.path)
        if held:
            held[0] += 1
            self.active = True
            return self
        data_dir = os.path.dirname(self.path)
        if not os.path.isdir(data_dir):
            return self  # nothing to protect yet (e.g. seed creates it, or a missing root)
        try:
            fh = open(self.path, "a+")
        except OSError:
            return self  # read-only runtime: the write itself reports the permission error
        deadline = time.monotonic() + self.timeout
        warned = False
        while not _try_lock(fh):
            if time.monotonic() >= deadline:
                fh.close()
                raise GraphError("runtime %s is locked by another Hypothesis Swarm process "
                                 "(waited %.0fs); retry when it finishes" % (self.root, self.timeout))
            if not warned:
                warned = True
            time.sleep(0.05)
        _HELD_LOCKS[self.path] = [1, fh]
        self.active = True
        return self

    def __exit__(self, *exc: Any) -> None:
        if not self.active:
            return
        held = _HELD_LOCKS.get(self.path)
        if held:
            held[0] -= 1
            if held[0] <= 0:
                _unlock(held[1])
                held[1].close()
                _HELD_LOCKS.pop(self.path, None)
        self.active = False


def _atomic_write(path: str, text: str, fsync: bool = True) -> None:
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            if fsync:
                os.fsync(fh.fileno())
        try:
            mode = os.stat(path).st_mode & 0o777
        except OSError:
            mode = 0o644
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


HISTORY_ARCHIVE = "history_archive.jsonl"
HISTORY_COLLECTIONS = ("critiques", "exploration_log", "rejections")
HISTORY_KEEP = 100          # entries of each collection kept after archiving
HISTORY_TRIGGER = 200       # archive in batches once a collection exceeds this size


def _check_history_meta(meta: Any, path: str) -> None:
    if (not isinstance(meta, dict) or meta.get("file") != HISTORY_ARCHIVE
            or any(isinstance(meta.get(k), bool) or not isinstance(meta.get(k), int) for k in ("start", "end"))
            or not 0 <= meta["start"] <= meta["end"]):
        raise GraphError("graph file %s has invalid history_archive metadata" % path)


TRAIL_KEEP = 50             # newest confidence-trail entries kept in graph.json per hypothesis
TRAIL_TRIGGER = 100         # archive older entries once a trail exceeds this length


def _trail_split(trail):
    """Return (entries to archive, entries to keep). The initial prior entry is always kept."""
    if not isinstance(trail, list) or len(trail) <= TRAIL_TRIGGER:
        return [], trail
    head = [trail[0]] if isinstance(trail[0], dict) and trail[0].get("previous") is None else []
    body = trail[len(head):]
    if len(body) <= TRAIL_KEEP:
        return [], trail
    return body[:-TRAIL_KEEP], head + body[-TRAIL_KEEP:]


GENERATED_NODE_RE = re.compile(r"^(?:H|EV|X|G|C|N)-\d+\.md$")
STALE_TEMP_SECONDS = 600.0


def _sweep_stale_temps(folder: str) -> None:
    """Remove .tmp-*.part files left behind when a writer was killed (kill -9, power loss) mid-write.

    Only files older than STALE_TEMP_SECONDS are removed, so a temp file of a write in progress
    (for example by a process that does not take the runtime lock) is never touched.
    """
    try:
        names = os.listdir(folder)
    except OSError:
        return
    cutoff = time.time() - STALE_TEMP_SECONDS
    for fn in names:
        if fn.startswith(".tmp-") and fn.endswith(".part"):
            fp = os.path.join(folder, fn)
            try:
                if os.path.isfile(fp) and not os.path.islink(fp) and os.path.getmtime(fp) < cutoff:
                    os.remove(fp)
            except OSError:
                pass

# ------------------------------------------------------- markdown mirror ---
def _yaml_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v) if isinstance(v, float) else str(v)
    s = str(v)
    return json.dumps(s, ensure_ascii=False)  # JSON strings are valid YAML double-quoted scalars


def _yaml_dump(d: Dict[str, Any], indent: int = 0) -> List[str]:
    lines: List[str] = []
    pad = "  " * indent
    for k, v in d.items():
        if isinstance(v, dict):
            if not v:
                lines.append("%s%s: {}" % (pad, k))
            else:
                lines.append("%s%s:" % (pad, k))
                lines.extend(_yaml_dump(v, indent + 1))
        elif isinstance(v, list):
            if not v:
                lines.append("%s%s: []" % (pad, k))
            else:
                lines.append("%s%s:" % (pad, k))
                for item in v:
                    if isinstance(item, dict):
                        sub = _yaml_dump(item, indent + 2)
                        first = sub[0].strip() if sub else ""
                        lines.append("%s  - %s" % (pad, first))
                        lines.extend(sub[1:])
                    else:
                        lines.append("%s  - %s" % (pad, _yaml_scalar(item)))
        else:
            lines.append("%s%s: %s" % (pad, k, _yaml_scalar(v)))
    return lines


def node_title(n: Dict[str, Any]) -> str:
    t = n.get("type")
    if t == "hypothesis":
        return n.get("statement", "")
    if t == "gap":
        return n.get("question", "")
    if t == "evidence":
        return n.get("summary", "") or n.get("source", "")
    if t == "experiment":
        return n.get("design_outline", "")
    return n.get("id", "")


def node_to_markdown(n: Dict[str, Any], edges: List[Dict[str, Any]],
                     trail: Optional[List[Dict[str, Any]]] = None) -> str:
    fm = {k: v for k, v in n.items() if k not in ("evidence_trail", "status_history", "proof_criteria_audit",
                                                 "user_proof", "user_proof_source")}
    if n.get("type") == "hypothesis":
        # always render the v2.2 pre-commitment fields, even for nodes loaded from older stores
        fm["proof_criteria"] = str(n.get("proof_criteria") or "")
        fm["proof_criteria_locked"] = bool(n.get("proof_criteria_locked", False))
        fm["review_by"] = str(n.get("review_by") or "")
    out = ["---"] + _yaml_dump(fm) + ["---", "", "# %s %s" % (n["id"], n.get("type", "")), "", node_title(n), ""]
    if n.get("type") == "hypothesis":
        out += ["## Confidence", "", "**%.3f** (status: %s)" % (n.get("confidence", 0.5), n.get("status")), ""]
        out += ["## Key assumptions", ""] + ["- " + a for a in n.get("key_assumptions", [])] + [""]
        out += ["## Predicted outcome", "", n.get("predicted_outcome", "") or "_none_", ""]
        out += ["## Evidence trail", ""]
        if trail is None:
            trail = n.get("evidence_trail", [])
        if not trail:
            out.append("_no confidence updates yet_")
        for e in trail:
            refs = ", ".join(e.get("evidence_ids", []) + e.get("critique_ids", [])) or "none"
            if e.get("previous") is None:
                out.append("- cycle %s | prior %.3f | %s" % (e.get("cycle"), e.get("new", 0.5), e.get("reason", "")))
            else:
                out.append("- cycle %s | %.3f -> %.3f | %s | refs: %s" % (
                    e.get("cycle"), e.get("previous", 0), e.get("new", 0), e.get("reason", ""), refs))
        out.append("")
        if n.get("suggested_test"):
            out += ["## Suggested next test", "", n["suggested_test"], ""]
        locked = bool(n.get("proof_criteria_locked", False))
        out += ["## Proof Criteria (Locked)" if locked else "## Proof Criteria", "",
                str(n.get("proof_criteria") or "") or "_none_", ""]
    if n.get("type") == "evidence":
        out += ["## Provenance", "", "~~~json", json.dumps(n.get("provenance", {}), indent=2), "~~~", ""]
    rel = [e for e in edges if e["source"] == n["id"] or e["target"] == n["id"]]
    out += ["## Links", ""]
    if not rel:
        out.append("_none_")
    for e in rel:
        if e["source"] == n["id"]:
            out.append("- %s -> [[%s]]" % (e["type"], e["target"]))
        else:
            out.append("- [[%s]] %s -> this" % (e["source"], e["type"]))
    out.append("")
    return "\n".join(out)



def proof_criteria_gate(store: "GraphStore", hypothesis_id: str) -> Dict[str, Any]:
    """Runtime pre-commitment gate.

    A hypothesis whose proof_criteria is locked may be 'supported' only when at least one
    supporting evidence item is grounded (has a stored excerpt or title and no provenance
    warnings) and explicitly addresses the criterion (provenance flag
    addresses_proof_criteria, an explicit proof_criteria_met marker, or lexical overlap
    with the criterion text). Unlocked / empty criteria always pass.
    """
    h = store.get(hypothesis_id)
    crit = str(h.get("proof_criteria") or "").strip()
    if not h.get("proof_criteria_locked") or not crit:
        return {"ok": True, "applies": False, "reason": "", "evidence_ids": []}
    supporting = [e for e in store.evidence_for(hypothesis_id) if e.get("direction") == "supports"]
    if not supporting:
        return {"ok": False, "applies": True, "evidence_ids": [],
                "reason": "locked proof criteria not yet met: no supporting evidence attached"}
    grounded = []
    for e in supporting:
        prov = e.get("provenance") or {}
        has_src = bool(str(prov.get("excerpt") or "").strip() or str(prov.get("title") or "").strip())
        if has_src and not e.get("provenance_warnings"):
            grounded.append(e)
    if not grounded:
        return {"ok": False, "applies": True, "evidence_ids": [],
                "reason": "locked proof criteria not yet met: supporting evidence is missing or ungrounded (%s)"
                          % ", ".join(e["id"] for e in supporting)}
    crit_feats = features(crit)
    matched = []
    for e in grounded:
        prov = e.get("provenance") or {}
        if prov.get("addresses_proof_criteria") is True or prov.get("proof_criteria_met") is True:
            matched.append(e["id"])
            continue
        text = " ".join([str(e.get("summary") or ""), str(prov.get("excerpt") or ""), str(prov.get("title") or "")])
        if crit.lower() in text.lower():
            matched.append(e["id"])
            continue
        shared = crit_feats & features(text)
        need = 1 if len(crit_feats) <= 3 else 2
        if crit_feats and len(shared) >= need and len(shared) >= 0.3 * len(crit_feats):
            matched.append(e["id"])
    if not matched:
        return {"ok": False, "applies": True, "evidence_ids": [],
                "reason": "locked proof criteria not yet met: grounded supporting evidence (%s) does not address the criterion"
                          % ", ".join(e["id"] for e in grounded)}
    return {"ok": True, "applies": True, "evidence_ids": matched,
            "reason": "locked proof criteria addressed by grounded supporting evidence " + ", ".join(matched)}

# ------------------------------------------------------------ graph store ---

def _validate_graph_state(state: Any, path: str) -> None:
    """Reject structurally invalid graph files with a clear GraphError instead of a later crash."""
    if not isinstance(state, dict):
        raise GraphError("graph file %s is not a JSON object" % path)
    nodes = state.get("nodes")
    if not isinstance(nodes, dict):
        raise GraphError("graph file %s has no 'nodes' object" % path)
    for nid, n in nodes.items():
        if not isinstance(n, dict) or not isinstance(n.get("type"), str):
            raise GraphError("graph file %s: node %s is not an object with a 'type'" % (path, nid))
        if n.get("type") == "hypothesis" and not isinstance(n.get("statement", ""), str):
            raise GraphError("graph file %s: hypothesis %s has a non-text statement" % (path, nid))
    edges = state.setdefault("edges", [])
    if not isinstance(edges, list) or any(
            not isinstance(e, dict) or not {"source", "target", "type"} <= set(e) for e in edges):
        raise GraphError("graph file %s: 'edges' must be a list of edge objects" % path)
    try:
        int(state.get("cycle", 0))
    except (TypeError, ValueError):
        raise GraphError("graph file %s: 'cycle' must be an integer" % path)
    counters = state.setdefault("counters", {})
    if not isinstance(counters, dict):
        raise GraphError("graph file %s: 'counters' must be an object" % path)
    for key in ("critiques", "notes", "exploration_log", "rejections"):
        if key in state and not isinstance(state[key], list):
            raise GraphError("graph file %s: '%s' must be a list" % (path, key))
        state.setdefault(key, [])
    if "history_archive" in state:
        _check_history_meta(state["history_archive"], path)


class GraphStore:
    def __init__(self, root: str, index: Optional[EmbeddingIndex] = None):
        self.root = os.path.abspath(root)
        self.data_dir = os.path.join(self.root, "data")
        self.graph_path = os.path.join(self.data_dir, "graph.json")
        self.nodes_dir = os.path.join(self.data_dir, "nodes")
        self.config_path = os.path.join(self.root, "domain_config.json")
        self.index = index or JaccardIndex()
        self.embed_backend = getattr(self.index, "name", "jaccard")
        self.state: Dict[str, Any] = {}
        self.config: Optional[DomainConfig] = None

    # ---------------------------------------------------------- lifecycle
    @property
    def notes_dir(self) -> str:
        return os.path.join(self.data_dir, "notes")

    def exists(self) -> bool:
        return os.path.exists(self.graph_path)

    def initialize(self, config: DomainConfig, overwrite: bool = False) -> None:
        if self.exists() and not overwrite:
            raise GraphError("graph already exists at %s (use --force to reseed)" % self.graph_path)
        os.makedirs(self.nodes_dir, exist_ok=True)
        os.makedirs(self.notes_dir, exist_ok=True)
        self.config = config
        self.state = {
            "schema_version": 1,
            "cycle": 0,
            "counters": {"H": 0, "EV": 0, "X": 0, "G": 0, "C": 0, "EDGE": 0, "N": 0},
            "nodes": {},
            "edges": [],
            "critiques": [],
            "notes": [],
            "exploration_log": [],
            "rejections": [],
        }
        # A reseed starts a new graph. Keep any earlier archive on disk, but read only new records.
        if os.path.lexists(self.history_path):
            if os.path.islink(self.history_path):
                raise GraphError("history archive %s is a symbolic link" % self.history_path)
            end = os.path.getsize(self.history_path)
            self.state["history_archive"] = {"file": HISTORY_ARCHIVE, "start": end, "end": end}
        _atomic_write(self.config_path, json.dumps(config.to_dict(), indent=2) + "\n")
        self.save()

    def _check_writable(self) -> None:
        """Fail before graph.json changes if the mirror folder cannot be written (read-only vault)."""
        for d in (self.data_dir, self.nodes_dir):
            if os.path.isdir(d) and not os.access(d, os.W_OK | os.X_OK):
                raise PermissionError(13, "runtime folder is not writable (read-only vault?)", d)
        if os.path.exists(self.graph_path) and not os.access(self.graph_path, os.W_OK):
            raise PermissionError(13, "graph file is not writable", self.graph_path)

    # ---------------------------------------------------------- lifecycle-marker
    def deferred_saves(self) -> "GraphStore._Deferred":
        """Context manager: coalesce the many save() calls of one cycle into a single write.

        Each save re-reads every note mirror and rewrites graph.json, so saving after every
        node made cycles quadratic in the number of nodes. In-memory state is unchanged;
        readers inside the block see self.state as before.
        """
        return GraphStore._Deferred(self)

    class _Deferred:
        def __init__(self, store: "GraphStore"):
            self.store = store

        def __enter__(self) -> "GraphStore":
            self.store._defer_depth = getattr(self.store, "_defer_depth", 0) + 1
            return self.store

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            st = self.store
            st._defer_depth -= 1
            if st._defer_depth == 0 and getattr(st, "_deferred_dirty", False):
                st._deferred_dirty = False
                try:
                    st.save()
                except BaseException:
                    if exc_type is None:
                        raise

    def load(self) -> "GraphStore":
        if not self.exists():
            raise GraphError("no graph at %s; run 'seed' first" % self.graph_path)
        with open(self.graph_path, encoding="utf-8") as fh:
            self.state = json.load(fh)
        _validate_graph_state(self.state, self.graph_path)
        if os.path.exists(self.config_path):
            with open(self.config_path, encoding="utf-8") as fh:
                self.config = DomainConfig.from_dict(json.load(fh))
        else:
            self.config = DomainConfig.from_dict({"domain_name": "unspecified"})
        return self

    def save(self) -> None:
        if getattr(self, "_defer_depth", 0):
            # inside a cycle: persist once when the outermost deferred block ends
            self._deferred_dirty = True
            return
        self._check_writable()
        for _d in (self.data_dir, self.nodes_dir, getattr(self, "notes_dir", None)):
            if _d:
                _sweep_stale_temps(_d)
        # pick up proof criteria / review dates the user edited in the Obsidian mirror
        # before the mirror is regenerated from graph state
        self.sync_from_markdown()
        self._save_graph()
        self._mirror_all()
        self._sync_index()

    # ------------------------------------------------------------ history archive
    @property
    def history_path(self) -> str:
        return os.path.join(self.data_dir, HISTORY_ARCHIVE)

    def archived_history(self) -> Dict[str, List[Any]]:
        """Read the committed part of this graph's archive. A tail left by an interrupted save is ignored."""
        meta = self.state.get("history_archive")
        if meta is None or meta["start"] == meta["end"]:
            self._trail_cache = {}
            return {k: [] for k in HISTORY_COLLECTIONS}
        _check_history_meta(meta, self.graph_path)
        path = self.history_path
        start, end = meta["start"], meta["end"]
        try:
            if os.path.islink(path):
                raise GraphError("history archive %s is a symbolic link" % path)
            with open(path, "rb") as fh:
                st = os.fstat(fh.fileno())
                if st.st_size < end:
                    raise GraphError("history archive %s is shorter than graph.json records; restore the archive" % path)
                key = (path, start, end, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
                cache = getattr(self, "_history_cache", None)
                if cache is not None and cache[0] == key:
                    return cache[1]
                fh.seek(start)
                raw = fh.read(end - start)
        except FileNotFoundError:
            raise GraphError("history archive %s is missing; restore it to read the full history" % path)
        out: Dict[str, List[Any]] = {k: [] for k in HISTORY_COLLECTIONS}
        trails: Dict[str, List[Any]] = {}
        try:
            if not raw.endswith(b"\n"):
                raise ValueError("archive does not end at a line boundary")
            for line in raw.split(b"\n")[:-1]:
                rec = json.loads(line.decode("utf-8"))
                if isinstance(rec, dict) and rec.get("collection") == "evidence_trail":
                    if not isinstance(rec.get("node_id"), str) or not isinstance(rec.get("entry"), dict):
                        raise ValueError("invalid archive record")
                    trails.setdefault(rec["node_id"], []).append(rec["entry"])
                    continue
                if (not isinstance(rec, dict) or rec.get("collection") not in out
                        or not isinstance(rec.get("entry"), dict)):
                    raise ValueError("invalid archive record")
                out[rec["collection"]].append(rec["entry"])
        except (ValueError, UnicodeDecodeError, RecursionError, TypeError) as e:
            raise GraphError("history archive %s is unreadable: %s" % (path, e))
        self._history_cache = (key, out)
        self._trail_cache = trails
        return out

    def archived_trails(self) -> Dict[str, List[Any]]:
        """Archived confidence-trail entries grouped by hypothesis id, in chronological order."""
        self.archived_history()
        return getattr(self, "_trail_cache", {})

    def full_evidence_trail(self, hypothesis_id: str) -> List[Dict[str, Any]]:
        """Complete confidence trail: initial prior, archived entries, then entries kept in graph.json."""
        node = self.state.get("nodes", {}).get(hypothesis_id) or {}
        retained = list(node.get("evidence_trail", []) or [])
        archived = list(self.archived_trails().get(hypothesis_id, []))
        if not archived:
            return retained
        if retained and isinstance(retained[0], dict) and retained[0].get("previous") is None:
            return [retained[0]] + archived + retained[1:]
        return archived + retained

    def history(self, collection: str) -> List[Any]:
        """Complete chronological history: archived entries followed by those in graph.json."""
        if collection not in HISTORY_COLLECTIONS:
            raise GraphError("unknown history collection %r" % (collection,))
        return list(self.archived_history()[collection]) + list(self.state.get(collection, []))

    def _save_graph(self) -> None:
        """Persist graph.json, moving older log entries to the append-only archive first.

        The archive is flushed before graph.json is replaced. graph.json records the committed
        byte range, so a crash between the two writes leaves the previous graph authoritative
        and the uncommitted tail is discarded by the next archive write.
        """
        moving = {}
        for key in HISTORY_COLLECTIONS:
            items = self.state.get(key)
            if isinstance(items, list) and len(items) > HISTORY_TRIGGER:
                moving[key] = items[:-HISTORY_KEEP]
        trail_moves = {}
        nodes = self.state.get("nodes")
        if isinstance(nodes, dict):
            for nid, node in nodes.items():
                if isinstance(node, dict) and node.get("type") == "hypothesis":
                    archived, kept = _trail_split(node.get("evidence_trail"))
                    if archived:
                        trail_moves[nid] = (archived, kept)
        if not moving and not trail_moves:
            _atomic_write(self.graph_path, json.dumps(self.state, indent=2, ensure_ascii=False) + "\n")
            return

        meta = self.state.get("history_archive")
        if meta is None:
            start = end = 0
        else:
            _check_history_meta(meta, self.graph_path)
            start, end = meta["start"], meta["end"]
        chunks = []
        for key, items in moving.items():
            for entry in items:
                chunks.append((json.dumps({"collection": key, "entry": entry}, ensure_ascii=True,
                                          separators=(",", ":")) + "\n").encode("utf-8"))
        for nid, (archived, kept) in trail_moves.items():
            for entry in archived:
                chunks.append((json.dumps({"collection": "evidence_trail", "node_id": nid, "entry": entry},
                                          ensure_ascii=True, separators=(",", ":")) + "\n").encode("utf-8"))
        payload = b"".join(chunks)
        path = self.history_path
        if os.path.islink(path):
            raise GraphError("history archive %s is a symbolic link" % path)
        flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        if end == 0:
            flags |= os.O_CREAT
        try:
            fd = os.open(path, flags, 0o644)
        except FileNotFoundError:
            raise GraphError("history archive %s is missing; restore it before saving more history" % path)
        with os.fdopen(fd, "r+b") as fh:
            size = os.fstat(fh.fileno()).st_size
            if size < end:
                raise GraphError("history archive %s is shorter than graph.json records; restore the archive" % path)
            try:
                if size != end:
                    fh.truncate(end)   # discard a tail from an earlier interrupted save
                fh.seek(end)
                written = fh.write(payload)
                if written != len(payload):
                    raise OSError("short write to history archive %s" % path)
                fh.flush()
                os.fsync(fh.fileno())
                candidate = dict(self.state)
                for key in moving:
                    candidate[key] = self.state[key][-HISTORY_KEEP:]
                if trail_moves:
                    candidate["nodes"] = dict(self.state["nodes"])
                    for nid, (archived, kept) in trail_moves.items():
                        node = dict(self.state["nodes"][nid])
                        node["evidence_trail"] = kept
                        candidate["nodes"][nid] = node
                new_meta = {"file": HISTORY_ARCHIVE, "start": start, "end": end + len(payload)}
                candidate["history_archive"] = new_meta
                _atomic_write(self.graph_path, json.dumps(candidate, indent=2, ensure_ascii=False) + "\n")
            except BaseException:
                # If graph.json was actually replaced (e.g. interrupted right after the replace),
                # keep the archive it now refers to.
                committed = False
                try:
                    with open(self.graph_path, encoding="utf-8") as gf:
                        disk = json.load(gf)
                    committed = isinstance(disk, dict) and disk.get("history_archive") == {
                        "file": HISTORY_ARCHIVE, "start": start, "end": end + len(payload)}
                except (OSError, ValueError):
                    committed = True  # unknown state: never remove possibly committed history
                if not committed:
                    try:
                        fh.truncate(end)
                        fh.flush()
                    except OSError:
                        pass
                raise
        for key in moving:
            self.state[key] = candidate[key]
        if trail_moves:
            self.state["nodes"] = candidate["nodes"]
        self.state["history_archive"] = new_meta

    def _sync_index(self) -> None:
        """Keep a corpus-aware index (TF-IDF / Ollama cache) in step with hypotheses and gaps."""
        idx = self.index
        if not hasattr(idx, "fit"):
            return
        docs = {}
        for n in self.state.get("nodes", {}).values():
            if n.get("type") == "hypothesis":
                docs[n["id"]] = n.get("statement", "")
            elif n.get("type") == "gap":
                docs[n["id"]] = n.get("question", "")
        idx.fit(docs)
        if hasattr(idx, "save"):
            idx.save()

    def _mirror_all(self) -> None:
        os.makedirs(self.nodes_dir, exist_ok=True)
        edges = self.state.get("edges", [])
        live = set()
        for nid, n in self.state["nodes"].items():
            live.add(nid + ".md")
            path = os.path.join(self.nodes_dir, nid + ".md")
            text = node_to_markdown(n, edges, self.full_evidence_trail(nid) if n.get("type") == "hypothesis" else None)
            existing = None
            if os.path.exists(path):
                try:
                    with open(path, encoding="utf-8") as fh:
                        existing = fh.read()
                except (OSError, UnicodeDecodeError):
                    existing = None
            if existing is not None:
                owned = set(n.keys()) | {"proof_criteria", "proof_criteria_locked", "review_by"}
                text = merge_preserved(existing, text, owned)
            text = self._apply_user_proof_echo(n, text, existing)
            if existing != text:
                _atomic_write(path, text, fsync=False)
        for fn in os.listdir(self.nodes_dir):
            if fn.endswith(".md") and fn not in live and GENERATED_NODE_RE.match(fn):
                os.remove(os.path.join(self.nodes_dir, fn))

    # ------------------------------------------------------------ helpers
    @property
    def cycle(self) -> int:
        return int(self.state.get("cycle", 0))

    def _next_id(self, prefix: str) -> str:
        c = self.state["counters"]
        c[prefix] = int(c.get(prefix, 0)) + 1
        return "%s-%04d" % (prefix, c[prefix])

    def get(self, node_id: str) -> Dict[str, Any]:
        n = self.state["nodes"].get(node_id)
        if n is None:
            raise GraphError("unknown node %s" % node_id)
        return n

    def nodes_of_type(self, node_type: str) -> List[Dict[str, Any]]:
        return [n for n in self.state["nodes"].values() if n.get("type") == node_type]

    def add_edge(self, source: str, target: str, edge_type: str, meta: Optional[Dict[str, Any]] = None,
                 save: bool = True) -> Optional[Dict[str, Any]]:
        if edge_type not in EDGE_TYPES:
            raise SchemaError("bad edge type %r" % (edge_type,))
        self.get(source)
        self.get(target)
        for e in self.state["edges"]:
            if e["source"] == source and e["target"] == target and e["type"] == edge_type:
                return e  # idempotent
        edge = Edge(id=self._next_id("EDGE"), source=source, target=target, type=edge_type, meta=meta or {})
        d = to_dict(edge)
        self.state["edges"].append(d)
        if save:
            self.save()
        return d

    def edges_for(self, node_id: str) -> List[Dict[str, Any]]:
        return [e for e in self.state["edges"] if e["source"] == node_id or e["target"] == node_id]

    # ----------------------------------------------------- agent functions
    def query_gaps(self, limit: int = 5, exclude_tags: Optional[Iterable[str]] = None,
                   min_priority: float = 0.0, status: str = "open") -> List[Dict[str, Any]]:
        """Open gaps ordered by priority (desc), then id for determinism."""
        ex = set(exclude_tags or [])
        gaps = [g for g in self.nodes_of_type("gap")
                if g.get("status") == status
                and float(g.get("priority_score", 0)) >= min_priority
                and not (ex & set(g.get("domain_tags", [])))]
        gaps.sort(key=lambda g: (-float(g.get("priority_score", 0)), g["id"]))
        return gaps[:limit]

    def read_related_nodes(self, node_id: str, depth: int = 1) -> Dict[str, Any]:
        """Breadth-first neighbourhood up to depth hops, plus the edges between them."""
        self.get(node_id)
        seen = {node_id: 0}
        frontier = [node_id]
        for d in range(1, max(0, depth) + 1):
            nxt = []
            for cur in frontier:
                for e in self.edges_for(cur):
                    other = e["target"] if e["source"] == cur else e["source"]
                    if other not in seen:
                        seen[other] = d
                        nxt.append(other)
            frontier = nxt
        nodes = [self.state["nodes"][i] for i in seen if i in self.state["nodes"]]
        ids = set(seen)
        edges = [e for e in self.state["edges"] if e["source"] in ids and e["target"] in ids]
        # critiques are stored outside the node table but are relevant context
        critiques = [c for c in self.history("critiques") if c.get("hypothesis_id") in ids]
        return {"root": node_id, "depth": depth, "nodes": nodes, "edges": edges, "critiques": critiques,
                "distances": seen}

    def novelty_of(self, statement: str, ignore_ids: Iterable[str] = ()) -> Tuple[float, Optional[str], float]:
        """Return (novelty, most_similar_id, max_similarity) vs existing hypotheses."""
        ignore = set(ignore_ids)
        best_id, best_sim = None, 0.0
        for h in self.nodes_of_type("hypothesis"):
            if h["id"] in ignore:
                continue
            s = self.index.similarity(statement, h["statement"])
            if s > best_sim:
                best_id, best_sim = h["id"], s
        return 1.0 - best_sim, best_id, best_sim

    def propose_hypothesis(self, statement: str, key_assumptions: Optional[List[str]] = None,
                           predicted_outcome: str = "", domain_tags: Optional[List[str]] = None,
                           parent_ids: Optional[List[str]] = None, addresses_gap: Optional[str] = None,
                           suggested_test: str = "", initial_confidence: float = 0.5,
                           enforce_novelty: bool = True, relation: str = "REFINES",
                           proof_criteria: str = "", review_by: str = "",
                           proof_criteria_locked: Optional[bool] = None) -> Dict[str, Any]:
        statement = (statement or "").strip()
        if not statement:
            raise SchemaError("hypothesis statement must be non-empty")
        threshold = float(self.config.anti_thrash.get("novelty_threshold", 0.30)) if self.config else 0.30
        novelty, sim_id, sim = self.novelty_of(statement)
        if enforce_novelty and sim_id is not None and novelty < threshold:
            rej = {"cycle": self.cycle, "statement": statement, "similar_id": sim_id,
                   "similarity": round(sim, 4), "novelty": round(novelty, 4), "threshold": threshold,
                   "at": now_iso()}
            self.state["rejections"].append(rej)
            self.save()
            raise NoveltyRejected(statement, sim_id, sim, novelty, threshold)
        hid = self._next_id("H")
        parents = [p for p in (parent_ids or []) if p in self.state["nodes"]]
        h = Hypothesis(
            id=hid, statement=statement, domain_tags=list(domain_tags or []),
            key_assumptions=list(key_assumptions or []), predicted_outcome=predicted_outcome or "",
            confidence=clamp(initial_confidence), parent_ids=parents, addresses_gap=addresses_gap,
            suggested_test=suggested_test or "",
        )
        h.evidence_trail.append({
            "at": now_iso(), "cycle": self.cycle, "previous": None, "new": h.confidence,
            "reason": "initial prior at proposal", "evidence_ids": [], "critique_ids": [],
            "actor": "proposer",
        })
        pc = str(proof_criteria or "").strip()
        rb, rb_err = normalize_review_by(review_by)
        if rb_err:
            raise SchemaError(rb_err)
        h.proof_criteria = pc
        # a user-supplied criterion is a pre-commitment: locked unless explicitly unlocked
        h.proof_criteria_locked = bool(pc) if proof_criteria_locked is None else bool(proof_criteria_locked)
        if not pc:
            h.proof_criteria_locked = False
        h.review_by = rb
        h.validate()
        self.state["nodes"][hid] = to_dict(h)
        for p in parents:
            parent = self.get(p)
            if parent.get("type") == "hypothesis":
                if hid not in parent["child_ids"]:
                    parent["child_ids"].append(hid)
                self.add_edge(hid, p, relation if relation in ("REFINES", "DERIVES_FROM", "ALTERNATIVE_TO") else "REFINES",
                              save=False)
        if addresses_gap and addresses_gap in self.state["nodes"]:
            self.add_edge(hid, addresses_gap, "ADDRESSES_GAP", save=False)
        self.save()
        return self.state["nodes"][hid]

    def attach_evidence(self, hypothesis_id: str, source: str, direction: str, strength: float,
                        summary: str = "", evidence_type: str = "observation",
                        provenance: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        h = self.get(hypothesis_id)
        if h.get("type") != "hypothesis":
            raise GraphError("%s is not a hypothesis" % hypothesis_id)
        # de-duplicate: same source + same summary on the same hypothesis is attached once
        for ev in self.nodes_of_type("evidence"):
            if hypothesis_id in ev.get("hypothesis_ids", []) and ev["source"] == source and ev["summary"] == summary:
                return ev
        eid = self._next_id("EV")
        prov = dict(provenance or {})
        prov.setdefault("attached_cycle", self.cycle)
        # grounding check: does the summary stay faithful to the stored excerpt?
        excerpt = prov.get("excerpt")
        warns = check_evidence_grounding(summary, excerpt if isinstance(excerpt, str) else "",
                                         extra_grounding=str(prov.get("title") or ""))
        ev = Evidence(id=eid, source=source, evidence_type=evidence_type, direction=direction,
                      strength=clamp(strength), summary=summary, provenance=prov,
                      hypothesis_ids=[hypothesis_id], provenance_warnings=warns)
        ev.validate()
        self.state["nodes"][eid] = to_dict(ev)
        edge_type = {"supports": "SUPPORTS", "contradicts": "CONTRADICTS"}.get(direction)
        if edge_type:
            self.add_edge(eid, hypothesis_id, edge_type, meta={"strength": ev.strength}, save=False)
        else:  # mixed evidence: record both polarities with halved weight in metadata
            self.add_edge(eid, hypothesis_id, "SUPPORTS", meta={"strength": ev.strength, "mixed": True}, save=False)
            self.add_edge(eid, hypothesis_id, "CONTRADICTS", meta={"strength": ev.strength, "mixed": True}, save=False)
        self.save()
        return self.state["nodes"][eid]

    def evidence_for(self, hypothesis_id: str) -> List[Dict[str, Any]]:
        return [e for e in self.nodes_of_type("evidence") if hypothesis_id in e.get("hypothesis_ids", [])]

    def update_confidence(self, hypothesis_id: str, new_confidence: float, reason: str,
                          evidence_ids: Optional[List[str]] = None, critique_ids: Optional[List[str]] = None,
                          actor: str = "synthesizer") -> Dict[str, Any]:
        h = self.get(hypothesis_id)
        if h.get("type") != "hypothesis":
            raise GraphError("%s is not a hypothesis" % hypothesis_id)
        if not reason:
            raise SchemaError("a reason is required for every confidence change")
        ev_ids = list(evidence_ids or [])
        cr_ids = list(critique_ids or [])
        for eid in ev_ids:
            if eid not in self.state["nodes"] or self.state["nodes"][eid].get("type") != "evidence":
                raise GraphError("unknown evidence id %s in confidence update" % eid)
        for cid in cr_ids:
            if cid in {c["id"] for c in self.state.get("critiques", [])}:
                continue
            if cid in {c["id"] for c in self.archived_history()["critiques"]}:
                continue
            raise GraphError("unknown critique id %s in confidence update" % cid)
        prev = float(h["confidence"])
        new = round(clamp(new_confidence), 4)
        h["evidence_trail"].append({
            "at": now_iso(), "cycle": self.cycle, "previous": round(prev, 4), "new": new,
            "delta": round(new - prev, 4), "reason": reason, "evidence_ids": ev_ids,
            "critique_ids": cr_ids, "actor": actor,
        })
        h["confidence"] = new
        h["updated_at"] = now_iso()
        self.save()
        return h

    def change_status(self, node_id: str, new_status: str, reason: str = "") -> Dict[str, Any]:
        n = self.get(node_id)
        allowed = STATUS_BY_TYPE.get(n.get("type"), ())
        if new_status not in allowed:
            raise SchemaError("status %r not allowed for %s (allowed: %s)" % (new_status, n.get("type"), allowed))
        if n.get("type") == "hypothesis" and new_status == "supported" and n.get("status") != "supported":
            gate = proof_criteria_gate(self, node_id)
            if not gate["ok"]:
                self._audit_proof(n, "status_gate_blocked", "promotion to supported refused: " + gate["reason"],
                                  actor="runtime")
                self.save()
                return n
        if n.get("status") != new_status:
            n.setdefault("status_history", []).append({
                "at": now_iso(), "cycle": self.cycle, "from": n.get("status"), "to": new_status, "reason": reason})
            n["status"] = new_status
            if "updated_at" in n:
                n["updated_at"] = now_iso()
            self.save()
        return n

    def add_experiment(self, hypothesis_id: str, design_outline: str, variables: Optional[Dict[str, Any]] = None,
                       metrics: Optional[List[str]] = None, status: str = "proposed") -> Dict[str, Any]:
        self.get(hypothesis_id)
        for x in self.nodes_of_type("experiment"):
            if x["hypothesis_id"] == hypothesis_id and x["design_outline"] == design_outline:
                return x
        xid = self._next_id("X")
        x = Experiment(id=xid, hypothesis_id=hypothesis_id, design_outline=design_outline,
                       variables=variables or {}, metrics=list(metrics or []), status=status)
        x.validate()
        self.state["nodes"][xid] = to_dict(x)
        self.add_edge(xid, hypothesis_id, "TESTS", save=False)
        self.save()
        return self.state["nodes"][xid]

    def add_gap(self, question: str, context: str = "", domain_tags: Optional[List[str]] = None,
                priority_score: float = 0.5, spawned_by: Optional[str] = None,
                enforce_novelty: bool = True) -> Optional[Dict[str, Any]]:
        question = (question or "").strip()
        if not question:
            raise SchemaError("gap question must be non-empty")
        if enforce_novelty:
            for g in self.nodes_of_type("gap"):
                if self.index.similarity(question, g["question"]) >= 0.6:
                    return None  # near-duplicate gap; skip quietly
        gid = self._next_id("G")
        g = Gap(id=gid, question=question, context=context, domain_tags=list(domain_tags or []),
                priority_score=clamp(priority_score), spawned_by=spawned_by)
        g.validate()
        self.state["nodes"][gid] = to_dict(g)
        if spawned_by and spawned_by in self.state["nodes"]:
            self.add_edge(spawned_by, gid, "SPAWNS_GAP", save=False)
        self.save()
        return self.state["nodes"][gid]

    def add_critique(self, hypothesis_id: str, critique: Dict[str, Any], actor: str = "critic") -> Dict[str, Any]:
        self.get(hypothesis_id)
        cid = self._next_id("C")
        rec = {"id": cid, "hypothesis_id": hypothesis_id, "cycle": self.cycle, "at": now_iso(), "actor": actor}
        rec.update(critique)
        self.state["critiques"].append(rec)
        self.save()
        return rec

    def critiques_for(self, hypothesis_id: str) -> List[Dict[str, Any]]:
        return [c for c in self.history("critiques") if c.get("hypothesis_id") == hypothesis_id]

    def inject_user_note(self, text: str, title: str = "", source: str = "user_note",
                         tags: Optional[List[str]] = None, spawn_gap: bool = True) -> Dict[str, Any]:
        """Add a user note to the local corpus. Lines ending in '?' become new gaps."""
        if not text.strip():
            raise SchemaError("note text is empty")
        nid = self._next_id("N")
        safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", title or nid).strip("-").lower() or nid.lower()
        fname = "%s-%s.md" % (nid, safe)
        os.makedirs(self.notes_dir, exist_ok=True)
        _atomic_write(os.path.join(self.notes_dir, fname), "# %s\n\n%s\n" % (title or nid, text.strip()))
        rec = {"id": nid, "file": fname, "title": title or nid, "source": source,
               "tags": list(tags or []), "injected_at": now_iso(), "cycle": self.cycle}
        self.state["notes"].append(rec)
        new_gaps = []
        if spawn_gap:
            for line in text.splitlines():
                line = line.strip().lstrip("-* ").strip()
                if line.endswith("?") and len(line) > 12:
                    g = self.add_gap(line, context="raised by user note %s" % nid, domain_tags=tags or ["user"],
                                     priority_score=0.6, spawned_by=None)
                    if g:
                        new_gaps.append(g["id"])
        rec["spawned_gaps"] = new_gaps
        self.save()
        return rec

    def load_notes(self) -> List[Dict[str, Any]]:
        """Return the local notes corpus as [{'source': filename, 'text': ...}]."""
        notes = []
        if os.path.isdir(self.notes_dir):
            for fn in sorted(os.listdir(self.notes_dir)):
                if fn.endswith((".md", ".txt")):
                    try:
                        with open(os.path.join(self.notes_dir, fn), encoding="utf-8") as fh:
                            text = fh.read()
                    except UnicodeDecodeError:
                        # e.g. a note saved as Latin-1: keep the run going, keep provenance
                        with open(os.path.join(self.notes_dir, fn), encoding="utf-8", errors="replace") as fh:
                            text = fh.read()
                    except OSError:
                        continue  # unreadable or dangling symlink
                    notes.append({"source": "notes/" + fn, "text": text})
        return notes

    # ------------------------------------------- v2.2 pre-commitment / notes
    def _audit_proof(self, h: Dict[str, Any], action: str, detail: str, actor: str = "runtime") -> Dict[str, Any]:
        rec = {"at": now_iso(), "cycle": self.cycle, "actor": actor, "action": action, "detail": detail}
        h.setdefault("proof_criteria_audit", []).append(rec)
        return rec

    def set_proof_criteria(self, hypothesis_id: str, proof_criteria: Optional[str] = None,
                           review_by: Optional[str] = None, locked: Optional[bool] = None,
                           actor: str = "user") -> Dict[str, Any]:
        """User-facing update of the pre-committed proof criterion and/or review date.

        Supplying a non-empty proof_criteria locks it unless locked=False is passed explicitly.
        Passing proof_criteria="" clears it (and unlocks). locked=False unlocks without changing text.
        """
        h = self.get(hypothesis_id)
        if h.get("type") != "hypothesis":
            raise GraphError("%s is not a hypothesis" % hypothesis_id)
        if review_by is not None:
            rb, err = normalize_review_by(review_by)
            if err:
                raise SchemaError(err)
            if rb != str(h.get("review_by") or ""):
                self._audit_proof(h, "review_by_set", "review_by %r -> %r" % (h.get("review_by") or "", rb), actor)
            h["review_by"] = rb
        if proof_criteria is not None:
            pc = str(proof_criteria).strip()
            old = str(h.get("proof_criteria") or "")
            if pc != old:
                self._audit_proof(h, "proof_criteria_set", "proof_criteria %r -> %r" % (old, pc), actor)
            h["proof_criteria"] = pc
            if not pc:
                h["proof_criteria_locked"] = False
            elif locked is None:
                h["proof_criteria_locked"] = True
        if locked is not None and str(h.get("proof_criteria") or ""):
            if bool(locked) != bool(h.get("proof_criteria_locked", False)):
                self._audit_proof(h, "lock_changed", "proof_criteria_locked -> %s" % bool(locked), actor)
            h["proof_criteria_locked"] = bool(locked)
        h.setdefault("proof_criteria", "")
        h.setdefault("proof_criteria_locked", False)
        h.setdefault("review_by", "")
        h["updated_at"] = now_iso()
        # refresh the mirror first so save()'s markdown sync does not read the stale note
        # and mistake it for a user edit that undoes this change
        self._refresh_mirror(hypothesis_id)
        self.save()
        return h

    def _refresh_mirror(self, node_id: str) -> None:
        path = os.path.join(self.nodes_dir, node_id + ".md")
        n = self.state["nodes"].get(node_id)
        if n is None:
            return
        existing = None
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    existing = fh.read()
            except (OSError, UnicodeDecodeError):
                existing = None
        text = node_to_markdown(n, self.state.get("edges", []), self.full_evidence_trail(n["id"]) if n.get("type") == "hypothesis" else None)
        if existing is not None:
            text = merge_preserved(existing, text, set(n.keys()) | {"proof_criteria", "proof_criteria_locked", "review_by"})
        text = self._apply_user_proof_echo(n, text, existing)
        _atomic_write(path, text, fsync=False)

    def agent_update_proof_criteria(self, hypothesis_id: str, proof_criteria: Any = None,
                                    locked: Any = None, review_by: Any = None,
                                    actor: str = "agent", **kwargs: Any) -> Dict[str, Any]:
        """Apply an agent-proposed change to proof fields, refusing anything that touches a locked criterion.

        Agents never set or lock proof criteria themselves: on an unlocked hypothesis an agent
        proposal is also ignored (only the user pre-commits). Returns {"applied": bool, "reason": str}.
        """
        h = self.get(hypothesis_id)
        if h.get("type") != "hypothesis":
            raise GraphError("%s is not a hypothesis" % hypothesis_id)
        if "proof_criteria_locked" in kwargs:
            locked = kwargs.pop("proof_criteria_locked")
        if kwargs:
            raise TypeError("unexpected proof field(s): %s" % ", ".join(sorted(kwargs)))
        attempts = []
        cur = str(h.get("proof_criteria") or "")
        if proof_criteria is not None and str(proof_criteria or "").strip() != cur:
            attempts.append("proof_criteria %r -> %r" % (cur, proof_criteria))
        if locked is not None and bool(locked) != bool(h.get("proof_criteria_locked", False)):
            attempts.append("proof_criteria_locked -> %r" % (locked,))
        if review_by is not None and str(review_by or "").strip() != str(h.get("review_by") or ""):
            attempts.append("review_by %r -> %r" % (h.get("review_by") or "", review_by))
        if not attempts:
            return {"applied": False, "reason": "no change"}
        why = "locked" if h.get("proof_criteria_locked") else "user-owned"
        detail = "%s output tried to change %s proof fields (%s); ignored, stored values preserved" % (
            actor, why, "; ".join(attempts))
        self._audit_proof(h, "agent_mutation_rejected", detail, actor)
        return {"applied": False, "reason": detail}

    def _sync_user_proof(self, hid: str, h: Dict[str, Any], text: str, changes: List[Dict[str, Any]]) -> None:
        """Read a user-authored proof line (v2.4) from a hypothesis note mirror.

        The line is stored as h["user_proof"] and is never locked. It does not touch
        proof_criteria, the lock flag, or the swarm's suggested_test.
        """
        found = find_user_proof(text)
        stored = str(h.get("user_proof") or "")
        new = None
        if found["present"]:
            if found["value"] != stored:
                new = found["value"]
            if h.get("user_proof_source") != found["source"] and new is None:
                h["user_proof_source"] = found["source"]
        elif stored:
            # The line (or its echo) is gone from the note: the user removed it.
            new = ""
        if new is None:
            return
        if new:
            h["user_proof"] = new
            h["user_proof_source"] = found["source"]
            self._audit_proof(h, "user_proof_from_markdown", "user_proof %r -> %r (%s)" % (stored, new, found["source"]),
                              actor="user:markdown")
        else:
            h.pop("user_proof", None)
            h.pop("user_proof_source", None)
            self._audit_proof(h, "user_proof_removed", "user_proof %r removed from note" % (stored,),
                              actor="user:markdown")
        changes.append({"id": hid, "user_proof": new})

    @staticmethod
    def _apply_user_proof_echo(n: Dict[str, Any], text: str, existing: Optional[str]) -> str:
        """Keep exactly one echo of the stored user proof line in a hypothesis mirror."""
        if n.get("type") != "hypothesis":
            return text
        text = strip_user_proof_echo(text)
        up = str(n.get("user_proof") or "")
        if not up:
            return text
        found = find_user_proof(text)
        if found["present"] and found["value"] == up:
            return text  # the user's own line is still in the note; no echo needed
        return insert_user_proof_echo(text, up)

    def sync_from_markdown(self) -> List[Dict[str, Any]]:
        """Read user edits to proof_criteria / proof_criteria_locked / review_by from note mirrors."""
        changes: List[Dict[str, Any]] = []
        if not self.state or not os.path.isdir(self.nodes_dir):
            return changes
        for hid, h in list(self.state.get("nodes", {}).items()):
            if h.get("type") != "hypothesis":
                continue
            path = os.path.join(self.nodes_dir, hid + ".md")
            if not os.path.exists(path):
                continue
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            self._sync_user_proof(hid, h, text, changes)
            edits = read_note_proof_fields(text, h)
            for err in edits.get("errors", []):
                self._audit_proof(h, "markdown_edit_rejected", err, actor="user:markdown")
                changes.append({"id": hid, "error": err})
            if "proof_criteria" in edits:
                pc = edits["proof_criteria"]
                old = str(h.get("proof_criteria") or "")
                h["proof_criteria"] = pc
                if not pc:
                    h["proof_criteria_locked"] = False
                elif "proof_criteria_locked" in edits:
                    h["proof_criteria_locked"] = bool(edits["proof_criteria_locked"])
                else:
                    # user wrote or rewrote a criterion without touching the lock flag: lock by default
                    h["proof_criteria_locked"] = True
                self._audit_proof(h, "proof_criteria_from_markdown", "proof_criteria %r -> %r" % (old, pc),
                                  actor="user:markdown")
                changes.append({"id": hid, "proof_criteria": pc})
            if "proof_criteria_locked" in edits and "proof_criteria" not in edits:
                want = bool(edits["proof_criteria_locked"])
                if want and not str(h.get("proof_criteria") or ""):
                    want = False
                h["proof_criteria_locked"] = want
                self._audit_proof(h, "lock_from_markdown", "proof_criteria_locked -> %s" % want, actor="user:markdown")
                changes.append({"id": hid, "proof_criteria_locked": want})
            elif "proof_criteria_locked" in edits and edits["proof_criteria_locked"] is False:
                h["proof_criteria_locked"] = False
                self._audit_proof(h, "lock_from_markdown", "proof_criteria_locked -> False", actor="user:markdown")
            if "review_by" in edits:
                self._audit_proof(h, "review_by_from_markdown", "review_by %r -> %r" % (
                    h.get("review_by") or "", edits["review_by"]), actor="user:markdown")
                h["review_by"] = edits["review_by"]
                changes.append({"id": hid, "review_by": edits["review_by"]})
        # Refresh mirrors of edited notes right away so a second sync before the next
        # save does not re-read the stale frontmatter/section and undo the user's edit.
        edited = {c["id"] for c in changes if "error" not in c}
        edges = self.state.get("edges", [])
        for hid in edited:
            path = os.path.join(self.nodes_dir, hid + ".md")
            n = self.state["nodes"][hid]
            try:
                with open(path, encoding="utf-8") as fh:
                    existing = fh.read()
            except (OSError, UnicodeDecodeError):
                existing = None
            text = node_to_markdown(n, edges, self.full_evidence_trail(hid) if n.get("type") == "hypothesis" else None)
            if existing is not None:
                text = merge_preserved(existing, text, set(n.keys()) | {"proof_criteria", "proof_criteria_locked", "review_by"})
            text = self._apply_user_proof_echo(n, text, existing)
            _atomic_write(path, text, fsync=False)
        return changes

    def ingest_notes_folder(self, folder: str, hypothesis_id: Optional[str] = None,
                            skip_generated: bool = True) -> Dict[str, Any]:
        """Read-only import of a folder of Markdown notes as provenance-backed Evidence nodes.

        Source files are only read, never modified. Idempotent: a note is imported once per
        (relative path, content sha256); re-running skips unchanged notes, and a changed note
        becomes a new evidence version.
        """
        folder = os.path.abspath(folder)
        if not os.path.isdir(folder):
            raise GraphError("notes folder not found: %s" % folder)
        if hypothesis_id is not None:
            h = self.get(hypothesis_id)
            if h.get("type") != "hypothesis":
                raise GraphError("%s is not a hypothesis" % hypothesis_id)
        seen = {}
        for ev in self.nodes_of_type("evidence"):
            prov = ev.get("provenance") or {}
            if prov.get("ingested_from") == "notes_folder":
                seen[(prov.get("vault_root"), prov.get("relative_path"), prov.get("content_sha256"))] = ev["id"]
        created, skipped, linked = [], [], []
        nodes_dir = os.path.abspath(self.nodes_dir)
        data_dir = os.path.abspath(self.data_dir)
        unreadable: List[Dict[str, str]] = []
        skipped_generated: List[str] = []
        for path in iter_markdown_files(folder):
            ap = os.path.abspath(path)
            if skip_generated and os.path.dirname(ap) == nodes_dir:
                continue  # our own generated node mirrors are not source notes
            if skip_generated and (ap == data_dir or ap.startswith(data_dir + os.sep)): 
                # runtime inside the imported vault: its own harvest, copied notes and traces are not source notes
                skipped_generated.append(os.path.relpath(path, folder).replace(os.sep, "/"))
                continue
            if not os.path.exists(path):
                unreadable.append({"relative_path": os.path.relpath(path, folder).replace(os.sep, "/"),
                                   "reason": "broken symlink or missing file"})
                continue
            try:
                info = describe_note(path, folder)
            except OSError as exc:
                unreadable.append({"relative_path": os.path.relpath(path, folder).replace(os.sep, "/"),
                                   "reason": str(exc)})
                continue
            key = (folder, info["relative_path"], info["sha256"])
            if key in seen:
                skipped.append({"relative_path": info["relative_path"], "evidence_id": seen[key]})
                continue
            targets = [hypothesis_id] if hypothesis_id else [
                x for x in info["hypothesis_ids"]
                if self.state["nodes"].get(x, {}).get("type") == "hypothesis"]
            prov = {
                "ingested_from": "notes_folder",
                "vault_root": folder,
                "file_path": info["path"],
                "relative_path": info["relative_path"],
                "content_sha256": info["sha256"],
                "file_mtime": info["mtime"],
                "wikilinks": info["wikilinks"],
                "headings": info["headings"],
                "title": info["title"],
                "tags": info["tags"],
                "excerpt": info["excerpt"],
                "read_only": True,
            }
            eid = self._next_id("EV")
            ev = Evidence(id=eid, source="vault:" + info["relative_path"], evidence_type="user_note",
                          direction=info["direction"] if targets else "mixed", strength=0.5,
                          summary=info["summary"], provenance=prov, hypothesis_ids=list(targets))
            ev.validate()
            self.state["nodes"][eid] = to_dict(ev)
            for t in targets:
                et = {"supports": "SUPPORTS", "contradicts": "CONTRADICTS"}.get(ev.direction)
                if et:
                    self.add_edge(eid, t, et, meta={"strength": ev.strength, "ingested": True}, save=False)
                else:
                    self.add_edge(eid, t, "SUPPORTS", meta={"strength": ev.strength, "mixed": True}, save=False)
                    self.add_edge(eid, t, "CONTRADICTS", meta={"strength": ev.strength, "mixed": True}, save=False)
                linked.append({"evidence_id": eid, "hypothesis_id": t})
            seen[key] = eid
            created.append({"evidence_id": eid, "relative_path": info["relative_path"],
                            "wikilinks": info["wikilinks"], "linked_hypotheses": list(targets)})
        self.save()
        return {"folder": folder, "read_only": True, "created": created, "skipped_unchanged": skipped,
                "linked": linked, "created_count": len(created), "skipped_count": len(skipped),
                "skipped_unreadable": unreadable, "skipped_runtime_files": skipped_generated}

    def mark_explored(self, node_id: str, bucket: str) -> None:
        n = self.get(node_id)
        n["last_explored_at"] = now_iso()
        n["last_explored_cycle"] = self.cycle
        self.state["exploration_log"].append({"cycle": self.cycle, "node_id": node_id, "bucket": bucket,
                                              "at": n["last_explored_at"]})
        self.save()

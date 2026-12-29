"""Obsidian / Markdown helpers for Hypothesis Swarm v2.2 (standard library only).

- Minimal YAML-frontmatter reader for the subset Hypothesis Swarm writes plus
  common Obsidian properties (scalars, block lists, inline lists, nested maps).
- Reading user-edited proof_criteria / proof_criteria_locked / review_by back
  from a hypothesis note mirror.
- Preserving user-written content and custom frontmatter properties when the
  Markdown mirror is re-exported.
- Read-only description of an existing folder of Markdown notes for ingestion.
"""
from __future__ import annotations

import datetime
import hashlib
import os
import re
import json
from typing import Any, Dict, List, Optional, Tuple

USER_NOTES_START = "<!-- user-notes:start -->"
USER_NOTES_END = "<!-- user-notes:end -->"

OWNED_HEADINGS = (
    "confidence", "key assumptions", "predicted outcome", "evidence trail",
    "suggested next test", "proof criteria", "proof criteria (locked)", "user proof", "links", "provenance",
)

PROOF_HEADING_RE = re.compile(r"^##\s+Proof Criteria(?:\s*\(Locked\))?\s*$", re.IGNORECASE)
H2_RE = re.compile(r"^##\s+(.*?)\s*$")
WIKILINK_RE = re.compile(r"\[\[([^\]|#^]+)(?:[#^][^\]|]*)?(?:\|[^\]]*)?\]\]")
PLACEHOLDERS = {"", "_none_", "_not set_", "none", "(none)"}


def split_frontmatter(text: str) -> Tuple[Optional[str], str]:
    if not text.startswith("---"):
        return None, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    return None, text


def _split_inline(inner: str) -> List[str]:
    parts, buf, quote = [], [], None
    for ch in inner:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch == ",":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return [p for p in parts if p.strip()]


def _scalar(raw: str) -> Any:
    s = raw.strip()
    if s == "":
        return ""
    if s in ("null", "~", "Null", "NULL"):
        return None
    if s[0] == '"' and s[-1] == '"' and len(s) >= 2:
        try:
            return json.loads(s)
        except ValueError:
            return s[1:-1]
    if s[0] == "'" and s[-1] == "'" and len(s) >= 2:
        return s[1:-1].replace("''", "'")
    low = s.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_scalar(p) for p in _split_inline(inner)] if inner else []
    if s == "{}":
        return {}
    if re.fullmatch(r"[-+]?\d+", s):
        return int(s)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+)([eE][-+]?\d+)?", s):
        return float(s)
    return s


_KEY_RE = re.compile(r"^(\s*)([^\s:#][^:]*?)\s*:(?:\s+(.*))?\s*$")


def frontmatter_blocks(fm: Optional[str]) -> List[Tuple[str, List[str]]]:
    blocks: List[Tuple[str, List[str]]] = []
    if not fm:
        return blocks
    for line in fm.split("\n"):
        m = _KEY_RE.match(line)
        if m and not line.startswith((" ", "\t", "-")):
            blocks.append((m.group(2).strip().strip("\"'"), [line]))
        elif blocks:
            blocks[-1][1].append(line)
        elif line.strip():
            blocks.append(("", [line]))
    return blocks


def parse_frontmatter(fm: Optional[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, raw in frontmatter_blocks(fm):
        if not key:
            continue
        m = _KEY_RE.match(raw[0])
        val = m.group(3) if m else None
        rest = [ln for ln in raw[1:] if ln.strip()]
        if val is not None and val.strip() in ("|", ">", "|-", ">-"):
            out[key] = "\n".join(ln.strip() for ln in rest)
        elif val is not None and val.strip() != "":
            out[key] = _scalar(val)
        elif rest and all(ln.strip().startswith("-") for ln in rest):
            out[key] = [_scalar(ln.strip()[1:]) for ln in rest]
        elif rest:
            sub: Dict[str, Any] = {}
            for ln in rest:
                mm = _KEY_RE.match(ln)
                if mm:
                    sub[mm.group(2).strip()] = _scalar(mm.group(3) or "")
            out[key] = sub
        else:
            out[key] = ""
    return out


def normalize_review_by(value: Any) -> Tuple[str, Optional[str]]:
    if value is None:
        return "", None
    if isinstance(value, datetime.datetime):
        return value.date().isoformat(), None
    if isinstance(value, datetime.date):
        return value.isoformat(), None
    s = str(value).strip()
    if s.lower() in PLACEHOLDERS:
        return "", None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return "", "review_by must be an ISO date YYYY-MM-DD, got %r" % (s,)
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        return "", "review_by is not a valid calendar date: %r" % (s,)
    return s, None


def review_status(review_by: str, today: Optional[datetime.date] = None) -> str:
    if not review_by:
        return ""
    iso, err = normalize_review_by(review_by)
    if err or not iso:
        return "invalid"
    today = today or datetime.date.today()
    d = datetime.date.fromisoformat(iso)
    if d < today:
        return "overdue"
    if d == today:
        return "due"
    return "upcoming"


def _clean_section(lines: List[str]) -> str:
    txt = "\n".join(lines).strip()
    return "" if txt.lower() in PLACEHOLDERS else txt


def proof_section(body: str) -> Tuple[bool, str]:
    lines = body.split("\n")
    for i, ln in enumerate(lines):
        if PROOF_HEADING_RE.match(ln.strip()):
            j = i + 1
            buf: List[str] = []
            while j < len(lines) and not H2_RE.match(lines[j].strip()):
                if lines[j].strip() == USER_NOTES_START:
                    break
                buf.append(lines[j])
                j += 1
            # tolerate a "Review by:" line a user may add inside the section; the date lives in frontmatter
            buf = [b for b in buf if not re.match(r"^\s*Review by:", b, re.IGNORECASE)]
            # v2.4: "Proof: ..." style lines (and the echo of a stored user proof line) are the
            # user's separate proof line, not the v2.2 pre-committed criterion.
            buf = _drop_user_proof_lines(buf)
            return True, _clean_section(buf)
    return False, ""


def read_note_proof_fields(text: str, stored: Dict[str, Any]) -> Dict[str, Any]:
    fm_text, body = split_frontmatter(text)
    fm = parse_frontmatter(fm_text)
    res: Dict[str, Any] = {"errors": []}
    stored_pc = str(stored.get("proof_criteria") or "")
    stored_locked = bool(stored.get("proof_criteria_locked", False))
    stored_rb = str(stored.get("review_by") or "")

    present, sec = proof_section(body)
    fm_has_pc = "proof_criteria" in fm
    fm_pc = fm.get("proof_criteria")
    fm_pc = "" if fm_pc is None else str(fm_pc).strip()
    if fm_pc.lower() in PLACEHOLDERS:
        fm_pc = ""
    chosen = None
    if present and sec != stored_pc:
        chosen = sec
    elif fm_has_pc and fm_pc != stored_pc:
        chosen = fm_pc
    if chosen is not None:
        res["proof_criteria"] = chosen

    if "proof_criteria_locked" in fm and isinstance(fm.get("proof_criteria_locked"), bool):
        if fm["proof_criteria_locked"] != stored_locked:
            res["proof_criteria_locked"] = fm["proof_criteria_locked"]

    if "review_by" in fm:
        rb, err = normalize_review_by(fm.get("review_by"))
        if err:
            res["errors"].append(err)
        elif rb != stored_rb:
            res["review_by"] = rb
    return res


# ------------------------------------------------ v2.4 user proof line ---
# A user-authored "what would count as proof" line. Unlike the v2.2 proof_criteria
# pre-commitment it is never locked and never gates status: it is kept beside the
# swarm's own suggested next test so the harvest can show both and flag mismatches.
USER_PROOF_FM_KEYS = ("user_proof", "proof_criterion", "proof")
USER_PROOF_LABELS = r"(?:what\s+would\s+count\s+as\s+proof|proof\s+criteri(?:on|a)|user\s+proof|proof)"
USER_PROOF_LINE_RE = re.compile(
    r"^\s{0,3}(?:[-*+]\s+)?(?:\*\*|__)?\s*" + USER_PROOF_LABELS + r"\s*(?:\*\*|__)?\s*:\s*(?:\*\*|__)?\s*(.*?)\s*(?:\*\*|__)?\s*$",
    re.IGNORECASE)
USER_PROOF_HEADING_RE = re.compile(
    r"^\s{0,3}#{1,6}\s+(?:what\s+would\s+count\s+as\s+proof|my\s+proof|user\s+proof|proof)\s*:?\s*#*\s*$",
    re.IGNORECASE)
USER_PROOF_ECHO_RE = re.compile(r"^\s*<!--\s*user-proof\s*-->\s*$")
USER_PROOF_HEADING_TEXT = "## User proof"
FENCE_RE = re.compile(r"^\s{0,3}(~~~|```)")
ANY_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+")


def _proof_value(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        v = " ".join(str(x) for x in v)
    s = str(v).strip()
    return "" if s.lower() in PLACEHOLDERS else s


def _drop_user_proof_lines(lines: List[str]) -> List[str]:
    out: List[str] = []
    skip_echo_text = False
    for ln in lines:
        if USER_PROOF_ECHO_RE.match(ln):
            skip_echo_text = True
            continue
        if skip_echo_text:
            skip_echo_text = False
            continue
        if USER_PROOF_LINE_RE.match(ln) and not ANY_HEADING_RE.match(ln):
            continue
        out.append(ln)
    return out


def find_user_proof(text: str) -> Dict[str, Any]:
    """Locate a user-authored proof line in a hypothesis note.

    Returns {"present": bool, "value": str, "source": str, "echo": Optional[str]}.
    Body syntax wins over frontmatter aliases; the generated echo comment records
    what was stored last time so a deleted line can be told apart from a stale one.
    """
    fm_text, body = split_frontmatter(text)
    fm = parse_frontmatter(fm_text)
    lines = body.split("\n")
    echo: Optional[str] = None
    body_hit: Optional[Tuple[str, str]] = None
    in_fence = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        if FENCE_RE.match(ln):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        m = USER_PROOF_ECHO_RE.match(ln)
        if m:
            echo = m.group(1)
            i += 1
            continue
        if body_hit is None and USER_PROOF_HEADING_RE.match(ln):
            j = i + 1
            buf: List[str] = []
            while j < len(lines) and not ANY_HEADING_RE.match(lines[j]) and lines[j].strip() != USER_NOTES_START:
                if not USER_PROOF_ECHO_RE.match(lines[j]):
                    buf.append(lines[j])
                j += 1
            val = _proof_value(_clean_section(buf))
            if val:
                body_hit = (val, "section:" + ln.strip().lstrip("#").strip())
            i = j
            continue
        if body_hit is None and not ANY_HEADING_RE.match(ln):
            m = USER_PROOF_LINE_RE.match(ln)
            if m:
                val = _proof_value(m.group(1))
                if val:
                    label = re.sub(r"^[\s\-*+_]*(?:\*\*)?", "", ln).split(":")[0].strip(" *_").lower()
                    body_hit = (val, "line:" + re.sub(r"\s+", " ", label))
        i += 1
    if body_hit is not None:
        return {"present": True, "value": body_hit[0], "source": body_hit[1], "echo": echo}
    for key in USER_PROOF_FM_KEYS:
        if key in fm:
            val = _proof_value(fm.get(key))
            if val:
                return {"present": True, "value": val, "source": "frontmatter:" + key, "echo": echo}
    return {"present": False, "value": "", "source": "", "echo": echo}


def render_user_proof_echo(value: str) -> List[str]:
    return ["<!-- user-proof -->", value]


def strip_user_proof_echo(text: str) -> str:
    """Remove the generated echo (marker + following text line) and its generated heading."""
    lines = text.split("\n")
    out: List[str] = []
    i = 0
    while i < len(lines):
        if USER_PROOF_ECHO_RE.match(lines[i]):
            i += 2
            while out and out[-1].strip() == "":
                out.pop()
            if out and out[-1].strip() == USER_PROOF_HEADING_TEXT:
                out.pop()
            out.append("")
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def insert_user_proof_echo(text: str, value: str) -> str:
    """Place the stored user proof line in the note, before '## Links' when possible."""
    block = [USER_PROOF_HEADING_TEXT, ""] + render_user_proof_echo(value) + [""]
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        if ln.strip().lower() == "## links":
            return "\n".join(lines[:i] + block + lines[i:])
    return text.rstrip("\n") + "\n\n" + "\n".join(block).rstrip("\n") + "\n"


def _is_owned_heading(title: str) -> bool:
    return title.strip().lower() in OWNED_HEADINGS


def extract_user_content(existing: str, owned_keys: set) -> Dict[str, Any]:
    fm_text, body = split_frontmatter(existing)
    custom_fm: List[str] = []
    for key, raw in frontmatter_blocks(fm_text):
        if not key or key not in owned_keys:
            custom_fm.extend(raw)
    lines = body.split("\n")
    regions: List[str] = []
    consumed = set()
    i = 0
    while i < len(lines):
        if lines[i].strip() == USER_NOTES_START:
            j = i + 1
            while j < len(lines) and lines[j].strip() != USER_NOTES_END:
                j += 1
            end = j if j < len(lines) else len(lines) - 1
            regions.append("\n".join(lines[i:end + 1]).strip("\n"))
            consumed.update(range(i, end + 1))
            i = end + 1
            continue
        i += 1
    i = 0
    while i < len(lines):
        m = H2_RE.match(lines[i].strip())
        if m and i not in consumed and not _is_owned_heading(m.group(1)):
            j = i + 1
            while j < len(lines) and not H2_RE.match(lines[j].strip()) and j not in consumed:
                j += 1
            regions.append("\n".join(lines[i:j]).strip("\n"))
            consumed.update(range(i, j))
            i = j
            continue
        i += 1
    last_links = None
    for k, ln in enumerate(lines):
        if ln.strip().lower() == "## links":
            last_links = k
    if last_links is not None:
        k = last_links + 1
        while k < len(lines) and (not lines[k].strip() or lines[k].lstrip().startswith("- ")
                                  or lines[k].strip() == "_none_"):
            k += 1
        tail_txt = "\n".join(lines[t] for t in range(k, len(lines)) if t not in consumed).strip("\n")
        if tail_txt.strip():
            regions.append(tail_txt)
    seen, uniq = set(), []
    for r in regions:
        if r.strip() and r not in seen:
            seen.add(r)
            uniq.append(r)
    return {"custom_frontmatter": custom_fm, "regions": uniq}


def merge_preserved(existing: Optional[str], generated: str, owned_keys: set) -> str:
    if not existing:
        return generated
    keep = extract_user_content(existing, owned_keys)
    out = generated
    if keep["custom_frontmatter"]:
        fm_text, body = split_frontmatter(out)
        if fm_text is not None:
            out = "---\n" + fm_text.rstrip("\n") + "\n" + "\n".join(keep["custom_frontmatter"]) + "\n---" + body
            if not body.startswith("\n"):
                out = "---\n" + fm_text.rstrip("\n") + "\n" + "\n".join(keep["custom_frontmatter"]) + "\n---\n" + body
    if keep["regions"]:
        out = out.rstrip("\n") + "\n\n" + "\n\n".join(keep["regions"]) + "\n"
    return out


def iter_markdown_files(folder: str) -> List[str]:
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            if fn.lower().endswith((".md", ".markdown", ".txt")):
                found.append(os.path.join(dirpath, fn))
    return found


def _utf8_safe(s: str) -> str:
    """File names on Linux may hold bytes that are not valid UTF-8 (shown as surrogates).
    Replace those so paths and titles can be stored as JSON/Markdown without failing the import."""
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return s.encode("utf-8", "replace").decode("utf-8")


def describe_note(path: str, folder: str) -> Dict[str, Any]:
    with open(path, "rb") as fh:
        raw = fh.read()
    text = raw.decode("utf-8", errors="replace")
    fm_text, body = split_frontmatter(text)
    fm = parse_frontmatter(fm_text)
    headings = [m.group(1).strip() for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", body, re.MULTILINE)]
    links: List[str] = []
    for m in WIKILINK_RE.finditer(text):
        t = m.group(1).strip()
        if t and t not in links:
            links.append(t)
    if isinstance(fm.get("title"), str) and fm.get("title"):
        title = fm["title"]
    elif headings:
        title = headings[0]
    else:
        title = os.path.splitext(os.path.basename(path))[0]
    para: List[str] = []
    for ln in body.split("\n"):
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith("<!--"):
            if para:
                break
            continue
        para.append(s.lstrip("-* ").strip())
    summary = " ".join(para).strip()
    if len(summary) > 400:
        summary = summary[:397].rstrip() + "..."
    excerpt = body.strip()[:2000]
    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(path), datetime.timezone.utc).replace(microsecond=0)
    tags = fm.get("tags")
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    hyp_ids: List[str] = []
    cands = list(links)
    if isinstance(fm.get("hypothesis_id"), str):
        cands.append(fm["hypothesis_id"])
    if isinstance(fm.get("hypothesis_ids"), list):
        cands.extend(str(x) for x in fm["hypothesis_ids"])
    for cand in cands:
        mm = re.fullmatch(r"(H-\d{4})", str(cand).strip())
        if mm and mm.group(1) not in hyp_ids:
            hyp_ids.append(mm.group(1))
    direction = fm.get("direction") if fm.get("direction") in ("supports", "contradicts", "mixed") else "mixed"
    return {
        "path": _utf8_safe(os.path.abspath(path)),
        "relative_path": _utf8_safe(os.path.relpath(path, folder).replace(os.sep, "/")),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "mtime": mtime.isoformat(),
        "title": _utf8_safe(title),
        "headings": headings,
        "wikilinks": links,
        "summary": _utf8_safe(summary or title),
        "excerpt": excerpt,
        "tags": list(tags) if isinstance(tags, list) else [],
        "hypothesis_ids": hyp_ids,
        "direction": direction,
        "frontmatter_id": fm.get("id"),
        "frontmatter_type": fm.get("type"),
    }


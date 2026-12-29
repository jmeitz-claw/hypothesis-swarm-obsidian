"""External search hook with a local provenance cache.

Providers return result dicts:
    {query, url, title, excerpt, retrieved_at, method}

- NoneSearchProvider: default; returns nothing, so offline runs stay self-contained.
- FileSearchProvider: reads results from a local JSON file (deterministic tests, custom feeds).
    Accepted shapes: a list of results, or {"results": [...]}, or {"<query substring>": [...]}.
- WikipediaSearchProvider: opt-in query to Wikipedia's public search API (stdlib urllib);
    returns [] on any network or parse error.

CachedSearchAdapter wraps a provider and persists every query's results in
data/search_cache.json, keyed by provider + normalized query.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from .graph_store import _atomic_write, features
from .schema import now_iso


def _norm(q: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (q or "").lower()))


class ExternalSearchProvider:
    name = "base"

    def search(self, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        raise NotImplementedError


class NoneSearchProvider(ExternalSearchProvider):
    name = "none"

    def search(self, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        return []


class FileSearchProvider(ExternalSearchProvider):
    name = "file"

    def __init__(self, path: str):
        self.path = path
        with open(path, encoding="utf-8") as fh:
            self.data = json.load(fh)

    def search(self, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        data = self.data
        if isinstance(data, dict) and "results" in data:
            pool = list(data["results"])
        elif isinstance(data, list):
            pool = list(data)
        elif isinstance(data, dict):
            pool = []
            nq = _norm(query)
            for key, vals in data.items():
                if _norm(key) and _norm(key) in nq:
                    pool.extend(vals)
        else:
            pool = []
        qf = features(query)
        scored = []
        for r in pool:
            text = " ".join(str(r.get(k, "")) for k in ("title", "excerpt", "query"))
            overlap = len(qf & features(text))
            if overlap < 2 and not r.get("always"):
                continue
            scored.append((overlap, r))
        scored.sort(key=lambda x: -x[0])
        out = []
        for _, r in scored[:limit]:
            out.append({
                "query": query,
                "url": r.get("url", ""),
                "title": r.get("title", ""),
                "excerpt": r.get("excerpt", ""),
                "retrieved_at": r.get("retrieved_at") or now_iso(),
                "method": "file_search:" + os.path.basename(self.path),
                **({"direction": r["direction"]} if r.get("direction") else {}),
            })
        return out


class WikipediaSearchProvider(ExternalSearchProvider):
    name = "wikipedia"
    endpoint = "https://en.wikipedia.org/w/api.php"

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        self.errors: List[str] = []

    def search(self, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        params = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query,
                                         "srlimit": limit, "format": "json", "utf8": 1})
        req = urllib.request.Request(self.endpoint + "?" + params,
                                     headers={"User-Agent": "hypothesis-swarm/0.2 (local research tool)"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            hits = data.get("query", {}).get("search", [])
        except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
            self.errors.append(type(exc).__name__ + ": " + str(exc)[:160])
            return []
        out = []
        for h in hits[:limit]:
            title = h.get("title", "")
            excerpt = re.sub(r"<[^>]+>", "", h.get("snippet", ""))
            out.append({
                "query": query,
                "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                "title": title,
                "excerpt": excerpt,
                "retrieved_at": now_iso(),
                "method": "wikipedia_search_api",
            })
        return out


class CachedSearchAdapter:
    def __init__(self, provider: ExternalSearchProvider, cache_path: Optional[str] = None):
        self.provider = provider
        self.cache_path = cache_path
        self.cache: Dict[str, Any] = {}
        if cache_path and os.path.exists(cache_path):
            try:
                with open(cache_path, encoding="utf-8") as fh:
                    self.cache = json.load(fh)
            except (OSError, ValueError):
                self.cache = {}
        self.hits = 0
        self.misses = 0

    def search(self, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        key = self.provider.name + "::" + _norm(query)
        entry = self.cache.get(key)
        if entry is not None:
            self.hits += 1
            return [dict(r, cache_hit=True) for r in entry["results"][:limit]]
        self.misses += 1
        results = self.provider.search(query, limit=limit)
        # do not cache empty results from a failed network call, so a later run can retry
        if results or self.provider.name in ("none", "file"):
            self.cache[key] = {"query": query, "provider": self.provider.name,
                               "cached_at": now_iso(), "results": results}
            self.save()
        return [dict(r, cache_hit=False) for r in results]

    def save(self) -> None:
        if self.cache_path:
            _atomic_write(self.cache_path, json.dumps(self.cache, indent=1, ensure_ascii=False) + "\n")


SEARCH_PROVIDERS = ("none", "file", "wikipedia")


def make_search(kind: str = "none", data_dir: Optional[str] = None,
                file_path: Optional[str] = None) -> Optional[CachedSearchAdapter]:
    if kind == "none":
        return None
    if kind == "file":
        if not file_path:
            raise ValueError("--search file requires --search-file PATH")
        provider: ExternalSearchProvider = FileSearchProvider(file_path)
    elif kind == "wikipedia":
        provider = WikipediaSearchProvider()
    else:
        raise ValueError("unknown search provider %r" % (kind,))
    cache = os.path.join(data_dir, "search_cache.json") if data_dir else None
    return CachedSearchAdapter(provider, cache)

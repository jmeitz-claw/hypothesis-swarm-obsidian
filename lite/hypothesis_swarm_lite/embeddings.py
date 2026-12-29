"""Similarity / embedding indexes for novelty checks and semantic diversity.

All implementations satisfy the EmbeddingIndex interface from graph_store:
    similarity(text_a, text_b) -> float in 0..1
    nearest(text, corpus, k) -> [(id, score)]

- JaccardIndex (graph_store): token + word-bigram Jaccard, the original MVP index.
- TfIdfCosineIndex: stdlib TF-IDF over word tokens + character 3-grams, cosine.
  Default for the CLI. Persists its document corpus to data/embeddings.json.
- OllamaEmbeddingIndex: real embeddings from an Ollama /api/embed endpoint via
  urllib, with a persisted vector cache in data/embeddings.json. Falls back to
  TfIdfCosineIndex automatically when the endpoint is unreachable.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .graph_store import EmbeddingIndex, JaccardIndex, _atomic_write, tokenize


def _char_ngrams(text: str, n: int = 3) -> List[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    grams: List[str] = []
    for w in words:
        padded = "_" + w + "_"
        if len(padded) <= n:
            grams.append("#" + padded)
        else:
            grams.extend("#" + padded[i:i + n] for i in range(len(padded) - n + 1))
    return grams


def tfidf_terms(text: str) -> List[str]:
    """Word tokens (lightly stemmed, stopwords removed) plus character 3-grams."""
    return ["w:" + t for t in tokenize(text)] + ["c:" + g for g in _char_ngrams(text)]


def _cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(b) < len(a):
        a, b = b, a
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    if na == 0 or nb == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _load_json(path: Optional[str]) -> Dict[str, Any]:
    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}
    return {}


class TfIdfCosineIndex(EmbeddingIndex):
    name = "tfidf"

    def __init__(self, cache_path: Optional[str] = None):
        self.cache_path = cache_path
        self.docs: Dict[str, str] = {}
        cached = _load_json(cache_path)
        if cached.get("backend") == "tfidf":
            self.docs = dict(cached.get("docs", {}))
        self._df: Dict[str, int] = {}
        self._n = 0
        self._dirty = True

    # ---------------------------------------------------------- corpus
    def add(self, doc_id: str, text: str) -> None:
        if self.docs.get(doc_id) != text:
            self.docs[doc_id] = text
            self._dirty = True

    def fit(self, docs: Dict[str, str]) -> None:
        for k, v in docs.items():
            self.add(k, v)

    def _recompute_df(self) -> None:
        df: Dict[str, int] = {}
        for text in self.docs.values():
            for term in set(tfidf_terms(text)):
                df[term] = df.get(term, 0) + 1
        self._df, self._n, self._dirty = df, len(self.docs), False

    def vector(self, text: str) -> Dict[str, float]:
        if self._dirty:
            self._recompute_df()
        tf: Dict[str, int] = {}
        for term in tfidf_terms(text):
            tf[term] = tf.get(term, 0) + 1
        n = self._n
        vec = {}
        for term, count in tf.items():
            idf = math.log((1 + n) / (1 + self._df.get(term, 0))) + 1.0
            # character grams are numerous; down-weight them relative to words
            weight = 0.5 if term.startswith("c:") else 1.0
            vec[term] = (1.0 + math.log(count)) * idf * weight
        return vec

    def similarity(self, text_a: str, text_b: str) -> float:
        if (text_a or "").strip().lower() == (text_b or "").strip().lower():
            return 1.0
        return _cosine(self.vector(text_a), self.vector(text_b))

    def save(self) -> None:
        if self.cache_path:
            _atomic_write(self.cache_path, json.dumps({"backend": "tfidf", "docs": self.docs}, indent=1,
                                                      ensure_ascii=False) + "\n")


class OllamaEmbeddingIndex(EmbeddingIndex):
    """Embeddings from Ollama (POST /api/embed), cached on disk, TF-IDF fallback.

    Environment:
      HSWARM_EMBED_BASE_URL  default http://127.0.0.1:11434
      HSWARM_EMBED_MODEL     default nomic-embed-text
      HSWARM_EMBED_TIMEOUT   seconds, default 30
    """

    name = "ollama"

    def __init__(self, cache_path: Optional[str] = None, base_url: Optional[str] = None,
                 model: Optional[str] = None, fallback: Optional[EmbeddingIndex] = None):
        self.cache_path = cache_path
        base = base_url or os.environ.get("HSWARM_EMBED_BASE_URL", "http://127.0.0.1:11434")
        self.base_url = base.rstrip("/")
        if self.base_url.endswith("/v1"):
            self.base_url = self.base_url[:-3]
        self.model = model or os.environ.get("HSWARM_EMBED_MODEL", "nomic-embed-text")
        self.timeout = float(os.environ.get("HSWARM_EMBED_TIMEOUT", "30"))
        self.fallback = fallback or TfIdfCosineIndex(cache_path=None)
        self.cache: Dict[str, List[float]] = {}
        cached = _load_json(cache_path)
        if cached.get("backend") == "ollama" and cached.get("model") == self.model:
            self.cache = dict(cached.get("vectors", {}))
        self.available: Optional[bool] = None
        self.fallback_events: List[str] = []
        self.docs: Dict[str, str] = {}

    def add(self, doc_id: str, text: str) -> None:
        self.docs[doc_id] = text
        if hasattr(self.fallback, "add"):
            self.fallback.add(doc_id, text)

    def fit(self, docs: Dict[str, str]) -> None:
        for k, v in docs.items():
            self.add(k, v)

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha256((text or "").strip().lower().encode("utf-8")).hexdigest()[:24]

    def _fetch(self, texts: List[str]) -> List[List[float]]:
        body = json.dumps({"model": self.model, "input": texts}).encode("utf-8")
        req = urllib.request.Request(self.base_url + "/api/embed", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        vecs = data.get("embeddings")
        if not vecs or len(vecs) != len(texts):
            raise ValueError("unexpected embeddings response")
        return vecs

    def embed(self, text: str) -> Optional[List[float]]:
        key = self._key(text)
        if key in self.cache:
            return self.cache[key]
        if self.available is False:
            return None
        try:
            vec = self._fetch([text])[0]
        except (urllib.error.URLError, OSError, ValueError, KeyError, TimeoutError) as exc:
            self.available = False
            self.fallback_events.append(type(exc).__name__ + ": " + str(exc)[:160])
            return None
        self.available = True
        self.cache[key] = vec
        return vec

    def similarity(self, text_a: str, text_b: str) -> float:
        if (text_a or "").strip().lower() == (text_b or "").strip().lower():
            return 1.0
        va, vb = self.embed(text_a), self.embed(text_b)
        if va is None or vb is None:
            return self.fallback.similarity(text_a, text_b)
        dot = sum(x * y for x, y in zip(va, vb))
        na = math.sqrt(sum(x * x for x in va))
        nb = math.sqrt(sum(y * y for y in vb))
        if na == 0 or nb == 0:
            return 0.0
        return max(0.0, min(1.0, dot / (na * nb)))

    @property
    def active_backend(self) -> str:
        return "tfidf-fallback" if self.available is False else "ollama"

    def save(self) -> None:
        if self.cache_path:
            _atomic_write(self.cache_path, json.dumps({"backend": "ollama", "model": self.model,
                                                       "vectors": self.cache, "docs": self.docs},
                                                      ensure_ascii=False) + "\n")


EMBED_BACKENDS = ("tfidf", "ollama", "jaccard")


def make_index(backend: str = "tfidf", data_dir: Optional[str] = None) -> EmbeddingIndex:
    cache = os.path.join(data_dir, "embeddings.json") if data_dir else None
    if backend == "jaccard":
        idx: EmbeddingIndex = JaccardIndex()
    elif backend == "ollama":
        idx = OllamaEmbeddingIndex(cache_path=cache)
    elif backend == "tfidf":
        idx = TfIdfCosineIndex(cache_path=cache)
    else:
        raise ValueError("unknown embed backend %r (choose from %s)" % (backend, ", ".join(EMBED_BACKENDS)))
    idx.name = getattr(idx, "name", backend)
    return idx


def index_corpus(store) -> Dict[str, str]:
    docs = {}
    for n in store.state.get("nodes", {}).values():
        if n.get("type") == "hypothesis":
            docs[n["id"]] = n.get("statement", "")
        elif n.get("type") == "gap":
            docs[n["id"]] = n.get("question", "")
    return docs


def attach_index(store, backend: str = "tfidf"):
    """Give a loaded GraphStore the requested index, fitted on current hypotheses and gaps."""
    idx = make_index(backend, store.data_dir)
    if hasattr(idx, "fit"):
        idx.fit(index_corpus(store))
    store.index = idx
    store.embed_backend = backend
    return idx

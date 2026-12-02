"""Embedding providers. Every embedder returns unit-length vectors of EMBEDDING_DIM numbers."""

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings
from app.models.rag import EMBEDDING_DIM

_WORD = re.compile(r"[a-z0-9]+")


class EmbeddingError(Exception):
    """Safe to show to users: never includes request content or keys."""


class Embedder(Protocol):
    identity: str  # provider:model, stored with each indexed document

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalize(v: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v] if norm else v


class HashEmbedder:
    """Offline lexical embedder: hashed unigrams and bigrams. Matches shared words, not meaning.

    Good enough to run and test the whole pipeline without a key; use a real model for quality.
    """

    identity = "hash:unigram-bigram-768"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        words = _WORD.findall(text.lower())
        vec = [0.0] * EMBEDDING_DIM
        for feature in words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]:
            h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
            vec[h % EMBEDDING_DIM] += 1.0 if h >> 63 else -1.0
        return _normalize(vec)


class OpenAIEmbedder:
    def __init__(self, s: Settings) -> None:
        self._key = s.openai_api_key.get_secret_value() if s.openai_api_key else None
        self._base = s.openai_base_url.rstrip("/")
        self._model = s.embedding_model or "text-embedding-3-small"
        self._timeout = s.ai_timeout_seconds
        self.identity = f"openai:{self._model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self._key:
            raise EmbeddingError("AIFORGE_OPENAI_API_KEY is not set")
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            try:
                r = httpx.post(
                    f"{self._base}/embeddings",
                    json={
                        "model": self._model,
                        "input": texts[i : i + 64],
                        "dimensions": EMBEDDING_DIM,
                    },
                    headers={"Authorization": f"Bearer {self._key}"},
                    timeout=self._timeout,
                )
                r.raise_for_status()
                out += [
                    _normalize(d["embedding"])
                    for d in sorted(r.json()["data"], key=lambda d: d["index"])
                ]
            except (httpx.HTTPError, KeyError, ValueError):
                raise EmbeddingError("The OpenAI embedding request failed") from None
        return out


class OllamaEmbedder:
    def __init__(self, s: Settings) -> None:
        self._base = s.ollama_base_url.rstrip("/")
        self._model = s.embedding_model or "nomic-embed-text"
        self._timeout = s.ai_timeout_seconds
        self.identity = f"ollama:{self._model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            r = httpx.post(
                f"{self._base}/api/embed",
                json={"model": self._model, "input": texts},
                timeout=self._timeout,
            )
            r.raise_for_status()
            vectors = r.json()["embeddings"]
        except (httpx.HTTPError, KeyError, ValueError):
            raise EmbeddingError("The Ollama embedding request failed") from None
        if any(len(v) != EMBEDDING_DIM for v in vectors):
            raise EmbeddingError(
                f"{self._model} does not produce {EMBEDDING_DIM}-dimension vectors; use nomic-embed-text"
            )
        return [_normalize(v) for v in vectors]


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.embedding_provider == "openai":
        return OpenAIEmbedder(s)
    if s.embedding_provider == "ollama":
        return OllamaEmbedder(s)
    return HashEmbedder()

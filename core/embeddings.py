"""Embedding domain types, protocol, shared validation, and deterministic fake."""

import hashlib
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

Vector = list[float]


@dataclass(frozen=True)
class EmbeddingInfo:
    """Metadata describing an embedding provider, model, and output dimension."""

    provider: str
    model: str
    dimensions: int


class EmbeddingError(Exception):
    """An embedding request failed or returned unusable data."""


@runtime_checkable
class Embedder(Protocol):
    """Protocol for text embedding adapters."""

    @property
    def info(self) -> EmbeddingInfo:
        """Return metadata for this embedder."""
        ...

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        """Embed a sequence of non-empty texts in input order."""
        ...


def check_texts(texts: Sequence[str]) -> None:
    """Reject empty or whitespace-only strings before calling a provider."""
    for text in texts:
        if not text.strip():
            raise ValueError("cannot embed an empty text")


class FakeEmbedder:
    """Deterministic, L2-normalized embedding adapter for tests and offline runs."""

    def __init__(
        self,
        dimensions: int = 1536,
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self._info = EmbeddingInfo(
            provider="fake",
            model="fake-embedding",
            dimensions=dimensions,
        )
        self._calls: list[list[str]] = []

    @property
    def info(self) -> EmbeddingInfo:
        """Return metadata for this fake embedder."""
        return self._info

    @property
    def calls(self) -> list[list[str]]:
        """Return recorded batch inputs passed to embed()."""
        return self._calls

    def embed(
        self,
        texts: Sequence[str],
    ) -> list[Vector]:
        """Return deterministic unit-norm vectors for each input text."""
        if not texts:
            return []
        check_texts(texts)
        self._calls.append(list(texts))
        return [self._vector(text) for text in texts]

    def _vector(
        self,
        text: str,
    ) -> Vector:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        seed = int.from_bytes(digest[:8], byteorder="big", signed=False)
        rng = random.Random(seed)
        values = [rng.gauss(0.0, 1.0) for _ in range(self._info.dimensions)]
        norm = math.sqrt(sum(v * v for v in values))
        return [v / norm for v in values]

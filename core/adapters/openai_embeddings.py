"""OpenAI embeddings adapter and factory."""

from collections.abc import Sequence

from openai import APIStatusError, OpenAI, OpenAIError

from core.embeddings import (
    Embedder,
    EmbeddingError,
    EmbeddingInfo,
    Vector,
    check_texts,
)
from core.settings import Settings


class OpenAIEmbedder:
    """Embedder backed by the OpenAI Embeddings API."""

    def __init__(
        self,
        client: OpenAI,
        model: str,
        dimensions: int,
        batch_size: int = 100,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        if dimensions <= 0:
            raise ValueError("dimensions must be positive")
        self._client = client
        self._model = model
        self._dimensions = dimensions
        self._batch_size = batch_size
        self._info = EmbeddingInfo(
            provider="openai",
            model=model,
            dimensions=dimensions,
        )

    @property
    def info(self) -> EmbeddingInfo:
        """Return metadata for this OpenAI embedder."""
        return self._info

    def embed(self, texts: Sequence[str]) -> list[Vector]:
        """Embed texts in batches, preserving input order and validating shapes."""
        if not texts:
            return []
        check_texts(texts)

        vectors: list[Vector] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start : start + self._batch_size])
            try:
                response = self._client.embeddings.create(
                    model=self._model,
                    input=batch,
                    dimensions=self._dimensions,
                )
            except APIStatusError as exc:
                raise EmbeddingError(
                    f"OpenAI embeddings request failed: {type(exc).__name__} "
                    f"(HTTP {exc.status_code})"
                ) from exc
            except OpenAIError as exc:
                raise EmbeddingError(
                    f"OpenAI embeddings request failed: {type(exc).__name__}"
                ) from exc

            data = sorted(response.data, key=lambda item: item.index)
            if len(data) != len(batch):
                raise EmbeddingError(f"expected {len(batch)} vectors, got {len(data)}")

            for item in data:
                embedding = list(item.embedding)
                if len(embedding) != self._dimensions:
                    raise EmbeddingError(
                        f"expected {self._dimensions} dimensions, got {len(embedding)}"
                    )
                vectors.append(embedding)

        return vectors


def build_embedder(settings: Settings) -> Embedder:
    """Build an Embedder from application settings."""
    if settings.llm_provider == "openai":
        api_key = settings.openai_api_key.get_secret_value()
        client = OpenAI(
            api_key=api_key,
            timeout=30.0,
            max_retries=2,
        )
        return OpenAIEmbedder(
            client,
            settings.openai_embedding_model,
            settings.embedding_dimensions,
        )
    raise EmbeddingError(
        f"embedding provider {settings.llm_provider!r} is not supported yet (Azure: M4)"
    )

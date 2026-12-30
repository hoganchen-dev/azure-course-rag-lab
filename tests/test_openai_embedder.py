"""Unit tests for OpenAIEmbedder and build_embedder using MockTransport."""

import json
from collections.abc import Callable, Sequence
from typing import Any

import httpx2
import pytest
from openai import APIConnectionError, AuthenticationError, OpenAI

from core.adapters.openai_embeddings import OpenAIEmbedder, build_embedder
from core.embeddings import EmbeddingError, EmbeddingInfo
from core.settings import Settings

SENTINEL_KEY = "sk-test-sentinel"

TransportHandler = Callable[[httpx2.Request], httpx2.Response]


def make_client(handler: TransportHandler) -> OpenAI:
    """Build an OpenAI SDK client backed by an in-memory httpx2 transport."""
    transport = httpx2.MockTransport(handler)
    return OpenAI(
        api_key=SENTINEL_KEY,
        base_url="https://openai.test/v1",
        http_client=httpx2.Client(transport=transport),
        max_retries=0,
    )


def embedding_response(
    vectors: Sequence[Sequence[float]],
    indexes: Sequence[int] | None = None,
) -> httpx2.Response:
    """Build a 200 OK embeddings payload matching the OpenAI SDK contract."""
    resolved_indexes = list(range(len(vectors))) if indexes is None else list(indexes)
    data = [
        {
            "object": "embedding",
            "index": idx,
            "embedding": list(vec),
        }
        for idx, vec in zip(resolved_indexes, vectors, strict=True)
    ]
    return httpx2.Response(
        200,
        json={
            "object": "list",
            "data": data,
            "model": "text-embedding-3-small",
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    )


def error_response(
    status: int,
    message: str,
) -> httpx2.Response:
    """Build an OpenAI-formatted error response."""
    return httpx2.Response(
        status,
        json={
            "error": {
                "message": message,
                "type": "invalid_request_error",
                "code": "invalid_api_key",
            }
        },
    )


def make_settings(
    **overrides: Any,
) -> Settings:
    """Construct Settings without reading .env, with sensible test defaults."""
    defaults: dict[str, Any] = {
        "_env_file": None,
        "llm_provider": "openai",
        "openai_api_key": SENTINEL_KEY,
        "openai_chat_model": "gpt-4o-mini",
        "openai_embedding_model": "text-embedding-3-small",
        "embedding_dimensions": 1536,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_the_request_sends_model_input_and_dimensions() -> None:
    """Verify outbound payload includes model, input, and dimensions."""
    seen: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content))
        return embedding_response([[0.6, 0.8]])

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 2)
    embedder.embed(["hello"])

    assert len(seen) == 1
    assert seen[0]["model"] == "text-embedding-3-small"
    assert seen[0]["input"] == ["hello"]
    assert seen[0]["dimensions"] == 2


def test_vectors_come_back_in_input_order() -> None:
    """Verify out-of-order response indexes are reordered to match inputs."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return embedding_response([[0.0, 1.0], [1.0, 0.0]], indexes=[1, 0])

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 2)
    result = embedder.embed(["a", "b"])
    assert result == [[1.0, 0.0], [0.0, 1.0]]


def test_texts_are_sent_in_batches() -> None:
    """Verify inputs are split into batches and reassembled in order."""
    seen_inputs: list[list[str]] = []
    vectors_by_text = {
        "a": [1.0, 0.0],
        "b": [2.0, 0.0],
        "c": [3.0, 0.0],
        "d": [4.0, 0.0],
        "e": [5.0, 0.0],
    }

    def handler(request: httpx2.Request) -> httpx2.Response:
        payload = json.loads(request.content)
        batch: list[str] = payload["input"]
        seen_inputs.append(batch)
        return embedding_response([vectors_by_text[text] for text in batch])

    embedder = OpenAIEmbedder(
        make_client(handler),
        "text-embedding-3-small",
        2,
        batch_size=2,
    )
    result = embedder.embed(["a", "b", "c", "d", "e"])

    assert seen_inputs == [["a", "b"], ["c", "d"], ["e"]]
    assert result == [
        [1.0, 0.0],
        [2.0, 0.0],
        [3.0, 0.0],
        [4.0, 0.0],
        [5.0, 0.0],
    ]


def test_empty_list_sends_no_request() -> None:
    """Verify embedding an empty sequence short-circuits without HTTP traffic."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        pytest.fail("no request expected")

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 1536)
    assert embedder.embed([]) == []


def test_wrong_vector_length_is_rejected() -> None:
    """Verify mismatched vector dimensions raise EmbeddingError."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return embedding_response([[0.1, 0.2]])

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 3)
    with pytest.raises(EmbeddingError):
        embedder.embed(["hello"])


def test_missing_vector_is_rejected() -> None:
    """Verify fewer returned embeddings than inputs raise EmbeddingError."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return embedding_response([[0.1, 0.2]])

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 2)
    with pytest.raises(EmbeddingError):
        embedder.embed(["a", "b"])


def test_auth_error_never_leaks_key() -> None:
    """Verify 401 responses wrap AuthenticationError without leaking API key."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return error_response(401, f"Incorrect API key provided: {SENTINEL_KEY}")

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 1536)
    with pytest.raises(EmbeddingError) as exc_info:
        embedder.embed(["a"])

    message = str(exc_info.value)
    assert SENTINEL_KEY not in message
    assert "401" in message
    assert isinstance(exc_info.value.__cause__, AuthenticationError)


def test_build_embedder_returns_an_openai_embedder() -> None:
    """Verify factory builds an OpenAIEmbedder matching Settings."""
    settings = make_settings()
    embedder = build_embedder(settings)

    assert isinstance(embedder, OpenAIEmbedder)
    assert embedder.info == EmbeddingInfo(
        provider="openai",
        model="text-embedding-3-small",
        dimensions=1536,
    )
    assert embedder._client.timeout == 30
    assert embedder._client.max_retries == 2


def test_build_embedder_refuses_azure_for_now() -> None:
    """Verify embedder builder does not accept Azure for now."""
    settings = make_settings(llm_provider="azure")

    with pytest.raises(EmbeddingError, match="M4"):
        build_embedder(settings)


def test_connection_error_wraps_cause_and_omits_message() -> None:
    """Verify non-HTTP transport errors wrap APIConnectionError safely."""

    def handler(
        _request: httpx2.Request,
    ) -> httpx2.Response:
        raise httpx2.ConnectError("boom")

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 1536)
    with pytest.raises(EmbeddingError) as exc_info:
        embedder.embed(["hello"])

    message = str(exc_info.value)
    assert "boom" not in message
    assert "APIConnectionError" in message
    assert isinstance(exc_info.value.__cause__, APIConnectionError)


@pytest.mark.parametrize(
    ("dimensions", "batch_size"),
    [
        (0, 100),
        (-3, 100),
        (1536, 0),
        (1536, -1),
    ],
)
def test_openai_embedder_rejects_non_positive_config(
    dimensions: int,
    batch_size: int,
) -> None:
    """Verify OpenAIEmbedder rejects non-positive dimensions or batch_size."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        pytest.fail("no request expected")

    with pytest.raises(ValueError, match="positive"):
        OpenAIEmbedder(
            make_client(handler),
            "text-embedding-3-small",
            dimensions=dimensions,
            batch_size=batch_size,
        )


def test_openai_embedder_rejects_empty_string_without_request() -> None:
    """Verify embed([""]) fails check_texts before any network call."""

    def handler(_request: httpx2.Request) -> httpx2.Response:
        pytest.fail("empty text must be rejected before reaching the network")

    embedder = OpenAIEmbedder(make_client(handler), "text-embedding-3-small", 1536)

    with pytest.raises(ValueError, match="empty text"):
        embedder.embed([""])

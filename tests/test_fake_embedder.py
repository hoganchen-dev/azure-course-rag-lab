"""Unit tests for FakeEmbedder (no database, no network)."""

import math

import pytest

from core.embeddings import Embedder, EmbeddingInfo, FakeEmbedder


def test_the_same_text_gives_the_same_vector() -> None:
    """Verify the same texts return the same vectors."""
    embedder_a = FakeEmbedder(dimensions=16)
    embedder_b = FakeEmbedder(dimensions=16)

    vector_a = embedder_a.embed(["hello"])[0]
    vector_b = embedder_b.embed(["hello"])[0]

    assert vector_a == vector_b


def test_different_texts_give_different_vectors() -> None:
    """Verify different texts return different vectors."""
    embedder = FakeEmbedder(dimensions=16)
    vector_a, vector_b = embedder.embed(["hello", "world"])

    assert vector_a != vector_b


def test_vectors_have_the_configured_dimensions() -> None:
    """Verify vectors have the configured dimensions."""
    embedder = FakeEmbedder(dimensions=8)

    vectors = embedder.embed(["hello", "world"])
    assert len(vectors) == 2
    assert all(len(vector) == 8 for vector in vectors)


def test_vectors_are_unit_length() -> None:
    """Verify each output vector is L2-normalized to unit length."""
    embedder = FakeEmbedder(dimensions=16)
    vectors = embedder.embed(["hello", "world"])
    for vec in vectors:
        norm_sq = sum(value * value for value in vec)
        assert math.isclose(norm_sq, 1.0)


def test_output_order_matches_input_order() -> None:
    """Verify batch output matches single-item outputs in input order."""
    embedder = FakeEmbedder(dimensions=16)
    batch = embedder.embed(["a", "b"])
    single_a = embedder.embed(["a"])[0]
    single_b = embedder.embed(["b"])[0]

    assert batch == [single_a, single_b]


def test_calls_are_recorded() -> None:
    """Verify each non-empty embed() call appends a copy of its inputs."""
    embedder = FakeEmbedder(dimensions=8)
    inputs = ["a", "b"]
    embedder.embed(inputs)
    inputs.append("mutated")

    assert embedder.calls == [["a", "b"]]


def test_an_empty_list_returns_empty_and_records_no_call() -> None:
    """Verify embed([]) is a no-op that records no call."""
    embedder = FakeEmbedder(dimensions=8)
    vector = embedder.embed([])

    assert vector == []
    assert embedder.calls == []


@pytest.mark.parametrize("bad_text", ["", "  ", "\n\t"])
def test_an_empty_text_is_rejected(bad_text: str) -> None:
    """Verify empty or whitespace-only texts raise ValueError."""
    embedder = FakeEmbedder(dimensions=8)

    with pytest.raises(ValueError, match="empty text"):
        embedder.embed([bad_text])


def test_info_describes_the_fake() -> None:
    """Verify info metadata and Embedder protocol conformance."""
    embedder = FakeEmbedder(dimensions=8)

    assert isinstance(embedder, Embedder)
    assert embedder.info == EmbeddingInfo(
        provider="fake",
        model="fake-embedding",
        dimensions=8,
    )


def test_non_positive_dimensions() -> None:
    """Verify non-positive dimensions expect ValueError."""
    with pytest.raises(ValueError, match="positive"):
        FakeEmbedder(dimensions=0)

    with pytest.raises(ValueError, match="positive"):
        FakeEmbedder(dimensions=-5)

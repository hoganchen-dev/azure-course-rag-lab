"""Integration tests verifying the migrated PostgreSQL schema and constraints."""

from typing import Any

import psycopg
import pytest
from psycopg.rows import TupleRow


def vector_literal(dims: int = 1536) -> str:
    """Format a dense pgvector literal string of length dims."""
    return "[" + ",".join(["0.1"] * dims) + "]"


def insert_document(
    conn: psycopg.Connection[TupleRow],
    **overrides: Any,
) -> int:
    """Insert a documents row using fixed columns and parameterized values."""
    values: dict[str, Any] = {
        "source_item_id": "local:week1.txt",
        "path": "week1.txt",
        "content_hash": "abc",
    }
    values.update(overrides)

    row = conn.execute(
        """
        INSERT INTO documents (source_item_id, path, content_hash)
        VALUES (%(source_item_id)s, %(path)s, %(content_hash)s)
        RETURNING id
        """,
        values,
    ).fetchone()
    assert row is not None
    return int(row[0])


def insert_chunk(
    conn: psycopg.Connection[TupleRow],
    document_id: int,
    **overrides: Any,
) -> None:
    """Insert a chunks row using fixed columns and parameterized values."""
    values: dict[str, Any] = {
        "document_id": document_id,
        "chunk_index": 0,
        "content": "hello",
        "start_char": 0,
        "end_char": 5,
        "embedding": vector_literal(),
        "embedding_provider": "openai",
        "embedding_model": "text-embedding-3-small",
        "embedding_dimensions": 1536,
    }
    values.update(overrides)

    conn.execute(
        """
        INSERT INTO chunks (
            document_id,
            chunk_index,
            content,
            start_char,
            end_char,
            embedding,
            embedding_provider,
            embedding_model,
            embedding_dimensions
        )
        VALUES (
            %(document_id)s,
            %(chunk_index)s,
            %(content)s,
            %(start_char)s,
            %(end_char)s,
            %(embedding)s,
            %(embedding_provider)s,
            %(embedding_model)s,
            %(embedding_dimensions)s
        )
        """,
        values,
    )


# --- Structure ---


@pytest.mark.db
def test_vector_extension_is_installed(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify the pgvector extension is installed."""
    row = schema_conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()
    assert row == (1,)

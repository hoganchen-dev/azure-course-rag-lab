"""Integration tests verifying the migrated PostgreSQL schema and constraints."""

from typing import Any

import psycopg
import pytest
from psycopg.errors import CheckViolation, DataException, UniqueViolation
from psycopg.rows import TupleRow

from core.migrations import DEFAULT_MIGRATIONS_DIR, apply_migrations
from core.settings import DatabaseSettings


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
    unknown = overrides.keys() - values.keys()
    if unknown:
        keys = ", ".join(sorted(unknown))
        raise ValueError(f"unknown column: {keys}")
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
    unknown = overrides.keys() - values.keys()
    if unknown:
        keys = ", ".join(sorted(unknown))
        raise ValueError(f"unknown column: {keys}")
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


@pytest.mark.db
def test_rerunning_the_real_migrations_is_a_no_op(
    migrated_db: DatabaseSettings,
) -> None:
    """Verify applying DEFAULT_MIGRATIONS_DIR a second time applies nothing."""
    assert apply_migrations(migrated_db, DEFAULT_MIGRATIONS_DIR) == []


@pytest.mark.db
def test_embedding_is_vector_1536(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify chunks.embedding has type vector(1536)."""
    row = schema_conn.execute(
        """
        SELECT format_type(a.atttypid, a.atttypmod)
        FROM pg_attribute AS a
        JOIN pg_class AS c ON c.oid = a.attrelid
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = 'chunks'
          AND a.attname = 'embedding'
          AND NOT a.attisdropped
        """
    ).fetchone()
    assert row == ("vector(1536)",)


@pytest.mark.db
def test_hnsw_index_uses_cosine(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify chunks_embedding_hnsw_idx is an HNSW index with vector_cosine_ops."""
    row = schema_conn.execute(
        """
        SELECT indexdef
        FROM pg_indexes
        WHERE schemaname = 'public'
          AND tablename = 'chunks'
          AND indexname = 'chunks_embedding_hnsw_idx'
        """
    ).fetchone()
    assert row is not None
    indexdef = str(row[0]).lower()
    assert "hnsw" in indexdef
    assert "vector_cosine_ops" in indexdef


@pytest.mark.db
def test_offset_columns_are_documented(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify start_char and end_char comments document code-point semantics."""
    rows = schema_conn.execute(
        """
        SELECT
            a.attname,
            col_description(a.attrelid, a.attnum)
        FROM pg_attribute AS a
        JOIN pg_class AS c ON c.oid = a.attrelid
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = 'chunks'
          AND a.attname IN ('start_char', 'end_char')
          AND NOT a.attisdropped
        ORDER BY a.attname
        """
    ).fetchall()
    descriptions = {name: (desc or "").lower() for name, desc in rows}
    assert "code-point" in descriptions["start_char"]
    assert "exclusive" in descriptions["end_char"]
    assert "inclusive" in descriptions["start_char"]
    assert "code-point" in descriptions["end_char"]


# --- Data rules ---


@pytest.mark.db
def test_valid_document_and_chunk_insert(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify happy-path inserts and default status/timestamps."""
    doc_id = insert_document(schema_conn)
    insert_chunk(schema_conn, doc_id)

    status_row = schema_conn.execute(
        "SELECT status FROM documents WHERE id = %s",
        (doc_id,),
    ).fetchone()
    assert status_row == ("active",)

    chunk_count = schema_conn.execute(
        "SELECT count(*) FROM chunks WHERE document_id = %s",
        (doc_id,),
    ).fetchone()
    assert chunk_count == (1,)


@pytest.mark.db
def test_unknown_status_is_rejected(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify invalid document status fails the CHECK constraint by name."""
    with pytest.raises(CheckViolation) as exc_info, schema_conn.transaction():
        schema_conn.execute(
            """
            INSERT INTO documents (source_item_id, path, content_hash, status)
            VALUES (%s, %s, %s, %s)
            """,
            ("local:bad.txt", "bad.txt", "abc", "deleted"),
        )
    assert exc_info.value.diag.constraint_name == "documents_status_check"


@pytest.mark.db
def test_duplicate_source_item_id_is_rejected(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify duplicate source_item_id triggers UniqueViolation."""
    insert_document(schema_conn, source_item_id="local:dup.txt")

    with pytest.raises(UniqueViolation), schema_conn.transaction():
        insert_document(schema_conn, source_item_id="local:dup.txt")


@pytest.mark.db
def test_duplicate_chunk_index_per_document_is_rejected(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify retries cannot duplicate (document_id, chunk_index)."""
    doc_id = insert_document(schema_conn)
    insert_chunk(schema_conn, doc_id, chunk_index=0)

    with pytest.raises(UniqueViolation), schema_conn.transaction():
        insert_chunk(schema_conn, doc_id, chunk_index=0)


@pytest.mark.db
@pytest.mark.parametrize(
    ("start_char", "end_char", "content"),
    [
        (-1, 4, "hello"),
        (5, 5, ""),
        (5, 3, "hi"),
    ],
)
def test_bad_offsets_are_rejected(
    schema_conn: psycopg.Connection[TupleRow],
    start_char: int,
    end_char: int,
    content: str,
) -> None:
    """Verify invalid chunk offsets fail chunks_character_range_check."""
    doc_id = insert_document(schema_conn)

    with pytest.raises(CheckViolation) as exc_info, schema_conn.transaction():
        insert_chunk(
            schema_conn,
            doc_id,
            content=content,
            start_char=start_char,
            end_char=end_char,
        )
    assert exc_info.value.diag.constraint_name == "chunks_character_range_check"


@pytest.mark.db
def test_content_length_must_match_offsets(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify mismatched content length vs (end_char - start_char) is rejected."""
    doc_id = insert_document(schema_conn)

    with (
        pytest.raises(CheckViolation) as exc_info,
        schema_conn.transaction(),
    ):
        insert_chunk(
            schema_conn,
            doc_id,
            content="hello",
            start_char=0,
            end_char=6,
        )
    assert exc_info.value.diag.constraint_name == "chunks_content_length_check"


@pytest.mark.db
def test_offsets_count_code_points(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify non-BMP/accented offsets count Unicode code points, not UTF-16/UTF-8."""
    doc_id = insert_document(schema_conn)
    text = "é😀"  # 2 code points, 3 UTF-16 code units, 5 UTF-8 bytes
    insert_chunk(
        schema_conn,
        doc_id,
        content=text,
        start_char=0,
        end_char=2,
    )

    row = schema_conn.execute(
        "SELECT start_char, end_char FROM chunks WHERE document_id = %s",
        (doc_id,),
    ).fetchone()
    assert row == (0, 2)


@pytest.mark.db
def test_recorded_dimensions_must_match_vector(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify embedding_dimensions mismatches fail CHECK."""
    doc_id = insert_document(schema_conn)

    with (
        pytest.raises(CheckViolation) as exc_info,
        schema_conn.transaction(),
    ):
        insert_chunk(schema_conn, doc_id, embedding_dimensions=1535)
    assert exc_info.value.diag.constraint_name == "chunks_embedding_dimensions_check"


@pytest.mark.db
def test_vector_of_wrong_size_is_rejected(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify wrong-dimension vector literals trigger DataException."""
    doc_id = insert_document(schema_conn)

    with pytest.raises(DataException), schema_conn.transaction():
        insert_chunk(schema_conn, doc_id, embedding=vector_literal(3))


@pytest.mark.db
def test_deleting_a_document_deletes_its_chunks(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify ON DELETE CASCADE removes child chunks when a document is deleted."""
    doc_id = insert_document(schema_conn)
    insert_chunk(schema_conn, doc_id)

    schema_conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,))

    row = schema_conn.execute(
        "SELECT count(*) FROM chunks WHERE document_id = %s",
        (doc_id,),
    ).fetchone()
    assert row == (0,)


@pytest.mark.db
def test_negative_chunk_index_is_rejected(
    schema_conn: psycopg.Connection[TupleRow],
) -> None:
    """Verify negative chunk_index fails chunks_chunk_index_check."""
    doc_id = insert_document(schema_conn)

    with (
        pytest.raises(CheckViolation) as exc_info,
        schema_conn.transaction(),
    ):
        insert_chunk(schema_conn, doc_id, chunk_index=-1)

    assert exc_info.value.diag.constraint_name == "chunks_chunk_index_check"

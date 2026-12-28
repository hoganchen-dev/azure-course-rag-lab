CREATE TABLE documents (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_item_id text NOT NULL,
    path text NOT NULL,
    etag text,
    content_hash text NOT NULL,
    status text NOT NULL DEFAULT 'active',
    last_indexed_hash text,
    last_error text,
    last_indexed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT documents_source_item_id_key UNIQUE (source_item_id),
    CONSTRAINT documents_status_check CHECK (status IN ('active', 'inactive', 'error'))
);

CREATE TABLE chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index integer NOT NULL,
    content text NOT NULL,
    start_char integer NOT NULL,
    end_char integer NOT NULL,
    embedding vector(1536) NOT NULL,
    embedding_provider text NOT NULL,
    embedding_model text NOT NULL,
    embedding_dimensions integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT chunks_document_chunk_index_key UNIQUE (document_id, chunk_index),
    CONSTRAINT chunks_chunk_index_check CHECK (chunk_index >= 0),
    CONSTRAINT chunks_character_range_check CHECK (start_char >= 0 AND end_char > start_char),
    CONSTRAINT chunks_content_length_check CHECK (end_char - start_char = char_length(content)),
    CONSTRAINT chunks_embedding_dimensions_check CHECK (embedding_dimensions = vector_dims(embedding))
);

COMMENT ON COLUMN chunks.start_char IS
    'Inclusive start: zero-based Unicode code-point offset into the extracted, normalized document text.';
COMMENT ON COLUMN chunks.end_char IS
    'Exclusive end: Unicode code-point offset into the extracted, normalized document text.';

CREATE INDEX chunks_embedding_hnsw_idx
    ON chunks USING hnsw (embedding vector_cosine_ops);

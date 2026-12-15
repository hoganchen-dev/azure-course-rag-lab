# 4. Embedding model, vector type and distance metric

- **Status:** Accepted
- **Date:** 2026-12-14

## Context

The indexer embeds document chunks, and the chat path embeds each question and searches for the
nearest chunks in PostgreSQL with pgvector. Both paths must use the same model and settings, or the
vectors are not comparable.

Constraints and facts:

- The corpus is small: one synthetic course, 5–8 documents, hundreds to low thousands of chunks.
- Models: OpenAI during local development, Azure OpenAI when deployed (provider set by config).
- pgvector's HNSW index on the `vector` type supports at most 2,000 dimensions.
- OpenAI embeddings are returned normalized to length 1. For unit vectors, cosine similarity equals
  the inner product, and squared L2 distance equals `2 − 2 × inner product`, so all three metrics rank
  results in the same order.
- Retrieval always filters on metadata (`status = 'active'`, later also by course). With an HNSW
  index, pgvector applies a `WHERE` filter **after** the approximate nearest-neighbour search.
- Cost matters (cost-aware design is a project goal): `text-embedding-3-small` costs about
  US$0.02 per million tokens (list price when this ADR was written, 2026-12);
  `text-embedding-3-large` costs several times more.

## Decision

1. **Model:** `text-embedding-3-small`, 1,536 dimensions, for both indexing and queries. The model
   name and dimensions come from one setting read by both the indexer and the chat path.
2. **Column type:** `vector(1536)` (32-bit floats). No `halfvec`.
3. **Index:** HNSW with the `vector_cosine_ops` operator class, default build parameters to start.
4. **Query operator:** cosine distance, `<=>`. The code works in **distance** (0 = identical);
   where a similarity score is shown or thresholded, it is `1 − distance`, named as such.
5. **Provenance:** each chunk records the embedding provider (or deployment), model name and
   dimensions it was created with.
6. **Fail fast on mismatch:** at startup, the API and the indexer check that the configured provider,
   model and dimensions match the column's dimensions and the provenance stored on existing chunks.
   On a mismatch they refuse to start, with an error that names both values. This enforces the rule
   that the indexer and the chat path use the same embedding model and dimensions.

## Alternatives considered

| Option | Why not chosen |
|---|---|
| Inner product (`<#>`, `vector_ip_ops`) | Slightly faster for normalized vectors, but gives silently wrong rankings if an un-normalized vector ever gets in (another provider, or a vector shortened by hand instead of with the API's `dimensions` parameter). At this scale the speed gain is negligible. |
| L2 distance (`<->`, `vector_l2_ops`) | Same ranking as cosine for unit vectors, no advantage; cosine matches the model provider's guidance and is easier to explain. |
| `text-embedding-3-large`, 3,072 dimensions | Exceeds the 2,000-dimension HNSW limit on `vector`. Would need `halfvec` (16-bit floats; higher index limit, less precision) or a reduced `dimensions` setting. Higher cost per token. No evidence yet that it improves retrieval on this corpus. |
| `text-embedding-3-large` with reduced `dimensions` (e.g. 1,536) | Viable later, but pays the larger model's price; only worth it if the eval suite shows better retrieval. |
| No index (exact search) | Fine for a corpus this small, but the project demonstrates a production pattern; HNSW is kept and verified. |

## Consequences

- **Matching operator is mandatory.** The HNSW index is used only when queries order by `<=>`
  (`ORDER BY embedding <=> $1 LIMIT k`). A query with a different operator falls back to a full scan
  without any error. M1 (retrieval unit) verifies index use with `EXPLAIN ANALYZE`, a "prove the
  control fires" check.
- **Filtered search can return too few results.** Because the `WHERE` filter is applied after the
  index search, a query whose nearest neighbours belong to inactive documents (or, later, other
  courses) can return fewer than *k* chunks, or none, without an error. Mitigations:
  - removing chunks when a document becomes inactive (already required by the inventory rules)
    keeps the filter from discarding much;
  - pgvector's iterative index scans (`hnsw.iterative_scan`) keep searching until enough rows pass
    the filter. The default differs by version: 0.8 shipped `off`, while the local 1.0.0 image reports
    `strict_order` (`pg_settings.source = default`). The local image is now pinned (see below),
    but Azure PostgreSQL Flexible Server may run a different version, so retrieval sets
    `hnsw.iterative_scan` explicitly for its transaction rather than relying on the server default;
  - a partial index or exact search remain options if those are not enough.

  M1 adds a test: when the nearest chunks are inactive, retrieval still returns *k* active chunks.
- **Changing the model means a full re-index.** Vectors from different models cannot be mixed in one search.
  A switch is a planned migration: new column or table with the new dimensions → re-index into it →
  switch the shared setting for indexer and chat at the same time → drop the old data. Decision 6
  stops the API or indexer from running against vectors from a different model during the switch.
- **Moving from OpenAI to Azure OpenAI** (M4) uses the same model name, but is treated as a model change
  and re-indexed. We cannot verify that the two providers return equivalent vectors, and at this corpus
  size a re-index is cheap, so the safe option costs almost nothing. Recording the provider in the
  provenance (decision 5) is what makes the startup check catch this switch.
- **A switch to a larger model must be justified by evidence:** better retrieval in the eval suite, weighed
  against cost per query and index size.
- **The answer/refusal threshold** on distance is not decided here; it will be set from eval results in M1–M2.
- Default HNSW parameters (`m`, `ef_construction`, `ef_search`) are accepted for now; tuning only if evals or
  `EXPLAIN ANALYZE` show a recall or latency problem.
- **The local database image is pinned** by version tag and digest in `docker-compose.yml`
  (`pgvector/pgvector:1.0.0-pg17@sha256:5b07d56d…`), because pgvector defaults such as
  `hnsw.iterative_scan` change between versions. An upgrade is its own PR that re-checks those
  defaults. When CI needs PostgreSQL (M1), it starts the same compose service, so the image is
  defined in one place. Pinning does not cover Azure, where the explicit `SET LOCAL` still applies.

## References

- OpenAI embeddings guide (normalized vectors, `dimensions` parameter):
  <https://platform.openai.com/docs/guides/embeddings>
- pgvector README (distance operators, HNSW, iterative index scans, `halfvec`, dimension limits):
  <https://github.com/pgvector/pgvector>

import re
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pgvector.sqlalchemy import Vector
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import Integer, String, Uuid, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import TextClause

from app.core.config import Settings
from app.retrieval.provider import Embeddings, layout, profile, validate

Mode = Literal["keyword", "semantic", "hybrid"]
WORD = re.compile(r"[^\W_]+", re.UNICODE)
REFERENCE = re.compile(
    r"(?:[\w-]+/){2,}[\w-]+|\b\d+(?:\.\d+)+\b"
    r"|\b(?:clause|section)\s+\w+(?:[.-]\w+)*\b",
    re.I,
)


class SearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=360)]
    mode: Mode = "hybrid"
    top_k: int = Field(10, ge=1, le=25)
    document_id: UUID | None = None
    version_id: UUID | None = None
    document_type: str | None = Field(None, min_length=1, max_length=32)
    section: str | None = Field(None, min_length=1, max_length=160)
    page_from: int | None = Field(None, ge=1, le=1000)
    page_to: int | None = Field(None, ge=1, le=1000)

    @model_validator(mode="after")
    def check_pages(self) -> Self:
        if self.page_from and self.page_to and self.page_from > self.page_to:
            raise ValueError("Invalid page range")
        if not WORD.search(self.query):
            raise ValueError("Query must contain a word or number")
        return self


class Passage(BaseModel):
    tender_id: UUID
    tender_reference: str
    tender_title: str
    document_id: UUID
    document_name: str
    document_type: str
    version_id: UUID
    version_number: int
    chunk_id: UUID
    section: str
    page_start: int
    page_end: int
    content: str
    score: float
    source_ref: str


# All source, version and provider constraints apply before distance evaluation.
# DISTINCT/ORDER tie breaks make both branch ranks stable across equivalent plans.
RETRIEVAL = """
WITH versions AS (
    SELECT v.id, v.document_id, v.version_number, d.title, d.document_type,
           t.reference_number, t.title AS tender_title, t.id AS tender_id
    FROM tender_documents d
    JOIN tenders t ON t.id = d.tender_id
    JOIN document_versions v ON v.document_id = d.id
    JOIN document_index_jobs j ON j.version_id = v.id
    WHERE (:tender IS NULL OR d.tender_id = :tender)
      AND (:tenders IS NULL OR d.tender_id = ANY(:tenders))
      AND (:documents IS NULL OR d.id = ANY(:documents))
      AND (NOT :catalog OR (t.catalog_visible AND d.assistant_searchable
                            AND d.processing_status <> 'unverified'))
      AND (:document IS NULL OR d.id = :document)
      AND (:kind IS NULL OR d.document_type = :kind)
      AND v.status IN ('completed', 'partial')
      AND j.profile = :profile AND j.layout = :layout
      AND (j.chunks_built AND (:keyword_only OR j.status = 'ready' OR :hybrid))
      AND (
        (:version IS NOT NULL AND v.id = :version) OR
        (:version IS NULL AND NOT EXISTS (
             SELECT 1 FROM document_versions newer
             WHERE newer.document_id = v.document_id AND newer.version_number > v.version_number
        ))
      )
),
keyword_candidates AS (
    SELECT c.id, c.ordinal,
      CASE WHEN :exact <> '' AND (c.normalized ~* :exact OR
                 c.section ~* :exact OR v.reference_number ~* :exact)
           THEN 1 ELSE 0 END AS exact_hit,
      ts_rank_cd(c.search_vector, websearch_to_tsquery('simple', :words)) AS rank
    FROM versions v JOIN document_chunks c ON c.version_id = v.id
    WHERE :keywords AND (:section IS NULL OR lower(c.section) = lower(:section))
      AND (:first IS NULL OR c.page_end >= :first)
      AND (:last IS NULL OR c.page_start <= :last)
      AND (c.search_vector @@ websearch_to_tsquery('simple', :words)
           OR lower(v.reference_number) = lower(:query)
           OR (:exact <> '' AND (c.normalized ~* :exact OR c.section ~* :exact)))
    ORDER BY exact_hit DESC, rank DESC, c.ordinal, c.id LIMIT :candidates
),
compatible AS MATERIALIZED (
    SELECT c.id, c.ordinal, e.embedding
    FROM versions v JOIN document_chunks c ON c.version_id = v.id
    JOIN chunk_embeddings e ON e.chunk_id = c.id
    JOIN document_index_jobs j ON j.version_id = v.id
    WHERE :semantic AND j.status = 'ready' AND e.profile = :profile
      AND e.model = :model AND e.dimensions = :dimensions
      AND (:section IS NULL OR lower(c.section) = lower(:section))
      AND (:first IS NULL OR c.page_end >= :first)
      AND (:last IS NULL OR c.page_start <= :last)
),
semantic_candidates AS (
    SELECT id, ordinal, embedding <=> :vector AS distance
    FROM compatible ORDER BY distance, ordinal, id LIMIT :candidates
),
ranks AS (
    SELECT id, ordinal,
      1.0 / (60 + row_number() OVER (ORDER BY exact_hit DESC, rank DESC, ordinal, id)) AS score
    FROM keyword_candidates
    UNION ALL
    SELECT id, ordinal,
      1.0 / (60 + row_number() OVER (ORDER BY distance, ordinal, id)) AS score
    FROM semantic_candidates
),
result AS (
    SELECT id, min(ordinal) AS ordinal, sum(score) AS score FROM ranks GROUP BY id
    ORDER BY score DESC, ordinal, id LIMIT :top
)
SELECT c.id AS chunk_id, c.section, c.page_start, c.page_end, c.content,
       v.id AS version_id, v.document_id, v.version_number, v.title AS document_name,
       v.document_type, v.tender_id, v.tender_title, v.reference_number AS tender_reference, r.score
FROM result r JOIN document_chunks c ON c.id = r.id JOIN versions v ON v.id = c.version_id
ORDER BY r.score DESC, r.ordinal, c.id
"""


def build_query(
    settings: Settings,
    tender: UUID | None,
    options: SearchInput,
    vector: list[float] | None,
    *,
    explain: bool = False,
    catalog: bool = False,
    tenders: list[UUID] | None = None,
    documents: list[UUID] | None = None,
) -> tuple[TextClause, dict[str, Any]]:
    if tender is None and not catalog:
        raise ValueError("Unscoped retrieval requires the catalog publication policy")
    sql = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + RETRIEVAL if explain else RETRIEVAL
    words = " OR ".join(dict.fromkeys(WORD.findall(options.query.casefold())))
    exact = REFERENCE.findall(options.query)
    exact_regex = "|".join(r"\m" + re.escape(match) + r"(?![./-]\w)\M" for match in exact[:8])
    statement = text(sql).bindparams(
        bindparam("vector", type_=Vector()),
        *(bindparam(name, type_=ARRAY(Uuid())) for name in ("tenders", "documents")),
        *(bindparam(name, type_=Uuid()) for name in ("tender", "document", "version")),
        *(bindparam(name, type_=Integer()) for name in ("first", "last")),
        *(bindparam(name, type_=String()) for name in ("kind", "section")),
    )
    return statement, {
        "tender": tender,
        "catalog": catalog,
        "tenders": tenders,
        "documents": documents,
        "document": options.document_id,
        "version": options.version_id,
        "kind": options.document_type,
        "section": options.section,
        "first": options.page_from,
        "last": options.page_to,
        "profile": profile(settings),
        "layout": layout(settings),
        "model": settings.rag_model,
        "dimensions": settings.rag_dimensions,
        "vector": vector,
        "semantic": vector is not None,
        "keywords": options.mode != "semantic",
        "keyword_only": options.mode == "keyword",
        "hybrid": options.mode == "hybrid",
        "query": options.query,
        "words": words,
        "exact": exact_regex,
        "top": options.top_k,
        "candidates": options.top_k * 4,
    }


async def retrieve(
    session: AsyncSession,
    settings: Settings,
    tender: UUID | None,
    options: SearchInput,
    provider: Embeddings | None = None,
    *,
    query_vectors: dict[str, list[float]] | None = None,
    catalog: bool = False,
    tenders: list[UUID] | None = None,
    documents: list[UUID] | None = None,
) -> list[Passage]:
    vector = None
    if provider is not None and options.mode != "keyword":
        vector = query_vectors.get(options.query) if query_vectors is not None else None
        if vector is None:
            vector = validate([await provider.one(options.query)], 1, settings.rag_dimensions)[0]
            if query_vectors is not None:
                query_vectors[options.query] = vector
    statement, parameters = build_query(
        settings, tender, options, vector, catalog=catalog, tenders=tenders, documents=documents
    )
    rows = (await session.execute(statement, parameters)).mappings()
    return [
        Passage(
            **row,
            source_ref=(
                f"/{'tenders' if catalog else 'development/tenders'}/{row['tender_id']}"
                f"/documents/{row['document_id']}/"
                f"{row['version_id']}?page={row['page_start']}"
            ),
        )
        for row in rows
    ]

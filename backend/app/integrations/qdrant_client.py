"""Qdrant collection management and vector search.

One collection per target language, named `translation_memory_{lang}`, so
Tamil/Kannada/Telugu additions are just a new collection + config entry,
never a schema change.
"""

import uuid
from functools import lru_cache

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import settings

EMBEDDING_DIM = 1024  # bge-m3 output dimension


@lru_cache
def get_client() -> QdrantClient:
    return QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)


def tm_collection_name(language: str) -> str:
    return f"translation_memory_{language}"


def glossary_collection_name(language: str) -> str:
    return f"glossary_{language}"


def ensure_collection(name: str) -> None:
    client = get_client()
    existing = {c.name for c in client.get_collections().collections}
    if name not in existing:
        client.create_collection(
            collection_name=name,
            vectors_config=qmodels.VectorParams(
                size=EMBEDDING_DIM, distance=qmodels.Distance.COSINE
            ),
        )


def upsert_tm_pair(
    language: str,
    pair_id: uuid.UUID,
    vector: list[float],
    source_text: str,
    domain: str,
    approved: bool,
) -> None:
    collection = tm_collection_name(language)
    ensure_collection(collection)
    get_client().upsert(
        collection_name=collection,
        points=[
            qmodels.PointStruct(
                id=str(pair_id),
                vector=vector,
                payload={
                    "pg_pair_id": str(pair_id),
                    "source_text": source_text,
                    "domain": domain,
                    "approved": approved,
                },
            )
        ],
    )


def search_tm(language: str, vector: list[float], top_k: int = 5) -> list[qmodels.ScoredPoint]:
    collection = tm_collection_name(language)
    ensure_collection(collection)
    return get_client().search(
        collection_name=collection,
        query_vector=vector,
        limit=top_k,
        query_filter=qmodels.Filter(
            must=[qmodels.FieldCondition(key="approved", match=qmodels.MatchValue(value=True))]
        ),
    )

import hashlib
import math
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import KnowledgeChunk, KnowledgeDocument


EMBEDDING_DIMENSIONS = 96


def embed(text: str) -> list[float]:
    """Local hash embedding: free, deterministic, and safe for offline demos."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.sha256(token.encode()).digest()
        index = int.from_bytes(digest[:2], "big") % EMBEDDING_DIMENSIONS
        vector[index] += -1.0 if digest[2] % 2 else 1.0
    magnitude = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [round(value / magnitude, 6) for value in vector]


def chunk_text(text: str, size: int = 900, overlap: int = 120) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if not clean:
        return []
    chunks, start = [], 0
    while start < len(clean):
        end = min(start + size, len(clean))
        chunks.append(clean[start:end])
        if end == len(clean):
            break
        start = end - overlap
    return chunks


def index_document(db: Session, document: KnowledgeDocument) -> None:
    for index, content in enumerate(chunk_text(document.content)):
        document.chunks.append(KnowledgeChunk(organization_id=document.organization_id, chunk_index=index, content=content, embedding=embed(content)))


def search(db: Session, organization_id: str, query: str, limit: int = 5) -> list[dict]:
    query_vector = embed(query)
    if db.bind and db.bind.dialect.name == "postgresql":
        distance = KnowledgeChunk.embedding.cosine_distance(query_vector)
        rows = db.execute(select(KnowledgeChunk, KnowledgeDocument.title, distance.label("distance")).join(KnowledgeDocument).where(KnowledgeChunk.organization_id == organization_id).order_by(distance).limit(limit)).all()
        return [{"chunk_id": chunk.id, "document_id": chunk.document_id, "title": title, "content": chunk.content, "score": round(1 - float(value), 4)} for chunk, title, value in rows]
    rows = db.execute(select(KnowledgeChunk, KnowledgeDocument.title).join(KnowledgeDocument).where(KnowledgeChunk.organization_id == organization_id)).all()
    scored = []
    for chunk, title in rows:
        similarity = sum(a * b for a, b in zip(query_vector, chunk.embedding))
        scored.append({"chunk_id": chunk.id, "document_id": chunk.document_id, "title": title, "content": chunk.content, "score": round(similarity, 4)})
    return sorted(scored, key=lambda item: item["score"], reverse=True)[:limit]

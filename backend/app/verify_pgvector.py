"""Docker integration check for the real PostgreSQL pgvector path."""
from sqlalchemy import text
from app.database import SessionLocal, engine
from app.models import KnowledgeDocument, Organization
from app.rag import index_document, search


def verify() -> None:
    if engine.dialect.name != "postgresql":
        raise RuntimeError("pgvector integration check requires PostgreSQL")

    with engine.connect() as connection:
        extension = connection.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
        column_type = connection.scalar(text("SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid WHERE c.relname = 'knowledge_chunks' AND a.attname = 'embedding'"))
        index_definition = connection.scalar(text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_knowledge_chunks_embedding_hnsw'"))
    assert extension, "vector extension is not enabled"
    assert column_type == "vector(96)", f"expected vector(96), got {column_type}"
    assert index_definition and "USING hnsw" in index_definition and "vector_cosine_ops" in index_definition

    db = SessionLocal()
    try:
        organization = db.query(Organization).filter_by(name="Acme Support Labs").one()
        document = KnowledgeDocument(
            organization_id=organization.id,
            title="PGVector integration test policy",
            document_type="test",
            content="Priority emerald refunds require a receipt within exactly thirty days.",
        )
        index_document(db, document)
        db.add(document)
        db.commit()
        results = search(db, organization.id, "priority emerald refund receipt thirty days", 3)
        assert results and results[0]["document_id"] == document.id, "cosine search did not rank the test policy first"
        db.delete(document)
        db.commit()
    finally:
        db.close()

    print(f"PASS: pgvector {extension}, {column_type}, HNSW cosine index, tenant-scoped similarity search")


if __name__ == "__main__":
    verify()

from app.database import SessionLocal
from app.models import KnowledgeDocument, Organization
from app.rag import index_document, search


def test_retrieval_is_organization_scoped():
    db = SessionLocal()
    one, two = db.query(Organization).order_by(Organization.name).all()
    first = KnowledgeDocument(organization_id=one.id, title="One refund", content="Refunds require proof of purchase within thirty days.")
    second = KnowledgeDocument(organization_id=two.id, title="Two secret", content="A different private refund policy.")
    index_document(db, first); index_document(db, second); db.add_all([first, second]); db.commit()
    results = search(db, one.id, "refund proof purchase")
    assert results
    assert all(item["document_id"] == first.id for item in results)
    db.close()

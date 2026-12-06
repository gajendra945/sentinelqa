from celery import Celery
from app.config import settings
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database import SessionLocal
from app.evaluation import evaluate_with_mock
from app.models import Conversation, Criterion, Evaluation


celery = Celery("sentinel", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(task_track_started=True, task_time_limit=120, task_soft_time_limit=100)


@celery.task(bind=True, autoretry_for=(ConnectionError, TimeoutError), retry_backoff=True, max_retries=3)
def run_evaluation(self, evaluation_id: str):
    db = SessionLocal()
    try:
        evaluation = db.get(Evaluation, evaluation_id)
        if not evaluation or evaluation.status in ("completed", "cancelled"):
            return
        evaluation.status = "running"
        db.commit()
        conversation = db.scalar(select(Conversation).options(selectinload(Conversation.messages)).where(Conversation.id == evaluation.conversation_id, Conversation.organization_id == evaluation.organization_id))
        criteria = list(db.scalars(select(Criterion).where(Criterion.organization_id == evaluation.organization_id, Criterion.is_active.is_(True))))
        evaluate_with_mock(evaluation, conversation, criteria)
        db.commit()
    except Exception as exc:
        db.rollback()
        evaluation = db.get(Evaluation, evaluation_id)
        if evaluation:
            evaluation.status = "failed"
            evaluation.result = {"error": type(exc).__name__, "message": str(exc)}
            db.commit()
        raise
    finally:
        db.close()


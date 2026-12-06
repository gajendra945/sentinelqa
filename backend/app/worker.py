from celery import Celery
from app.config import settings
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database import SessionLocal
from app.evaluation import evaluate_with_mock
from app.models import Conversation, Criterion, Evaluation, EvaluationExecution
from app.rag import search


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
        execution = EvaluationExecution(organization_id=evaluation.organization_id, evaluation_id=evaluation.id, provider="mock", model_id=evaluation.model_id, prompt_version=evaluation.prompt_version, stages=[{"stage": "started", "status": "completed"}])
        db.add(execution)
        db.commit()
        conversation = db.scalar(select(Conversation).options(selectinload(Conversation.messages)).where(Conversation.id == evaluation.conversation_id, Conversation.organization_id == evaluation.organization_id))
        criteria = list(db.scalars(select(Criterion).where(Criterion.organization_id == evaluation.organization_id, Criterion.is_active.is_(True))))
        transcript = "\n".join(message.content for message in conversation.messages)
        evidence = search(db, evaluation.organization_id, transcript, 5)
        execution.stages = [*execution.stages, {"stage": "retrieval", "status": "completed", "documents": len(evidence)}, {"stage": "model", "status": "completed"}, {"stage": "validation_and_scoring", "status": "completed"}]
        evaluate_with_mock(evaluation, conversation, criteria, evidence)
        execution.status = "completed"; execution.latency_ms = evaluation.latency_ms; execution.input_tokens = evaluation.input_tokens; execution.output_tokens = evaluation.output_tokens; execution.estimated_cost = evaluation.estimated_cost
        db.commit()
    except Exception as exc:
        db.rollback()
        evaluation = db.get(Evaluation, evaluation_id)
        if evaluation:
            evaluation.status = "failed"
            evaluation.result = {"error": type(exc).__name__, "message": str(exc)}
            db.commit()
        execution = db.scalar(select(EvaluationExecution).where(EvaluationExecution.evaluation_id == evaluation_id).order_by(EvaluationExecution.created_at.desc()))
        if execution:
            execution.status = "failed"; execution.error = {"type": type(exc).__name__, "message": str(exc)}; db.commit()
        raise
    finally:
        db.close()


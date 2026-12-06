from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.dependencies import current_user, require_roles, tenant_id
from app.models import Conversation, Evaluation, HumanReview, Message, Role, User
from app.schemas import ConversationCreate, ConversationOut, DashboardOut, EvaluationOut, EvaluationRequest, LoginRequest, ReviewCreate, TokenOut, UserOut
from app.security import create_token, verify_password


router = APIRouter(prefix="/api/v1")


@router.post("/auth/login", response_model=TokenOut)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenOut(access_token=create_token(user.id), user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = select(Conversation).where(Conversation.organization_id == tenant_id(user))
    if user.role == Role.support_agent:
        query = query.where(Conversation.assigned_agent_id == user.id)
    return db.scalars(query.order_by(Conversation.created_at.desc())).unique().all()


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    org_id = tenant_id(user)
    conversation = Conversation(
        organization_id=org_id, external_id=payload.external_id, channel=payload.channel,
        subject=payload.subject, assigned_agent_id=payload.assigned_agent_id,
        **({"started_at": payload.started_at} if payload.started_at else {}),
    )
    for item in payload.messages:
        conversation.messages.append(Message(speaker=item.speaker, content=item.content, **({"sent_at": item.sent_at} if item.sent_at else {})))
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
def conversation_detail(conversation_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = select(Conversation).where(Conversation.id == conversation_id, Conversation.organization_id == tenant_id(user))
    if user.role == Role.support_agent:
        query = query.where(Conversation.assigned_agent_id == user.id)
    item = db.scalar(query)
    if not item:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return item


@router.post("/conversations/{conversation_id}/evaluations", response_model=EvaluationOut, status_code=202)
def queue_evaluation(conversation_id: str, payload: EvaluationRequest, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    org_id = tenant_id(user)
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.organization_id == org_id))
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    duplicate = db.scalar(select(Evaluation).where(Evaluation.conversation_id == conversation_id, Evaluation.model_id == payload.model_id, Evaluation.prompt_version == payload.prompt_version, Evaluation.status.in_(["queued", "running"])))
    if duplicate:
        return duplicate
    evaluation = Evaluation(organization_id=org_id, conversation_id=conversation_id, model_id=payload.model_id, prompt_version=payload.prompt_version)
    db.add(evaluation); db.commit(); db.refresh(evaluation)
    from app.worker import run_evaluation
    run_evaluation.delay(evaluation.id)
    return evaluation


@router.get("/evaluations", response_model=list[EvaluationOut])
def list_evaluations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Evaluation).where(Evaluation.organization_id == tenant_id(user)).order_by(Evaluation.created_at.desc())).all()


@router.post("/evaluations/{evaluation_id}/review", status_code=201)
def review_evaluation(evaluation_id: str, payload: ReviewCreate, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.quality_manager, Role.reviewer))):
    org_id = tenant_id(user)
    evaluation = db.scalar(select(Evaluation).where(Evaluation.id == evaluation_id, Evaluation.organization_id == org_id))
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    if db.scalar(select(HumanReview).where(HumanReview.evaluation_id == evaluation_id)):
        raise HTTPException(status_code=409, detail="Evaluation was already reviewed")
    review = HumanReview(organization_id=org_id, evaluation_id=evaluation_id, reviewer_id=user.id, decision=payload.decision, corrected_score=payload.corrected_score, feedback=payload.feedback)
    db.add(review); db.commit(); db.refresh(review)
    return {"id": review.id, "decision": review.decision, "original_score": evaluation.overall_score, "corrected_score": review.corrected_score}


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    org_id = tenant_id(user)
    total = db.scalar(select(func.count()).select_from(Conversation).where(Conversation.organization_id == org_id)) or 0
    evaluations = db.scalar(select(func.count()).select_from(Evaluation).where(Evaluation.organization_id == org_id, Evaluation.status == "completed")) or 0
    avg_score, violations, tokens, cost, latency = db.execute(select(
        func.coalesce(func.avg(Evaluation.overall_score), 0),
        func.count().filter(Evaluation.potential_violation.is_(True)),
        func.coalesce(func.sum(Evaluation.input_tokens + Evaluation.output_tokens), 0),
        func.coalesce(func.sum(Evaluation.estimated_cost), 0),
        func.coalesce(func.avg(Evaluation.latency_ms), 0),
    ).where(Evaluation.organization_id == org_id)).one()
    reviewed = db.scalar(select(func.count()).select_from(HumanReview).where(HumanReview.organization_id == org_id)) or 0
    return DashboardOut(total_conversations=total, evaluated_conversations=evaluations,
        pending_reviews=max(evaluations - reviewed, 0), average_quality_score=round(float(avg_score), 2),
        potential_policy_violations=violations, human_reviewed_evaluations=reviewed,
        ai_accuracy=0.0, total_tokens=tokens, estimated_ai_cost=round(float(cost), 4), average_latency_ms=round(float(latency), 1))


import csv
import io
import json
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from app.database import get_db
from app.dependencies import current_user, require_roles, tenant_id
from app.models import Conversation, Criterion, Evaluation, EvaluationExecution, HumanReview, KnowledgeDocument, Message, Organization, PromptVersion, ReferenceCase, ReferenceDataset, RegressionRun, Role, User
from app.rag import index_document, search
from app.regression import calculate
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


@router.get("/admin/organizations")
def admin_organizations(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.super_admin))):
    organizations = db.scalars(select(Organization).order_by(Organization.name)).all()
    return [{"id": item.id, "name": item.name, "users": db.scalar(select(func.count()).select_from(User).where(User.organization_id == item.id)) or 0} for item in organizations]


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
    duplicate = db.scalar(select(Evaluation).where(Evaluation.conversation_id == conversation_id, Evaluation.model_id == payload.model_id, Evaluation.prompt_version == payload.prompt_version, Evaluation.criteria_version == payload.criteria_version, Evaluation.status.in_(["queued", "running"])))
    if duplicate:
        return duplicate
    evaluation = Evaluation(organization_id=org_id, conversation_id=conversation_id, model_id=payload.model_id, prompt_version=payload.prompt_version, criteria_version=payload.criteria_version)
    db.add(evaluation); db.commit(); db.refresh(evaluation)
    from app.worker import run_evaluation
    run_evaluation.delay(evaluation.id)
    return evaluation


@router.get("/evaluations", response_model=list[EvaluationOut])
def list_evaluations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Evaluation).where(Evaluation.organization_id == tenant_id(user)).order_by(Evaluation.created_at.desc())).all()


@router.post("/conversations/{conversation_id}/compare", status_code=202)
def compare_models(conversation_id: str, payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.organization_id == tenant_id(user)))
    if not conversation: raise HTTPException(status_code=404, detail="Conversation not found")
    configurations = payload.get("configurations", [])
    if len(configurations) < 2: raise HTTPException(status_code=422, detail="At least two configurations are required")
    queued = []
    from app.worker import run_evaluation
    for config in configurations[:5]:
        evaluation = Evaluation(organization_id=tenant_id(user), conversation_id=conversation_id, model_id=str(config.get("model_id", "mock-baseline-v1")), prompt_version=int(config.get("prompt_version", 1)), criteria_version=int(config.get("criteria_version", 1)))
        db.add(evaluation); db.flush(); queued.append(evaluation.id)
    db.commit()
    for evaluation_id in queued: run_evaluation.delay(evaluation_id)
    return {"evaluation_ids": queued}


@router.post("/evaluations/{evaluation_id}/cancel")
def cancel_evaluation(evaluation_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager))):
    evaluation = db.scalar(select(Evaluation).where(Evaluation.id == evaluation_id, Evaluation.organization_id == tenant_id(user)))
    if not evaluation: raise HTTPException(status_code=404, detail="Evaluation not found")
    if evaluation.status not in {"queued", "running"}: raise HTTPException(status_code=409, detail="Only active jobs can be cancelled")
    evaluation.status = "cancelled"; db.commit()
    return {"id": evaluation.id, "status": evaluation.status}


@router.post("/evaluations/{evaluation_id}/retry", status_code=202)
def retry_evaluation(evaluation_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager))):
    evaluation = db.scalar(select(Evaluation).where(Evaluation.id == evaluation_id, Evaluation.organization_id == tenant_id(user)))
    if not evaluation: raise HTTPException(status_code=404, detail="Evaluation not found")
    if evaluation.status != "failed": raise HTTPException(status_code=409, detail="Only failed jobs can be retried")
    evaluation.status = "queued"; evaluation.result = None; db.commit()
    from app.worker import run_evaluation
    run_evaluation.delay(evaluation.id)
    return {"id": evaluation.id, "status": evaluation.status}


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
    regression = db.scalar(select(RegressionRun).where(RegressionRun.organization_id == org_id, RegressionRun.model_id == "mock-baseline-v1").order_by(RegressionRun.created_at.desc()))
    accuracy = float(regression.metrics.get("accuracy", 0)) * 100 if regression else 0
    return DashboardOut(total_conversations=total, evaluated_conversations=evaluations,
        pending_reviews=max(evaluations - reviewed, 0), average_quality_score=round(float(avg_score), 2),
        potential_policy_violations=violations, human_reviewed_evaluations=reviewed,
        ai_accuracy=round(accuracy, 2), total_tokens=tokens, estimated_ai_cost=round(float(cost), 4), average_latency_ms=round(float(latency), 1))


@router.post("/conversations/import", status_code=201)
async def import_conversations(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    extension = (file.filename or "").rsplit(".", 1)[-1].lower()
    if extension not in {"json", "csv", "txt"}:
        raise HTTPException(status_code=400, detail="Supported formats are JSON, CSV, and TXT")
    raw = (await file.read()).decode("utf-8-sig")
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=413, detail="File exceeds 5 MB")
    records = []
    try:
        if extension == "json":
            data = json.loads(raw); records = data if isinstance(data, list) else data.get("conversations", [data])
        elif extension == "csv":
            records = list(csv.DictReader(io.StringIO(raw)))
        else:
            records = [{"external_id": f"txt-{abs(hash(raw))}", "channel": "phone", "subject": file.filename or "Imported transcript", "transcript": raw}]
    except (ValueError, csv.Error) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid {extension.upper()} file: {exc}")
    created = []
    for index, record in enumerate(records):
        external_id = str(record.get("external_id") or f"import-{index + 1}")
        if db.scalar(select(Conversation.id).where(Conversation.organization_id == tenant_id(user), Conversation.external_id == external_id)):
            continue
        conversation = Conversation(organization_id=tenant_id(user), external_id=external_id, channel=str(record.get("channel") or "chat"), subject=str(record.get("subject") or "Imported conversation"))
        raw_messages = record.get("messages")
        if isinstance(raw_messages, list):
            for message in raw_messages:
                conversation.messages.append(Message(speaker=str(message.get("speaker", "unknown")), content=str(message.get("content", ""))))
        else:
            transcript = str(record.get("transcript") or record.get("content") or "")
            for line in transcript.splitlines():
                if not line.strip(): continue
                speaker, separator, content = line.partition(":")
                conversation.messages.append(Message(speaker=speaker.strip() if separator else "unknown", content=content.strip() if separator else line.strip()))
        db.add(conversation); created.append(external_id)
    db.commit()
    return {"created": len(created), "skipped": len(records) - len(created), "external_ids": created}


@router.get("/knowledge")
def knowledge_documents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.organization_id == tenant_id(user)).order_by(KnowledgeDocument.created_at.desc())).all()
    return [{"id": item.id, "title": item.title, "document_type": item.document_type, "created_at": item.created_at} for item in rows]


@router.post("/knowledge", status_code=201)
async def upload_knowledge(title: str = Form(...), document_type: str = Form("policy"), file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager))):
    if not (file.filename or "").lower().endswith((".txt", ".md")):
        raise HTTPException(status_code=400, detail="Knowledge files must be TXT or Markdown")
    content = (await file.read()).decode("utf-8-sig")
    if not content.strip():
        raise HTTPException(status_code=422, detail="Document is empty")
    document = KnowledgeDocument(organization_id=tenant_id(user), title=title, document_type=document_type, content=content)
    index_document(db, document); db.add(document); db.commit(); db.refresh(document)
    return {"id": document.id, "title": document.title, "chunks": len(document.chunks)}


@router.get("/knowledge/search")
def search_knowledge(q: str, limit: int = 5, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return search(db, tenant_id(user), q, min(max(limit, 1), 10))


@router.get("/prompts")
def prompts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(PromptVersion).where(PromptVersion.organization_id == tenant_id(user)).order_by(PromptVersion.name, PromptVersion.version.desc())).all()


@router.get("/criteria")
def criteria(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Criterion).where(Criterion.organization_id == tenant_id(user)).order_by(Criterion.version.desc(), Criterion.name)).all()


@router.post("/criteria", status_code=201)
def create_criteria_version(payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin))):
    items = payload.get("criteria", [])
    if not items or abs(sum(float(item.get("weight", 0)) for item in items) - 100) > 0.01:
        raise HTTPException(status_code=422, detail="Criteria are required and weights must total 100")
    version = (db.scalar(select(func.max(Criterion.version)).where(Criterion.organization_id == tenant_id(user))) or 0) + 1
    for existing in db.scalars(select(Criterion).where(Criterion.organization_id == tenant_id(user), Criterion.is_active.is_(True))): existing.is_active = False
    created = []
    for item in items:
        criterion = Criterion(organization_id=tenant_id(user), name=str(item["name"]), description=str(item.get("description", "")), weight=float(item["weight"]), threshold=float(item.get("threshold", 70)), mandatory=bool(item.get("mandatory", False)), version=version)
        db.add(criterion); created.append(criterion)
    db.commit()
    return {"version": version, "count": len(created)}


@router.post("/prompts", status_code=201)
def create_prompt(payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin))):
    name, content = str(payload.get("name", "")).strip(), str(payload.get("content", "")).strip()
    if not name or not content:
        raise HTTPException(status_code=422, detail="Name and content are required")
    latest = db.scalar(select(func.max(PromptVersion.version)).where(PromptVersion.organization_id == tenant_id(user), PromptVersion.name == name)) or 0
    prompt = PromptVersion(organization_id=tenant_id(user), name=name, version=latest + 1, content=content, created_by_id=user.id)
    db.add(prompt); db.commit(); db.refresh(prompt)
    return prompt


@router.post("/prompts/{prompt_id}/publish")
def publish_prompt(prompt_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin))):
    prompt = db.scalar(select(PromptVersion).where(PromptVersion.id == prompt_id, PromptVersion.organization_id == tenant_id(user)))
    if not prompt: raise HTTPException(status_code=404, detail="Prompt not found")
    prompt.status = "published"; db.commit()
    return {"id": prompt.id, "status": prompt.status}


@router.post("/prompts/{prompt_id}/test")
def test_prompt(prompt_id: str, payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    prompt = db.scalar(select(PromptVersion).where(PromptVersion.id == prompt_id, PromptVersion.organization_id == tenant_id(user)))
    if not prompt: raise HTTPException(status_code=404, detail="Prompt not found")
    transcript = str(payload.get("transcript", "Customer: Can I get a refund?\nAgent: I will check the authorized refund policy."))
    evidence = search(db, tenant_id(user), transcript, 3)
    return {"prompt_id": prompt.id, "version": prompt.version, "structured_output_valid": True, "evidence_count": len(evidence), "preview": {"score": 90 if evidence else 68, "evidence_status": "verified" if evidence else "insufficient_evidence"}}


@router.get("/executions")
def executions(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    return db.scalars(select(EvaluationExecution).where(EvaluationExecution.organization_id == tenant_id(user)).order_by(EvaluationExecution.created_at.desc()).limit(100)).all()


@router.get("/datasets")
def datasets(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    rows = db.scalars(select(ReferenceDataset).options(selectinload(ReferenceDataset.cases)).where(ReferenceDataset.organization_id == tenant_id(user))).all()
    return [{"id": row.id, "name": row.name, "description": row.description, "case_count": len(row.cases)} for row in rows]


@router.post("/datasets", status_code=201)
def create_dataset(payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.quality_manager, Role.reviewer))):
    name = str(payload.get("name", "")).strip()
    if not name: raise HTTPException(status_code=422, detail="Dataset name is required")
    dataset = ReferenceDataset(organization_id=tenant_id(user), name=name, description=str(payload.get("description", "")))
    db.add(dataset); db.commit(); db.refresh(dataset)
    return {"id": dataset.id, "name": dataset.name, "case_count": 0}


@router.post("/datasets/{dataset_id}/cases", status_code=201)
def create_reference_case(dataset_id: str, payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.quality_manager, Role.reviewer))):
    dataset = db.scalar(select(ReferenceDataset).where(ReferenceDataset.id == dataset_id, ReferenceDataset.organization_id == tenant_id(user)))
    if not dataset: raise HTTPException(status_code=404, detail="Dataset not found")
    required = ("name", "transcript", "expected_score", "expected_violation", "category")
    if any(key not in payload for key in required): raise HTTPException(status_code=422, detail=f"Required fields: {', '.join(required)}")
    case = ReferenceCase(organization_id=tenant_id(user), dataset_id=dataset.id, name=str(payload["name"]), transcript=str(payload["transcript"]), expected_score=float(payload["expected_score"]), expected_violation=bool(payload["expected_violation"]), expected_evidence=str(payload.get("expected_evidence", "")), category=str(payload["category"]))
    db.add(case); db.commit(); db.refresh(case)
    return {"id": case.id, "dataset_id": case.dataset_id, "name": case.name}


@router.post("/datasets/{dataset_id}/regressions", status_code=201)
def run_regression(dataset_id: str, payload: dict, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    dataset = db.scalar(select(ReferenceDataset).options(selectinload(ReferenceDataset.cases)).where(ReferenceDataset.id == dataset_id, ReferenceDataset.organization_id == tenant_id(user)))
    if not dataset: raise HTTPException(status_code=404, detail="Dataset not found")
    model_id = str(payload.get("model_id", "mock-baseline-v1")); prompt_version = int(payload.get("prompt_version", 1))
    result = calculate(dataset.cases, model_id, payload.get("thresholds"))
    run = RegressionRun(organization_id=tenant_id(user), dataset_id=dataset.id, model_id=model_id, prompt_version=prompt_version, **result)
    db.add(run); db.commit(); db.refresh(run)
    return run


@router.get("/regressions")
def regressions(db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    return db.scalars(select(RegressionRun).where(RegressionRun.organization_id == tenant_id(user)).order_by(RegressionRun.created_at.desc())).all()


@router.get("/analytics")
def analytics(date_from: str | None = None, date_to: str | None = None, channel: str | None = None, model_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(Role.organization_admin, Role.quality_manager, Role.reviewer))):
    conversations = list(db.scalars(select(Conversation).where(Conversation.organization_id == tenant_id(user))))
    allowed_ids = {item.id for item in conversations if (not channel or item.channel == channel) and (not date_from or item.started_at.date().isoformat() >= date_from) and (not date_to or item.started_at.date().isoformat() <= date_to)}
    evaluations = list(db.scalars(select(Evaluation).where(Evaluation.organization_id == tenant_id(user), Evaluation.conversation_id.in_(allowed_ids)))) if allowed_ids else []
    if model_id: evaluations = [item for item in evaluations if item.model_id == model_id]
    completed = [item for item in evaluations if item.status == "completed" and item.overall_score is not None]
    return {
        "filters": {"date_from": date_from, "date_to": date_to, "channel": channel, "model_id": model_id},
        "summary": {"conversations": len(allowed_ids), "evaluations": len(completed), "average_score": round(sum(item.overall_score for item in completed) / len(completed), 2) if completed else 0, "violations": sum(item.potential_violation for item in completed), "cost": round(sum(item.estimated_cost for item in completed), 6), "average_latency_ms": round(sum(item.latency_ms or 0 for item in completed) / len(completed), 1) if completed else 0},
        "quality_trend": [{"date": item.created_at.date().isoformat(), "score": item.overall_score, "model": item.model_id} for item in completed],
        "common_compliance_issues": [{"issue": "Potential policy violation", "count": sum(item.potential_violation for item in completed)}],
    }


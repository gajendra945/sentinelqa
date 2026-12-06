from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from app.models import Role


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    organization_id: str | None
    email: str
    full_name: str
    role: Role


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MessageCreate(BaseModel):
    speaker: str
    content: str = Field(min_length=1)
    sent_at: datetime | None = None


class MessageOut(MessageCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    sent_at: datetime


class ConversationCreate(BaseModel):
    external_id: str
    channel: str
    subject: str
    assigned_agent_id: str | None = None
    started_at: datetime | None = None
    messages: list[MessageCreate] = []


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    external_id: str
    channel: str
    subject: str
    status: str
    assigned_agent_id: str | None
    started_at: datetime
    messages: list[MessageOut] = []


class DashboardOut(BaseModel):
    total_conversations: int
    evaluated_conversations: int
    pending_reviews: int
    average_quality_score: float
    potential_policy_violations: int
    human_reviewed_evaluations: int
    ai_accuracy: float
    total_tokens: int
    estimated_ai_cost: float
    average_latency_ms: float


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str
    status: str
    model_id: str
    prompt_version: int
    criteria_version: int
    overall_score: float | None
    potential_violation: bool
    result: dict | None
    latency_ms: int | None
    input_tokens: int
    output_tokens: int
    estimated_cost: float
    created_at: datetime


class EvaluationRequest(BaseModel):
    model_id: str = "mock-baseline-v1"
    prompt_version: int = 1
    criteria_version: int = 1


class ReviewCreate(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    corrected_score: float | None = Field(default=None, ge=0, le=100)
    feedback: str = ""


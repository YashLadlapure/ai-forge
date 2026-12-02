import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    k: int = Field(default=6, ge=1, le=20)
    approved_only: bool = True


class HitOut(BaseModel):
    artifact_id: uuid.UUID
    artifact_title: str
    artifact_type: str
    artifact_status: str
    version: int
    heading: str
    text: str
    score: float


class MemoryStatus(BaseModel):
    embed_model: str
    indexed_documents: int
    chunks: int
    pending_documents: int
    last_indexed_at: datetime | None


class EvalCaseIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    expected_artifact_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)


class EvalIn(BaseModel):
    cases: list[EvalCaseIn] = Field(min_length=1, max_length=50)
    k: int = Field(default=5, ge=1, le=20)
    approved_only: bool = True


class EvalCaseOut(BaseModel):
    question: str
    expected_artifact_ids: list[str]
    retrieved_artifact_ids: list[str]
    recall: float
    reciprocal_rank: float


class EvalOut(BaseModel):
    id: uuid.UUID
    k: int
    approved_only: bool
    embed_model: str
    case_count: int
    recall_at_k: float
    mrr: float
    cases: list[EvalCaseOut]
    created_at: datetime

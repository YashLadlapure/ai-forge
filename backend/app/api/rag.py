"""Project memory and document import routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, UploadFile

from app.core.config import get_settings
from app.core.deps import Auth
from app.schemas.common import Page
from app.schemas.rag import EvalIn, EvalOut, HitOut, MemoryStatus, SearchIn
from app.schemas.sdlc import ArtifactOut
from app.services import documents, rag

router = APIRouter(tags=["rag"])
P = "/projects/{project_id}"


@router.get(f"{P}/rag/status", response_model=MemoryStatus)
def memory_status(project_id: uuid.UUID, ctx: Auth) -> MemoryStatus:
    return rag.status(ctx, project_id)


@router.post(f"{P}/rag/search", response_model=list[HitOut])
def memory_search(project_id: uuid.UUID, body: SearchIn, ctx: Auth) -> list[HitOut]:
    return rag.run_search(ctx, project_id, body)


@router.post(f"{P}/rag/reindex", response_model=MemoryStatus)
def memory_reindex(project_id: uuid.UUID, ctx: Auth) -> MemoryStatus:
    return rag.reindex(ctx, project_id)


@router.post(f"{P}/rag/evaluations", response_model=EvalOut, status_code=201)
def run_evaluation(project_id: uuid.UUID, body: EvalIn, ctx: Auth) -> EvalOut:
    return rag.evaluate(ctx, project_id, body)


@router.get(f"{P}/rag/evaluations", response_model=Page[EvalOut])
def evaluations(
    project_id: uuid.UUID,
    ctx: Auth,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> Page[EvalOut]:
    return rag.list_evaluations(ctx, project_id, page, page_size)


@router.post(f"{P}/documents", response_model=ArtifactOut, status_code=201)
async def import_document(
    project_id: uuid.UUID,
    ctx: Auth,
    file: Annotated[UploadFile, File()],
    type: Annotated[str, Form()] = "other",
    title: Annotated[str | None, Form(max_length=200)] = None,
    stage_key: Annotated[str | None, Form(max_length=40)] = None,
) -> ArtifactOut:
    limit = get_settings().max_upload_bytes
    data = await file.read(limit + 1)  # never buffer more than the limit
    return documents.import_document(
        ctx,
        project_id,
        filename=file.filename or "document",
        data=data,
        type_=type,
        title=title,
        stage_key=stage_key,
    )

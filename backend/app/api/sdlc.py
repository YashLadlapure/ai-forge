"""SDLC routes: workflow, artifacts, approvals."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import Auth
from app.schemas.common import Page
from app.schemas.sdlc import (
    ApprovalOut,
    ArtifactCreate,
    ArtifactOut,
    ArtifactUpdate,
    DecisionIn,
    DiffOut,
    PermissionRule,
    RelationshipCreate,
    RelationshipOut,
    RevisionCreate,
    TransitionIn,
    VersionOut,
    WorkflowEventOut,
    WorkflowOut,
)
from app.schemas.workspace import CommentCreate, CommentOut
from app.services import artifacts, workflow

router = APIRouter(tags=["sdlc"])
PageNo = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]
P = "/projects/{project_id}"


@router.get(f"{P}/workflow", response_model=WorkflowOut)
def get_workflow(project_id: uuid.UUID, ctx: Auth) -> WorkflowOut:
    return workflow.get_workflow(ctx, project_id)


@router.post(f"{P}/workflow/stages/{{stage_id}}/transition", response_model=WorkflowOut)
def transition(
    project_id: uuid.UUID, stage_id: uuid.UUID, body: TransitionIn, ctx: Auth
) -> WorkflowOut:
    return workflow.transition(ctx, project_id, stage_id, body)


@router.get(f"{P}/workflow/history", response_model=list[WorkflowEventOut])
def history(project_id: uuid.UUID, ctx: Auth) -> list[WorkflowEventOut]:
    return workflow.history(ctx, project_id)


@router.get(f"{P}/artifacts", response_model=Page[ArtifactOut])
def list_artifacts(
    project_id: uuid.UUID,
    ctx: Auth,
    type: str | None = None,
    status: str | None = None,
    stage_key: str | None = None,
    q: str | None = None,
    page: PageNo = 1,
    page_size: PageSize = 25,
) -> Page[ArtifactOut]:
    return artifacts.list_artifacts(
        ctx,
        project_id,
        type_=type,
        status=status,
        stage_key=stage_key,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.post(f"{P}/artifacts", response_model=ArtifactOut, status_code=201)
def create_artifact(project_id: uuid.UUID, body: ArtifactCreate, ctx: Auth) -> ArtifactOut:
    return artifacts.create(ctx, project_id, body)


@router.get(f"{P}/artifacts/{{artifact_id}}", response_model=ArtifactOut)
def get_artifact(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> ArtifactOut:
    return artifacts.get(ctx, project_id, artifact_id)


@router.patch(f"{P}/artifacts/{{artifact_id}}", response_model=ArtifactOut)
def update_artifact(
    project_id: uuid.UUID, artifact_id: uuid.UUID, body: ArtifactUpdate, ctx: Auth
) -> ArtifactOut:
    return artifacts.update(ctx, project_id, artifact_id, body)


@router.delete(f"{P}/artifacts/{{artifact_id}}", status_code=204)
def archive_artifact(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> None:
    artifacts.archive(ctx, project_id, artifact_id)


@router.post(
    f"{P}/artifacts/{{artifact_id}}/revisions", response_model=ArtifactOut, status_code=201
)
def revise(
    project_id: uuid.UUID, artifact_id: uuid.UUID, body: RevisionCreate, ctx: Auth
) -> ArtifactOut:
    return artifacts.revise(ctx, project_id, artifact_id, body)


@router.get(f"{P}/artifacts/{{artifact_id}}/versions", response_model=list[VersionOut])
def versions(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> list[VersionOut]:
    return artifacts.list_versions(ctx, project_id, artifact_id)


@router.get(f"{P}/artifacts/{{artifact_id}}/versions/{{number}}", response_model=VersionOut)
def version(project_id: uuid.UUID, artifact_id: uuid.UUID, number: int, ctx: Auth) -> VersionOut:
    return artifacts.get_version(ctx, project_id, artifact_id, number)


@router.get(f"{P}/artifacts/{{artifact_id}}/diff", response_model=DiffOut)
def diff(
    project_id: uuid.UUID,
    artifact_id: uuid.UUID,
    ctx: Auth,
    from_version: Annotated[int, Query(alias="from", ge=1)],
    to_version: Annotated[int, Query(alias="to", ge=1)],
) -> DiffOut:
    return artifacts.diff(ctx, project_id, artifact_id, from_version, to_version)


@router.post(f"{P}/artifacts/{{artifact_id}}/submit", response_model=ArtifactOut)
def submit(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> ArtifactOut:
    return artifacts.submit(ctx, project_id, artifact_id)


@router.get(f"{P}/artifacts/{{artifact_id}}/relationships", response_model=list[RelationshipOut])
def relationships(
    project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth
) -> list[RelationshipOut]:
    return artifacts.list_relationships(ctx, project_id, artifact_id)


@router.post(
    f"{P}/artifacts/{{artifact_id}}/relationships", response_model=RelationshipOut, status_code=201
)
def add_relationship(
    project_id: uuid.UUID, artifact_id: uuid.UUID, body: RelationshipCreate, ctx: Auth
) -> RelationshipOut:
    return artifacts.add_relationship(ctx, project_id, artifact_id, body)


@router.delete(f"{P}/artifacts/{{artifact_id}}/relationships/{{relationship_id}}", status_code=204)
def remove_relationship(
    project_id: uuid.UUID, artifact_id: uuid.UUID, relationship_id: uuid.UUID, ctx: Auth
) -> None:
    artifacts.remove_relationship(ctx, project_id, artifact_id, relationship_id)


@router.get(f"{P}/artifacts/{{artifact_id}}/permissions", response_model=list[PermissionRule])
def get_permissions(
    project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth
) -> list[PermissionRule]:
    return artifacts.get_permissions(ctx, project_id, artifact_id)


@router.put(f"{P}/artifacts/{{artifact_id}}/permissions", response_model=list[PermissionRule])
def set_permissions(
    project_id: uuid.UUID, artifact_id: uuid.UUID, body: list[PermissionRule], ctx: Auth
) -> list[PermissionRule]:
    return artifacts.set_permissions(ctx, project_id, artifact_id, body)


@router.get(f"{P}/artifacts/{{artifact_id}}/comments", response_model=list[CommentOut])
def artifact_comments(project_id: uuid.UUID, artifact_id: uuid.UUID, ctx: Auth) -> list[CommentOut]:
    return artifacts.list_comments(ctx, project_id, artifact_id)


@router.post(f"{P}/artifacts/{{artifact_id}}/comments", response_model=CommentOut, status_code=201)
def add_artifact_comment(
    project_id: uuid.UUID, artifact_id: uuid.UUID, body: CommentCreate, ctx: Auth
) -> CommentOut:
    return artifacts.add_comment(ctx, project_id, artifact_id, body)


@router.get("/approvals", response_model=Page[ApprovalOut])
def approvals(
    ctx: Auth,
    status: str | None = None,
    project_id: uuid.UUID | None = None,
    page: PageNo = 1,
    page_size: PageSize = 25,
) -> Page[ApprovalOut]:
    return artifacts.list_approvals(ctx, status, project_id, page, page_size)


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def approval(approval_id: uuid.UUID, ctx: Auth) -> ApprovalOut:
    return artifacts.get_approval(ctx, approval_id)


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
def approve(approval_id: uuid.UUID, body: DecisionIn, ctx: Auth) -> ApprovalOut:
    return artifacts.decide(ctx, approval_id, "approve", body)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
def reject(approval_id: uuid.UUID, body: DecisionIn, ctx: Auth) -> ApprovalOut:
    return artifacts.decide(ctx, approval_id, "reject", body)


@router.post("/approvals/{approval_id}/request-revision", response_model=ApprovalOut)
def request_revision(approval_id: uuid.UUID, body: DecisionIn, ctx: Auth) -> ApprovalOut:
    return artifacts.decide(ctx, approval_id, "request_revision", body)

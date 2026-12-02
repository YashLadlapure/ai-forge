"""Planning routes: work items, board, sprints, milestones."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import Auth
from app.schemas.common import Page
from app.schemas.sdlc import OverviewOut
from app.schemas.workspace import (
    BoardOut,
    CommentCreate,
    CommentOut,
    LinkCreate,
    LinkOut,
    MilestoneCreate,
    MilestoneOut,
    MilestoneUpdate,
    SprintComplete,
    SprintCreate,
    SprintItems,
    SprintOut,
    SprintUpdate,
    WorkItemCreate,
    WorkItemMove,
    WorkItemOut,
    WorkItemUpdate,
)
from app.services import overview as overview_service
from app.services import planning, workitems

router = APIRouter(prefix="/projects/{project_id}", tags=["workspace"])
PageNo = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=200)]


@router.get("/overview", response_model=OverviewOut)
def overview(project_id: uuid.UUID, ctx: Auth) -> OverviewOut:
    return overview_service.overview(ctx, project_id)


@router.get("/work-items", response_model=Page[WorkItemOut])
def list_items(
    project_id: uuid.UUID,
    ctx: Auth,
    type: str | None = None,
    status: str | None = None,
    assignee_id: uuid.UUID | None = None,
    sprint_id: uuid.UUID | None = None,
    parent_id: uuid.UUID | None = None,
    milestone_id: uuid.UUID | None = None,
    q: str | None = None,
    backlog: bool = False,
    sort: str = "rank",
    page: PageNo = 1,
    page_size: PageSize = 50,
) -> Page[WorkItemOut]:
    return workitems.list_items(
        ctx,
        project_id,
        type_=type,
        status=status,
        assignee_id=assignee_id,
        sprint_id=sprint_id,
        parent_id=parent_id,
        milestone_id=milestone_id,
        q=q,
        backlog=backlog,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/work-items", response_model=WorkItemOut, status_code=201)
def create_item(project_id: uuid.UUID, body: WorkItemCreate, ctx: Auth) -> WorkItemOut:
    return workitems.create(ctx, project_id, body)


@router.get("/work-items/{item_id}", response_model=WorkItemOut)
def get_item(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> WorkItemOut:
    return workitems.get(ctx, project_id, item_id)


@router.patch("/work-items/{item_id}", response_model=WorkItemOut)
def update_item(
    project_id: uuid.UUID, item_id: uuid.UUID, body: WorkItemUpdate, ctx: Auth
) -> WorkItemOut:
    return workitems.update(ctx, project_id, item_id, body)


@router.post("/work-items/{item_id}/move", response_model=WorkItemOut)
def move_item(
    project_id: uuid.UUID, item_id: uuid.UUID, body: WorkItemMove, ctx: Auth
) -> WorkItemOut:
    return workitems.move(ctx, project_id, item_id, body)


@router.delete("/work-items/{item_id}", status_code=204)
def delete_item(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> None:
    workitems.delete(ctx, project_id, item_id)


@router.get("/work-items/{item_id}/links", response_model=list[LinkOut])
def links(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> list[LinkOut]:
    return workitems.list_links(ctx, project_id, item_id)


@router.post("/work-items/{item_id}/links", response_model=LinkOut, status_code=201)
def add_link(project_id: uuid.UUID, item_id: uuid.UUID, body: LinkCreate, ctx: Auth) -> LinkOut:
    return workitems.add_link(ctx, project_id, item_id, body)


@router.delete("/work-items/{item_id}/links/{link_id}", status_code=204)
def remove_link(project_id: uuid.UUID, item_id: uuid.UUID, link_id: uuid.UUID, ctx: Auth) -> None:
    workitems.remove_link(ctx, project_id, item_id, link_id)


@router.get("/work-items/{item_id}/comments", response_model=list[CommentOut])
def comments(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> list[CommentOut]:
    return workitems.item_comments(ctx, project_id, item_id)


@router.post("/work-items/{item_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(
    project_id: uuid.UUID, item_id: uuid.UUID, body: CommentCreate, ctx: Auth
) -> CommentOut:
    return workitems.comment_on_item(ctx, project_id, item_id, body)


@router.get("/board", response_model=BoardOut)
def board(
    project_id: uuid.UUID, ctx: Auth, sprint_id: uuid.UUID | None = None, all: bool = False
) -> BoardOut:
    return planning.board(ctx, project_id, sprint_id, all)


@router.get("/sprints", response_model=list[SprintOut])
def sprints(project_id: uuid.UUID, ctx: Auth) -> list[SprintOut]:
    return planning.list_sprints(ctx, project_id)


@router.post("/sprints", response_model=SprintOut, status_code=201)
def create_sprint(project_id: uuid.UUID, body: SprintCreate, ctx: Auth) -> SprintOut:
    return planning.create_sprint(ctx, project_id, body)


@router.patch("/sprints/{sprint_id}", response_model=SprintOut)
def update_sprint(
    project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintUpdate, ctx: Auth
) -> SprintOut:
    return planning.update_sprint(ctx, project_id, sprint_id, body)


@router.post("/sprints/{sprint_id}/start", response_model=SprintOut)
def start_sprint(project_id: uuid.UUID, sprint_id: uuid.UUID, ctx: Auth) -> SprintOut:
    return planning.start_sprint(ctx, project_id, sprint_id)


@router.post("/sprints/{sprint_id}/complete", response_model=SprintOut)
def complete_sprint(
    project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintComplete, ctx: Auth
) -> SprintOut:
    return planning.complete_sprint(ctx, project_id, sprint_id, body)


@router.post("/sprints/{sprint_id}/items", response_model=SprintOut)
def add_sprint_items(
    project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintItems, ctx: Auth
) -> SprintOut:
    return planning.add_items(ctx, project_id, sprint_id, body)


@router.post("/sprints/{sprint_id}/items/remove", response_model=SprintOut)
def remove_sprint_items(
    project_id: uuid.UUID, sprint_id: uuid.UUID, body: SprintItems, ctx: Auth
) -> SprintOut:
    return planning.remove_items(ctx, project_id, sprint_id, body)


@router.get("/milestones", response_model=list[MilestoneOut])
def milestones(project_id: uuid.UUID, ctx: Auth) -> list[MilestoneOut]:
    return planning.list_milestones(ctx, project_id)


@router.post("/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(project_id: uuid.UUID, body: MilestoneCreate, ctx: Auth) -> MilestoneOut:
    return planning.create_milestone(ctx, project_id, body)


@router.patch("/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(
    project_id: uuid.UUID, milestone_id: uuid.UUID, body: MilestoneUpdate, ctx: Auth
) -> MilestoneOut:
    return planning.update_milestone(ctx, project_id, milestone_id, body)


@router.delete("/milestones/{milestone_id}", status_code=204)
def delete_milestone(project_id: uuid.UUID, milestone_id: uuid.UUID, ctx: Auth) -> None:
    planning.delete_milestone(ctx, project_id, milestone_id)

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import Auth, AuthContext, require_org_perm
from app.core.permissions import Perm
from app.schemas.common import Page
from app.schemas.dashboard import ActivityOut, DashboardOut, NotificationOut
from app.schemas.project import (
    MemberAdd,
    MemberRolesUpdate,
    MethodologyOut,
    ProjectCreate,
    ProjectMemberOut,
    ProjectOut,
    ProjectUpdate,
)
from app.services import dashboard as dashboard_service
from app.services import projects as service

router = APIRouter(tags=["projects"])
Creator = Annotated[AuthContext, Depends(require_org_perm(Perm.PROJECT_CREATE))]
PageNo = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]

METHODOLOGY_INFO = [
    ("agile_scrum", "Agile/Scrum", "Backlog and sprints, iterative delivery"),
    ("waterfall", "Waterfall", "Sequential phases with gates"),
    ("iterative", "Iterative", "Repeated cycles that refine the whole product"),
    ("incremental", "Incremental", "Product delivered in functional increments"),
    ("v_model", "V-Model", "Each development phase paired with a test phase"),
    ("spiral", "Spiral", "Risk-driven cycles"),
    ("hybrid", "Hybrid", "Gated planning with iterative delivery"),
]


@router.get("/methodologies", response_model=list[MethodologyOut])
def methodologies(_: Auth) -> list[MethodologyOut]:
    return [MethodologyOut(key=k, name=n, description=d) for k, n, d in METHODOLOGY_INFO]


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: Auth) -> DashboardOut:
    return dashboard_service.dashboard(ctx)


@router.get("/projects", response_model=Page[ProjectOut])
def list_projects(
    ctx: Auth,
    q: str | None = None,
    status: str | None = None,
    health: str | None = None,
    methodology: str | None = None,
    sort: str = "-updated_at",
    page: PageNo = 1,
    page_size: PageSize = 25,
) -> Page[ProjectOut]:
    return service.list_projects(
        ctx,
        q=q,
        status=status,
        health=health,
        methodology=methodology,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, ctx: Creator) -> ProjectOut:
    return service.create(ctx, body)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, ctx: Auth) -> ProjectOut:
    return service.get(ctx, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: uuid.UUID, body: ProjectUpdate, ctx: Auth) -> ProjectOut:
    return service.update(ctx, project_id, body)


@router.delete("/projects/{project_id}", status_code=204)
def archive_project(project_id: uuid.UUID, ctx: Auth) -> None:
    service.archive(ctx, project_id)


@router.get("/projects/{project_id}/members", response_model=list[ProjectMemberOut])
def members(project_id: uuid.UUID, ctx: Auth) -> list[ProjectMemberOut]:
    return service.list_members(ctx, project_id)


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(project_id: uuid.UUID, body: MemberAdd, ctx: Auth) -> None:
    service.add_member(ctx, project_id, body)


@router.patch("/projects/{project_id}/members/{user_id}", status_code=204)
def update_member(
    project_id: uuid.UUID, user_id: uuid.UUID, body: MemberRolesUpdate, ctx: Auth
) -> None:
    service.update_member_roles(ctx, project_id, user_id, body.roles)


@router.delete("/projects/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: uuid.UUID, user_id: uuid.UUID, ctx: Auth) -> None:
    service.remove_member(ctx, project_id, user_id)


@router.get("/projects/{project_id}/activity", response_model=Page[ActivityOut])
def activity(
    project_id: uuid.UUID, ctx: Auth, page: PageNo = 1, page_size: PageSize = 25
) -> Page[ActivityOut]:
    return dashboard_service.project_activity(ctx, project_id, page, page_size)


@router.get("/org/people", response_model=list[ProjectMemberOut])
def org_people(ctx: Auth) -> list[ProjectMemberOut]:
    """Names for pickers (add-member dialogs). Visible to every org member; no roles/secrets."""
    from app.services.org import list_members

    return [
        ProjectMemberOut(user_id=m.user_id, email=m.email, display_name=m.display_name, roles=[])
        for m in list_members(ctx)
        if m.is_active
    ]


@router.get("/notifications", response_model=Page[NotificationOut])
def notifications(
    ctx: Auth, unread_only: bool = False, page: PageNo = 1, page_size: PageSize = 25
) -> Page[NotificationOut]:
    return dashboard_service.list_notifications(ctx, unread_only, page, page_size)


@router.post("/notifications/read-all", status_code=204)
def read_all(ctx: Auth) -> None:
    dashboard_service.mark_all_read(ctx)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: uuid.UUID, ctx: Auth) -> None:
    dashboard_service.mark_read(ctx, notification_id)

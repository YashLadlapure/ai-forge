"""Analytics and deployment routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import Auth, AuthContext, require_org_perm
from app.core.permissions import Perm
from app.schemas.analytics import (
    DeploymentCreate,
    DeploymentOut,
    DeploymentSummary,
    ModelComparison,
    OrgAnalytics,
    ProjectAnalytics,
)
from app.schemas.common import Page
from app.services import analytics, deployments

router = APIRouter(tags=["analytics"])
P = "/projects/{project_id}"
Days = Annotated[int, Query(ge=7, le=365)]
Admin = Annotated[AuthContext, Depends(require_org_perm(Perm.ORG_MANAGE_MEMBERS))]


@router.get(f"{P}/analytics", response_model=ProjectAnalytics)
def project_analytics(project_id: uuid.UUID, ctx: Auth) -> ProjectAnalytics:
    return analytics.project(ctx, project_id)


@router.get("/org/analytics", response_model=OrgAnalytics)
def org_analytics(ctx: Auth, days: Days = 30) -> OrgAnalytics:
    return analytics.organization(ctx, days)


@router.get("/org/analytics/models", response_model=ModelComparison)
def model_comparison(ctx: Admin, days: Days = 30) -> ModelComparison:
    return analytics.model_comparison(ctx, days)


@router.get(f"{P}/deployments", response_model=Page[DeploymentOut])
def list_deployments(
    project_id: uuid.UUID,
    ctx: Auth,
    environment: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[DeploymentOut]:
    return deployments.list_(ctx, project_id, environment, page, page_size)


@router.post(f"{P}/deployments", response_model=DeploymentOut, status_code=201)
def record_deployment(project_id: uuid.UUID, body: DeploymentCreate, ctx: Auth) -> DeploymentOut:
    return deployments.record(ctx, project_id, body)


@router.get(f"{P}/deployments/summary", response_model=DeploymentSummary)
def deployment_summary(
    project_id: uuid.UUID, ctx: Auth, days: Days = 30, environment: str | None = None
) -> DeploymentSummary:
    return deployments.summary(ctx, project_id, days, environment)

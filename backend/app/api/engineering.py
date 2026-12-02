"""Engineering intelligence routes: metrics, change impact, predictions."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.core.deps import Auth
from app.schemas.engineering import EngineeringMetrics, ImpactOut, PredictionsOut
from app.services import engineering

router = APIRouter(tags=["engineering"])
P = "/projects/{project_id}"


@router.get(f"{P}/engineering/metrics", response_model=EngineeringMetrics)
def get_metrics(project_id: uuid.UUID, ctx: Auth) -> EngineeringMetrics:
    return engineering.metrics(ctx, project_id)


@router.get(f"{P}/engineering/impact", response_model=ImpactOut)
def get_impact(
    project_id: uuid.UUID,
    ctx: Auth,
    entity: Annotated[Literal["artifact", "work_item"], Query()],
    id: Annotated[uuid.UUID, Query()],
) -> ImpactOut:
    return engineering.impact(ctx, project_id, entity, id)


@router.get(f"{P}/work-items/{{item_id}}/predictions", response_model=PredictionsOut)
def get_predictions(project_id: uuid.UUID, item_id: uuid.UUID, ctx: Auth) -> PredictionsOut:
    return engineering.predictions(ctx, project_id, item_id)

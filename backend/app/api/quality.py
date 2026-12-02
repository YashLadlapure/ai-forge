"""Quality routes: test management, security findings and scans."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import Auth
from app.schemas.common import Page
from app.schemas.quality import (
    DependencyScanIn,
    ExecutionIn,
    ExecutionOut,
    FindingOut,
    FindingUpdate,
    ImportIn,
    QualitySummary,
    ScanResult,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
)
from app.services import quality, scanning

router = APIRouter(tags=["quality"])
P = "/projects/{project_id}"
PageNo = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


@router.get(f"{P}/quality/summary", response_model=QualitySummary)
def summary(project_id: uuid.UUID, ctx: Auth) -> QualitySummary:
    return quality.summary(ctx, project_id)


@router.get(f"{P}/test-cases", response_model=Page[TestCaseOut])
def list_cases(
    project_id: uuid.UUID,
    ctx: Auth,
    status: str | None = None,
    result: str | None = None,
    requirement_id: uuid.UUID | None = None,
    page: PageNo = 1,
    page_size: PageSize = 25,
) -> Page[TestCaseOut]:
    return quality.list_cases(ctx, project_id, status, result, requirement_id, page, page_size)


@router.post(f"{P}/test-cases", response_model=TestCaseOut, status_code=201)
def create_case(project_id: uuid.UUID, body: TestCaseCreate, ctx: Auth) -> TestCaseOut:
    return quality.create_case(ctx, project_id, body)


@router.post(f"{P}/test-cases/import", response_model=list[TestCaseOut], status_code=201)
def import_cases(project_id: uuid.UUID, body: ImportIn, ctx: Auth) -> list[TestCaseOut]:
    return quality.import_from_run(ctx, project_id, body.run_id)


@router.patch(f"{P}/test-cases/{{case_id}}", response_model=TestCaseOut)
def update_case(
    project_id: uuid.UUID, case_id: uuid.UUID, body: TestCaseUpdate, ctx: Auth
) -> TestCaseOut:
    return quality.update_case(ctx, project_id, case_id, body)


@router.get(f"{P}/test-cases/{{case_id}}/executions", response_model=list[ExecutionOut])
def executions(project_id: uuid.UUID, case_id: uuid.UUID, ctx: Auth) -> list[ExecutionOut]:
    return quality.executions(ctx, project_id, case_id)


@router.post(f"{P}/test-cases/{{case_id}}/executions", response_model=ExecutionOut, status_code=201)
def execute(
    project_id: uuid.UUID, case_id: uuid.UUID, body: ExecutionIn, ctx: Auth
) -> ExecutionOut:
    return quality.execute(ctx, project_id, case_id, body)


@router.get(f"{P}/security/findings", response_model=Page[FindingOut])
def findings(
    project_id: uuid.UUID,
    ctx: Auth,
    status: str | None = None,
    severity: str | None = None,
    page: PageNo = 1,
    page_size: PageSize = 25,
) -> Page[FindingOut]:
    return scanning.list_findings(ctx, project_id, status, severity, page, page_size)


@router.patch(f"{P}/security/findings/{{finding_id}}", response_model=FindingOut)
def update_finding(
    project_id: uuid.UUID, finding_id: uuid.UUID, body: FindingUpdate, ctx: Auth
) -> FindingOut:
    return scanning.update_finding(ctx, project_id, finding_id, body)


@router.post(f"{P}/security/scans/secrets", response_model=ScanResult)
def scan_secrets(project_id: uuid.UUID, ctx: Auth) -> ScanResult:
    return scanning.scan_secrets(ctx, project_id)


@router.post(f"{P}/security/scans/dependencies", response_model=ScanResult)
def scan_dependencies(project_id: uuid.UUID, body: DependencyScanIn, ctx: Auth) -> ScanResult:
    return scanning.scan_dependencies(ctx, project_id, body)

"""Test management and the quality summary."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.core.deps import AuthContext
from app.core.errors import bad_request, not_found
from app.core.permissions import Perm, project_permissions
from app.models import (
    GitLink,
    SecurityFinding,
    TestCase,
    TestExecution,
    User,
    WorkItem,
)
from app.schemas.common import Page
from app.schemas.quality import (
    ExecutionIn,
    ExecutionOut,
    QualitySummary,
    SecuritySummary,
    TestCaseCreate,
    TestCaseOut,
    TestCaseUpdate,
    Uncovered,
)
from app.schemas.workspace import WorkItemCreate
from app.services import ai as ai_service
from app.services import projects as project_service
from app.services import workitems
from app.services.governance import record_activity

KINDS = {"functional", "edge", "negative", "security", "performance", "accessibility"}


def _requirement(ctx: AuthContext, project_id: uuid.UUID, rid: uuid.UUID) -> WorkItem:
    r = ctx.session.scalar(
        select(WorkItem).where(
            WorkItem.id == rid,
            WorkItem.project_id == project_id,
            WorkItem.organization_id == ctx.org_id,
            WorkItem.deleted_at.is_(None),
        )
    )
    if r is None or r.type not in ("requirement", "story"):
        raise bad_request("Choose a requirement or story from this project", "invalid_requirement")
    return r


def _out(ctx: AuthContext, rows: list[TestCase], key: str) -> list[TestCaseOut]:
    ids = {r.requirement_id for r in rows if r.requirement_id}
    numbers = (
        dict(
            ctx.session.execute(
                select(WorkItem.id, WorkItem.number).where(WorkItem.id.in_(ids))
            ).all()
        )
        if ids
        else {}
    )
    return [
        TestCaseOut(
            id=t.id,
            title=t.title,
            kind=t.kind,
            requirement_id=t.requirement_id,
            requirement_key=f"{key}-{numbers[t.requirement_id]}"
            if t.requirement_id in numbers
            else None,
            preconditions=t.preconditions,
            steps=list(t.steps or []),
            expected=t.expected,
            status=t.status,
            source=t.source,
            latest_result=t.latest_result,
            last_executed_at=t.last_executed_at,
            created_at=t.created_at,
        )
        for t in rows
    ]


def _case(ctx: AuthContext, project_id: uuid.UUID, case_id: uuid.UUID) -> TestCase:
    t = ctx.session.scalar(
        select(TestCase).where(
            TestCase.id == case_id,
            TestCase.project_id == project_id,
            TestCase.organization_id == ctx.org_id,
        )
    )
    if t is None:
        raise not_found("Test case")
    return t


def list_cases(
    ctx: AuthContext,
    project_id: uuid.UUID,
    status: str | None,
    result: str | None,
    requirement_id: uuid.UUID | None,
    page: int,
    page_size: int,
) -> Page[TestCaseOut]:
    project, _ = project_service.load(ctx, project_id)
    conds: list[Any] = [TestCase.project_id == project_id, TestCase.organization_id == ctx.org_id]
    if status:
        conds.append(TestCase.status == status)
    if result is not None:
        conds.append(TestCase.latest_result == ("" if result == "not_run" else result))
    if requirement_id:
        conds.append(TestCase.requirement_id == requirement_id)
    s = ctx.session
    total = s.scalar(select(func.count()).select_from(TestCase).where(*conds)) or 0
    rows = list(
        s.scalars(
            select(TestCase)
            .where(*conds)
            .order_by(TestCase.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return Page(items=_out(ctx, rows, project.key), page=page, page_size=page_size, total=total)


def create_case(ctx: AuthContext, project_id: uuid.UUID, body: TestCaseCreate) -> TestCaseOut:
    project, _ = project_service.load(ctx, project_id, Perm.WORK_EDIT)
    if body.requirement_id:
        _requirement(ctx, project_id, body.requirement_id)
    t = TestCase(
        organization_id=ctx.org_id,
        project_id=project_id,
        requirement_id=body.requirement_id,
        title=body.title.strip(),
        kind=body.kind,
        preconditions=body.preconditions,
        steps=[x.strip() for x in body.steps if x.strip()],
        expected=body.expected,
        created_by=ctx.user.id,
    )
    ctx.session.add(t)
    ctx.session.commit()
    return _out(ctx, [t], project.key)[0]


def update_case(
    ctx: AuthContext, project_id: uuid.UUID, case_id: uuid.UUID, body: TestCaseUpdate
) -> TestCaseOut:
    project, _ = project_service.load(ctx, project_id, Perm.WORK_EDIT)
    t = _case(ctx, project_id, case_id)
    data = body.model_dump(exclude_unset=True, exclude={"clear_requirement", "requirement_id"})
    for k, v in data.items():
        if v is not None:
            setattr(t, k, v)
    if body.clear_requirement:
        t.requirement_id = None
    elif body.requirement_id:
        _requirement(ctx, project_id, body.requirement_id)
        t.requirement_id = body.requirement_id
    ctx.session.commit()
    return _out(ctx, [t], project.key)[0]


def import_from_run(
    ctx: AuthContext, project_id: uuid.UUID, run_id: uuid.UUID
) -> list[TestCaseOut]:
    project, _ = project_service.load(ctx, project_id, Perm.WORK_EDIT)
    run = ai_service._visible_run(ctx, project_id, run_id)  # same visibility rule as the run page
    if run.agent_key != "testing" or run.status != "succeeded" or not run.output:
        raise bad_request("Only a finished Testing agent run can be imported", "invalid_run")
    source = f"agent:{run.id}"
    s = ctx.session
    have = set(
        s.scalars(
            select(TestCase.title).where(
                TestCase.project_id == project_id, TestCase.source == source
            )
        )
    )
    made: list[TestCase] = []
    for c in run.output.get("test_cases", []):  # type: ignore[attr-defined]
        title = str(c.get("title", "")).strip()[:200]
        if len(title) < 2 or title in have:
            continue
        have.add(title)
        kind = c.get("kind") if c.get("kind") in KINDS else "functional"
        made.append(
            TestCase(
                organization_id=ctx.org_id,
                project_id=project_id,
                title=title,
                kind=kind,
                preconditions=str(c.get("preconditions", ""))[:4000],
                steps=[str(x)[:500] for x in c.get("steps", [])][:30],
                expected=str(c.get("expected", ""))[:4000],
                source=source,
                created_by=ctx.user.id,
            )
        )
    s.add_all(made)
    s.commit()
    return _out(ctx, made, project.key)


def execute(
    ctx: AuthContext, project_id: uuid.UUID, case_id: uuid.UUID, body: ExecutionIn
) -> ExecutionOut:
    project, _ = project_service.load(ctx, project_id, Perm.WORK_EDIT)
    t = _case(ctx, project_id, case_id)
    if t.status != "active":
        raise bad_request("A retired test case cannot be run", "case_retired")
    s = ctx.session
    bug_id = None
    if body.create_bug:
        if body.result != "fail":
            raise bad_request("A bug can only be created for a failed run", "invalid_bug_request")
        bug = workitems.create(
            ctx,
            project_id,
            WorkItemCreate(
                type="bug",
                title=f"Failed test: {t.title}"[:300],
                priority="high",
                description=f"Test case failed.\n\nExpected: {t.expected}\n\nNotes: {body.notes}\nBuild: {body.build_ref}",
            ),
        )
        bug_id = bug.id
    ex = TestExecution(
        organization_id=ctx.org_id,
        project_id=project_id,
        test_case_id=t.id,
        result=body.result,
        notes=body.notes,
        build_ref=body.build_ref,
        bug_id=bug_id,
        executed_by=ctx.user.id,
    )
    s.add(ex)
    t.latest_result, t.last_executed_at = body.result, datetime.now(UTC)
    record_activity(
        s,
        org_id=ctx.org_id,
        project_id=project_id,
        actor_id=ctx.user.id,
        verb="test.executed",
        entity_type="test_case",
        entity_id=t.id,
        summary=f"{ctx.user.display_name} ran “{t.title}”: {body.result}",
    )
    s.commit()
    return ExecutionOut(
        id=ex.id,
        result=ex.result,
        notes=ex.notes,
        build_ref=ex.build_ref,
        bug_id=bug_id,
        executed_by_name=ctx.user.display_name,
        created_at=ex.created_at,
    )


def executions(ctx: AuthContext, project_id: uuid.UUID, case_id: uuid.UUID) -> list[ExecutionOut]:
    project_service.load(ctx, project_id)
    _case(ctx, project_id, case_id)
    rows = ctx.session.execute(
        select(TestExecution, User.display_name)
        .outerjoin(User, User.id == TestExecution.executed_by)
        .where(TestExecution.test_case_id == case_id)
        .order_by(TestExecution.created_at.desc())
        .limit(50)
    ).all()
    return [
        ExecutionOut(
            id=e.id,
            result=e.result,
            notes=e.notes,
            build_ref=e.build_ref,
            bug_id=e.bug_id,
            executed_by_name=name,
            created_at=e.created_at,
        )
        for e, name in rows
    ]


def summary(ctx: AuthContext, project_id: uuid.UUID) -> QualitySummary:
    project, member = project_service.load(ctx, project_id)
    s = ctx.session
    final = workitems.final_status(project)
    reqs = list(
        s.scalars(
            select(WorkItem)
            .where(
                WorkItem.project_id == project_id,
                WorkItem.organization_id == ctx.org_id,
                WorkItem.deleted_at.is_(None),
                WorkItem.type == "requirement",
                WorkItem.status != "rejected",
            )
            .order_by(WorkItem.number)
        )
    )
    cases = list(
        s.scalars(
            select(TestCase).where(
                TestCase.project_id == project_id,
                TestCase.organization_id == ctx.org_id,
                TestCase.status == "active",
            )
        )
    )
    covered = {c.requirement_id for c in cases if c.requirement_id}
    by_result = {"pass": 0, "fail": 0, "blocked": 0, "skipped": 0, "not_run": 0}
    for c in cases:
        by_result[c.latest_result or "not_run"] += 1
    executed = len(cases) - by_result["not_run"]
    open_bugs = (
        s.scalar(
            select(func.count())
            .select_from(WorkItem)
            .where(
                WorkItem.project_id == project_id,
                WorkItem.organization_id == ctx.org_id,
                WorkItem.deleted_at.is_(None),
                WorkItem.type == "bug",
                WorkItem.status != final,
            )
        )
        or 0
    )
    failing_ci = (
        s.scalar(
            select(func.count())
            .select_from(GitLink)
            .where(
                GitLink.project_id == project_id,
                GitLink.kind == "pull_request",
                GitLink.state == "open",
                GitLink.ci_state == "failure",
            )
        )
        or 0
    )
    security = None
    if Perm.SECURITY_MANAGE in project_permissions(member.roles):
        rows = s.execute(
            select(SecurityFinding.severity, func.count())
            .where(
                SecurityFinding.project_id == project_id,
                SecurityFinding.status.in_(["open", "triaged"]),
            )
            .group_by(SecurityFinding.severity)
        ).all()
        sev = {k: int(v) for k, v in rows}
        security = SecuritySummary(open_by_severity=sev, open_total=sum(sev.values()))
    return QualitySummary(
        requirements=len(reqs),
        covered_requirements=sum(1 for r in reqs if r.id in covered),
        uncovered=[
            Uncovered(id=r.id, key=f"{project.key}-{r.number}", title=r.title)
            for r in reqs
            if r.id not in covered
        ][:20],
        active_cases=len(cases),
        by_result=by_result,
        pass_rate=round(by_result["pass"] / executed, 3) if executed else None,
        open_bugs=int(open_bugs),
        failing_ci_links=int(failing_ci),
        security=security,
    )

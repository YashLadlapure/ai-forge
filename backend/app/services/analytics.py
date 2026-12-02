"""Project and organization analytics, and the model comparison. Everything is computed from
recorded data; nothing is estimated or ranked without a stated basis."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core.deps import AuthContext
from app.core.permissions import Perm, project_permissions
from app.ml import analogy
from app.models import (
    AgentRun,
    Artifact,
    ModelCall,
    ModelVersion,
    SecurityFinding,
    TestExecution,
    WorkItem,
)
from app.models.base import utcnow
from app.repositories import projects as repo
from app.schemas.analytics import (
    AgentUsage,
    MlStatus,
    ModelComparison,
    ModelStats,
    OrgAnalytics,
    ProjectAnalytics,
    SeverityCount,
    VersionRow,
    WeekPoint,
)
from app.services import deployments, engineering, workitems
from app.services import projects as project_service

WEEKS = 8
SEVERITIES = ("critical", "high", "medium", "low", "info")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _weeks() -> dict[date, WeekPoint]:
    this = _monday(utcnow().date())
    return {
        w: WeekPoint(week=w) for w in (this - timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1))
    }


def _flow(
    weeks: dict[date, WeekPoint],
    items: list[WorkItem],
    executions: list[TestExecution],
) -> None:
    for i in items:
        if i.type == "requirement" or i.type == "epic":
            continue
        c = weeks.get(_monday(_aware(i.created_at).date()))
        if c:
            c.created += 1
        if i.completed_at:
            d = weeks.get(_monday(_aware(i.completed_at).date()))
            if d:
                d.completed += 1
    for e in executions:
        w = weeks.get(_monday(_aware(e.created_at).date()))
        if w and e.result == "pass":
            w.passed += 1
        elif w and e.result == "fail":
            w.failed += 1


def _pass_rate(executions: list[TestExecution]) -> float | None:
    decided = [e for e in executions if e.result in ("pass", "fail")]
    return round(sum(e.result == "pass" for e in decided) / len(decided), 3) if decided else None


def _agents(ctx: AuthContext, project_ids: list[uuid.UUID], since: datetime) -> list[AgentUsage]:
    rows = ctx.session.execute(
        select(AgentRun.agent_key, AgentRun.status, Artifact.status)
        .outerjoin(Artifact, Artifact.id == AgentRun.result_artifact_id)
        .where(
            AgentRun.organization_id == ctx.org_id,
            AgentRun.project_id.in_(project_ids),
            AgentRun.created_at >= since,
        )
    ).all()
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for key, status, art in rows:
        a = acc[key]
        a[0] += 1
        a[1] += status == "succeeded"
        a[2] += status == "failed"
        a[3] += art == "approved"
        a[4] += art == "rejected"
    return [
        AgentUsage(
            agent_key=k,
            runs=a[0],
            succeeded=a[1],
            failed=a[2],
            approved=a[3],
            rejected=a[4],
            approval_rate=round(a[3] / (a[3] + a[4]), 3) if a[3] + a[4] else None,
        )
        for k, a in sorted(acc.items())
    ]


def _severities(rows: list[str]) -> list[SeverityCount]:
    return [SeverityCount(severity=s, open=rows.count(s)) for s in SEVERITIES if s in rows]


def project(ctx: AuthContext, project_id: uuid.UUID) -> ProjectAnalytics:
    proj, member = project_service.load(ctx, project_id)
    s = ctx.session
    since = utcnow() - timedelta(weeks=WEEKS)
    items = engineering.project_items(ctx, project_id)
    executions = list(
        s.scalars(
            select(TestExecution).where(
                TestExecution.project_id == project_id,
                TestExecution.organization_id == ctx.org_id,
            )
        )
    )
    weeks = _weeks()
    _flow(weeks, items, [e for e in executions if _aware(e.created_at) >= since])
    deliverable = [i for i in items if i.type in engineering.DELIVERABLE]
    final = workitems.final_status(proj)
    security = None
    if Perm.SECURITY_MANAGE in project_permissions(member.roles):
        security = _severities(
            list(
                s.scalars(
                    select(SecurityFinding.severity).where(
                        SecurityFinding.project_id == project_id,
                        SecurityFinding.organization_id == ctx.org_id,
                        SecurityFinding.status.in_(("open", "triaged")),
                    )
                )
            )
        )
    sets = engineering.example_sets(ctx, proj, items, None)
    ml: list[MlStatus] = []
    for kind, label, ex in (
        ("effort", "regression", sets.effort),
        ("defect", "binary", sets.defect),
        ("late", "binary", sets.late),
    ):
        ex = ex[: analogy.MAX_EXAMPLES]
        ev = analogy.evaluate(label, ex)  # type: ignore[arg-type]
        ready = len(ex) >= analogy.MIN_EXAMPLES
        ml.append(
            MlStatus(
                kind=kind,
                examples=len(ex),
                available=ready,
                reliable=ready and ev.reliable,
                model_error=ev.model_error if ready else None,
                baseline_error=ev.baseline_error if ready else None,
                reason=ev.reason,
            )
        )
    return ProjectAnalytics(
        weeks=list(weeks.values()),
        totals={
            "work_items": len(deliverable),
            "finished": sum(i.status == final for i in deliverable),
            "open_bugs": sum(i.type == "bug" and i.status != final for i in items),
            "test_executions": len(executions),
        },
        pass_rate=_pass_rate(executions),
        agents=_agents(ctx, [project_id], utcnow() - timedelta(days=90)),
        security=security,
        ml=ml,
        deployments=deployments.summary(ctx, project_id, 30, None),
    )


def organization(ctx: AuthContext, days: int) -> OrgAnalytics:
    s = ctx.session
    rows = s.execute(repo.visible_projects(ctx.org_id, ctx.user.id)).all()
    open_ = [(p, m) for p, m in rows if p.status != "archived"]
    ids = [p.id for p, _ in open_]
    by_status: dict[str, int] = defaultdict(int)
    by_health: dict[str, int] = defaultdict(int)
    for p, _ in open_:
        by_status[p.status] += 1
        by_health[p.health] += 1
    weeks = _weeks()
    since_w = utcnow() - timedelta(weeks=WEEKS)
    since = utcnow() - timedelta(days=days)
    items: list[WorkItem] = []
    executions: list[TestExecution] = []
    findings: list[str] = []
    runs: dict[str, int] = defaultdict(int)
    managed = [p.id for p, m in open_ if Perm.SECURITY_MANAGE in project_permissions(m.roles)]
    if ids:
        items = list(
            s.scalars(
                select(WorkItem).where(
                    WorkItem.organization_id == ctx.org_id,
                    WorkItem.project_id.in_(ids),
                    WorkItem.deleted_at.is_(None),
                )
            )
        )
        executions = list(
            s.scalars(
                select(TestExecution).where(
                    TestExecution.organization_id == ctx.org_id,
                    TestExecution.project_id.in_(ids),
                    TestExecution.created_at >= min(since, since_w),
                )
            )
        )
        for status in s.scalars(
            select(AgentRun.status).where(
                AgentRun.organization_id == ctx.org_id,
                AgentRun.project_id.in_(ids),
                AgentRun.created_at >= since,
            )
        ):
            runs[status] += 1
    if managed:
        findings = list(
            s.scalars(
                select(SecurityFinding.severity).where(
                    SecurityFinding.organization_id == ctx.org_id,
                    SecurityFinding.project_id.in_(managed),
                    SecurityFinding.status.in_(("open", "triaged")),
                )
            )
        )
    _flow(weeks, items, [e for e in executions if _aware(e.created_at) >= since_w])
    window_exec = [e for e in executions if _aware(e.created_at) >= since]
    counts: dict[str, int] = defaultdict(int)
    for e in window_exec:
        counts[e.result] += 1
    deps = deployments.window(ctx, days, ids) if ids else []
    return OrgAnalytics(
        days=days,
        projects_by_status=dict(by_status),
        projects_by_health=dict(by_health),
        weeks=list(weeks.values()),
        agent_runs=dict(runs),
        test_executions=dict(counts),
        pass_rate=_pass_rate(window_exec),
        security_open=_severities(findings),
        security_projects_covered=len(managed),
        deployments=deployments.summarize(deps, days),
    )


def _p95(values: list[int]) -> float | None:
    if not values:
        return None
    vs = sorted(values)
    return float(vs[min(len(vs) - 1, int(0.95 * len(vs)))])


def model_comparison(ctx: AuthContext, days: int) -> ModelComparison:
    s = ctx.session
    since = utcnow() - timedelta(days=days)
    calls = s.execute(
        select(
            ModelCall.provider,
            ModelCall.model,
            ModelCall.status,
            ModelCall.latency_ms,
            ModelCall.tokens_in,
            ModelCall.tokens_out,
        ).where(ModelCall.organization_id == ctx.org_id, ModelCall.created_at >= since)
    ).all()
    outcomes = s.execute(
        select(AgentRun.provider, AgentRun.model, AgentRun.status, Artifact.status)
        .outerjoin(Artifact, Artifact.id == AgentRun.result_artifact_id)
        .where(AgentRun.organization_id == ctx.org_id, AgentRun.created_at >= since)
    ).all()
    keys = {(c[0], c[1]) for c in calls}
    stats: list[ModelStats] = []
    for provider, model in sorted(keys):
        mine = [c for c in calls if (c[0], c[1]) == (provider, model)]
        ok = [c for c in mine if c[2] == "ok"]
        mine_runs = [o for o in outcomes if (o[0], o[1]) == (provider, model)]
        approved = sum(o[3] == "approved" for o in mine_runs)
        rejected = sum(o[3] == "rejected" for o in mine_runs)
        latencies = [c[3] for c in ok]
        stats.append(
            ModelStats(
                provider=provider,
                model=model,
                calls=len(mine),
                ok=len(ok),
                errors=sum(c[2] == "error" for c in mine),
                invalid_output=sum(c[2] == "invalid_output" for c in mine),
                error_rate=round((len(mine) - len(ok)) / len(mine), 3),
                avg_latency_ms=round(sum(latencies) / len(latencies), 1) if latencies else None,
                p95_latency_ms=_p95(latencies),
                tokens_in=sum(c[4] or 0 for c in mine),
                tokens_out=sum(c[5] or 0 for c in mine),
                runs_succeeded=sum(o[2] == "succeeded" for o in mine_runs),
                approved=approved,
                rejected=rejected,
                approval_rate=round(approved / (approved + rejected), 3)
                if approved + rejected
                else None,
            )
        )
    versions = [
        VersionRow(
            name=v.name,
            version=v.version,
            base_model=v.base_model,
            status=v.status,
            eval_metrics=v.eval_metrics,
        )
        for v in s.scalars(
            select(ModelVersion)
            .where(ModelVersion.organization_id == ctx.org_id)
            .order_by(ModelVersion.created_at.desc())
        )
    ]
    return ModelComparison(
        days=days,
        models=stats,
        versions=versions,
        note=(
            "Figures come from calls and runs in the period. Approval rate counts only drafts a "
            "reviewer has decided on, and depends on the tasks given to each model, so models "
            "that handled different work are not strictly comparable. Fine-tuned model quality "
            "is shown only from recorded evaluations."
        ),
    )

"""Engineering intelligence: delivery metrics, change impact and analogy-based predictions."""

import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from statistics import median
from typing import Literal

from sqlalchemy import func, select

from app.core.deps import AuthContext
from app.core.errors import bad_request, not_found
from app.ml import analogy
from app.models import (
    AgentRun,
    ApprovalRequest,
    Artifact,
    ArtifactRelationship,
    Project,
    Sprint,
    WorkItem,
    WorkItemLink,
)
from app.models.base import utcnow
from app.schemas.engineering import (
    AgentStats,
    ApprovalStats,
    CycleTime,
    EngineeringMetrics,
    ImpactNode,
    ImpactOut,
    Neighbour,
    Prediction,
    PredictionsOut,
    RiskSignal,
    SprintVelocity,
)
from app.services import artifacts, workitems
from app.services import projects as project_service

DELIVERABLE = ("story", "task", "bug", "subtask")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _pct(values: list[float], p: float) -> float:
    vs = sorted(values)
    return vs[min(len(vs) - 1, int(p * len(vs)))]


def metrics(ctx: AuthContext, project_id: uuid.UUID) -> EngineeringMetrics:
    project, _ = project_service.load(ctx, project_id)
    s = ctx.session
    final = workitems.final_status(project)
    base = (
        WorkItem.project_id == project_id,
        WorkItem.organization_id == ctx.org_id,
        WorkItem.deleted_at.is_(None),
        WorkItem.type.in_(DELIVERABLE),
    )
    items = list(s.scalars(select(WorkItem).where(*base)))
    open_items = [i for i in items if i.status != final]
    done = [i for i in items if i.status == final]

    by_status: dict[str, int] = defaultdict(int)
    for i in open_items:
        by_status[i.status] += 1

    days = [
        (_aware(i.completed_at) - _aware(i.created_at)).total_seconds() / 86400
        for i in done
        if i.completed_at is not None
    ]
    cycle = CycleTime(
        completed_items=len(days),
        median_days=round(median(days), 1) if days else None,
        p85_days=round(_pct(days, 0.85), 1) if days else None,
        note="Only items completed since completion times were recorded are counted."
        if len(days) < len(done)
        else "All finished items are counted.",
    )

    sprints = list(
        s.scalars(
            select(Sprint)
            .where(Sprint.project_id == project_id, Sprint.organization_id == ctx.org_id)
            .order_by(Sprint.created_at.desc())
            .limit(8)
        )
    )[::-1]
    velocity = []
    for sp in sprints:
        its = [i for i in items if i.sprint_id == sp.id]
        velocity.append(
            SprintVelocity(
                sprint=sp.name,
                status=sp.status,
                items=len(its),
                done_items=sum(1 for i in its if i.status == final),
                points=sum(i.story_points or 0 for i in its),
                done_points=sum(i.story_points or 0 for i in its if i.status == final),
            )
        )

    blocked_ids = set(
        s.scalars(
            select(WorkItemLink.to_id)
            .join(WorkItem, WorkItem.id == WorkItemLink.from_id)
            .where(
                WorkItemLink.project_id == project_id,
                WorkItemLink.kind == "blocks",
                WorkItem.deleted_at.is_(None),
                WorkItem.status != final,
            )
        )
    )
    today, now = date.today(), utcnow()
    at_risk: list[RiskSignal] = []
    for i in open_items:
        sig = []
        if i.due_date and i.due_date < today:
            sig.append("overdue")
        if i.id in blocked_ids:
            sig.append("blocked")
        if i.assignee_id is None:
            sig.append("unassigned")
        if i.story_points is None and i.type in ("story", "task"):
            sig.append("no estimate")
        if _aware(i.updated_at) < now - timedelta(days=14):
            sig.append("no change in 14 days")
        if len(sig) >= 2:
            at_risk.append(
                RiskSignal(
                    item_id=i.id,
                    key=f"{project.key}-{i.number}",
                    title=i.title,
                    status=i.status,
                    signals=sig,
                )
            )
    at_risk.sort(key=lambda r: (-len(r.signals), r.key))

    viewable = artifacts.viewable_artifact_ids(ctx, project_id)
    arts = list(s.scalars(select(Artifact).where(Artifact.id.in_(viewable)))) if viewable else []
    art_status: dict[str, int] = defaultdict(int)
    for a in arts:
        art_status[a.status] += 1
    reqs = (
        list(s.scalars(select(ApprovalRequest).where(ApprovalRequest.artifact_id.in_(viewable))))
        if viewable
        else []
    )
    pending = [r for r in reqs if r.status == "pending"]
    decided = [r for r in reqs if r.status != "pending" and r.decided_at is not None]
    hours = [
        (_aware(r.decided_at) - _aware(r.created_at)).total_seconds() / 3600
        for r in decided
        if r.decided_at
    ]
    approvals = ApprovalStats(
        pending=len(pending),
        decided=len(decided),
        median_decision_hours=round(median(hours), 1) if hours else None,
        oldest_pending_days=round(
            max((now - _aware(r.created_at)).total_seconds() / 86400 for r in pending), 1
        )
        if pending
        else None,
    )

    access = artifacts._access(ctx, project_id)
    conds = [
        AgentRun.project_id == project_id,
        AgentRun.organization_id == ctx.org_id,
        AgentRun.created_at >= now - timedelta(days=30),
    ]
    if not access.is_pm:
        conds.append(AgentRun.requested_by == ctx.user.id)
    counts = dict(
        s.execute(
            select(AgentRun.status, func.count()).where(*conds).group_by(AgentRun.status)
        ).all()
    )
    agents = AgentStats(
        runs_30d=sum(counts.values()),
        succeeded=counts.get("succeeded", 0),
        failed=counts.get("failed", 0),
        scope="project" if access.is_pm else "own",
    )

    bugs = [i for i in items if i.type == "bug"]
    return EngineeringMetrics(
        open_items=len(open_items),
        done_items=len(done),
        open_bugs=sum(1 for b in bugs if b.status != final),
        total_bugs=len(bugs),
        open_by_status=dict(by_status),
        cycle_time=cycle,
        velocity=velocity,
        at_risk=at_risk[:10],
        approvals=approvals,
        agents=agents,
        artifacts_by_status=dict(art_status),
    )


# ---- change impact ---------------------------------------------------------------------------------
def impact(ctx: AuthContext, project_id: uuid.UUID, entity: str, entity_id: uuid.UUID) -> ImpactOut:
    project, _ = project_service.load(ctx, project_id)
    if entity == "artifact":
        return _artifact_impact(ctx, project_id, entity_id)
    if entity == "work_item":
        return _item_impact(ctx, project, entity_id)
    raise bad_request("entity must be 'artifact' or 'work_item'", "invalid_entity")


def _artifact_impact(ctx: AuthContext, project_id: uuid.UUID, root_id: uuid.UUID) -> ImpactOut:
    s = ctx.session
    viewable = artifacts.viewable_artifact_ids(ctx, project_id)
    if root_id not in viewable:
        raise not_found("Artifact")
    rels = list(
        s.scalars(select(ArtifactRelationship).where(ArtifactRelationship.project_id == project_id))
    )
    arts = {a.id: a for a in s.scalars(select(Artifact).where(Artifact.id.in_(viewable)))}
    # `from` derives from / implements / verifies `to`, so a change to `to` reaches `from`.
    dependents: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = defaultdict(list)
    related: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for r in rels:
        if r.kind == "relates":
            related[r.from_id].add(r.to_id)
            related[r.to_id].add(r.from_id)
        else:
            dependents[r.to_id].append((r.from_id, r.kind.replace("_", " ")))
    nodes: dict[uuid.UUID, ImpactNode] = {}

    def add(aid: uuid.UUID, relation: str, depth: int) -> bool:
        a = arts.get(aid)  # hidden artifacts are skipped entirely, not counted
        if a is None or aid == root_id or aid in nodes:
            return False
        nodes[aid] = ImpactNode(
            entity="artifact",
            id=aid,
            title=a.title,
            key=None,
            status=a.status,
            relation=relation,
            depth=depth,
            needs_review=a.approved_version is not None,
        )
        return True

    frontier = [(root_id, 0)]
    while frontier:
        cur, d = frontier.pop(0)
        for nxt, kind in dependents.get(cur, []):
            if add(nxt, kind, d + 1):
                frontier.append((nxt, d + 1))
    for nxt in related.get(root_id, set()):
        add(nxt, "relates to", 1)
    return ImpactOut(
        root_title=arts[root_id].title,
        nodes=sorted(nodes.values(), key=lambda n: (n.depth, n.title)),
        note="Approved artifacts that depend on this one are marked for review.",
    )


def _item_impact(ctx: AuthContext, project, root_id: uuid.UUID) -> ImpactOut:  # type: ignore[no-untyped-def]
    s = ctx.session
    final = workitems.final_status(project)
    items = {
        i.id: i
        for i in s.scalars(
            select(WorkItem).where(
                WorkItem.project_id == project.id,
                WorkItem.organization_id == ctx.org_id,
                WorkItem.deleted_at.is_(None),
            )
        )
    }
    root = items.get(root_id)
    if root is None:
        raise not_found("Work item")
    links = list(s.scalars(select(WorkItemLink).where(WorkItemLink.project_id == project.id)))
    out_edges: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = defaultdict(list)
    related: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for ln in links:
        if ln.kind == "blocks":  # `from` blocks `to`: a delay or change in `from` reaches `to`
            out_edges[ln.from_id].append((ln.to_id, "blocked by this"))
        elif ln.kind == "implements":  # `from` implements `to`: a change in `to` reaches `from`
            out_edges[ln.to_id].append((ln.from_id, "implements this"))
        else:
            related[ln.from_id].add(ln.to_id)
            related[ln.to_id].add(ln.from_id)
    for i in items.values():
        if i.parent_id:
            out_edges[i.parent_id].append((i.id, "child"))
    nodes: dict[uuid.UUID, ImpactNode] = {}

    def add(iid: uuid.UUID, relation: str, depth: int) -> bool:
        i = items.get(iid)
        if i is None or iid == root_id or iid in nodes:
            return False
        nodes[iid] = ImpactNode(
            entity="work_item",
            id=iid,
            title=i.title,
            key=f"{project.key}-{i.number}",
            status=i.status,
            relation=relation,
            depth=depth,
            needs_review=i.status == final,
        )
        return True

    frontier = [(root_id, 0)]
    while frontier:
        cur, d = frontier.pop(0)
        for nxt, kind in out_edges.get(cur, []):
            if add(nxt, kind, d + 1):
                frontier.append((nxt, d + 1))
    for nxt in related.get(root_id, set()):
        add(nxt, "relates to", 1)
    return ImpactOut(
        root_title=root.title,
        nodes=sorted(nodes.values(), key=lambda n: (n.depth, n.key or "")),
        note="Finished items that depend on this one are marked for review.",
    )


# ---- predictions -----------------------------------------------------------------------------------
def _text(i: WorkItem) -> str:
    return f"{i.type} {i.title} {i.description} {i.acceptance_criteria} {' '.join(i.labels or [])}"


class ExampleSets:
    """Finished items turned into labelled examples for the three analogy estimators."""

    def __init__(
        self,
        names: dict[str, tuple[str, str]],
        effort: list[analogy.Example],
        defect: list[analogy.Example],
        late: list[analogy.Example],
    ) -> None:
        self.names, self.effort, self.defect, self.late = names, effort, defect, late


def example_sets(
    ctx: AuthContext, project: Project, all_items: list[WorkItem], exclude: uuid.UUID | None
) -> ExampleSets:
    s = ctx.session
    final = workitems.final_status(project)
    bug_ids = {i.id for i in all_items if i.type == "bug"}
    has_bug: set[uuid.UUID] = {i.parent_id for i in all_items if i.type == "bug" and i.parent_id}
    for ln in s.scalars(select(WorkItemLink).where(WorkItemLink.project_id == project.id)):
        if ln.to_id in bug_ids:
            has_bug.add(ln.from_id)
        if ln.from_id in bug_ids:
            has_bug.add(ln.to_id)
    finished = sorted(
        (i for i in all_items if i.status == final and i.id != exclude),
        key=lambda i: _aware(i.completed_at or i.updated_at),
        reverse=True,
    )
    return ExampleSets(
        {str(i.id): (f"{project.key}-{i.number}", i.title) for i in all_items},
        [
            analogy.Example(str(i.id), analogy.vectorize(_text(i)), float(i.story_points))
            for i in finished
            if i.story_points and i.type in DELIVERABLE
        ],
        [
            analogy.Example(str(i.id), analogy.vectorize(_text(i)), float(i.id in has_bug))
            for i in finished
            if i.type in ("story", "task")
        ],
        [
            analogy.Example(
                str(i.id),
                analogy.vectorize(_text(i)),
                float(_aware(i.completed_at).date() > i.due_date),
            )
            for i in finished
            if i.due_date and i.completed_at and i.type in DELIVERABLE
        ],
    )


def project_items(ctx: AuthContext, project_id: uuid.UUID) -> list[WorkItem]:
    return list(
        ctx.session.scalars(
            select(WorkItem).where(
                WorkItem.project_id == project_id,
                WorkItem.organization_id == ctx.org_id,
                WorkItem.deleted_at.is_(None),
            )
        )
    )


def predictions(ctx: AuthContext, project_id: uuid.UUID, item_id: uuid.UUID) -> PredictionsOut:
    project, _ = project_service.load(ctx, project_id)
    all_items = project_items(ctx, project_id)
    target = next((i for i in all_items if i.id == item_id), None)
    if target is None:
        raise not_found("Work item")
    sets = example_sets(ctx, project, all_items, item_id)
    names = sets.names
    vec = analogy.vectorize(_text(target))

    def run(
        kind: Literal["effort", "defect", "late"],
        label: str,
        examples: list[analogy.Example],
        akind: analogy.Kind,
        outcome: Callable[[float], str],
    ) -> Prediction:
        examples = examples[: analogy.MAX_EXAMPLES]
        ev = analogy.evaluate(akind, examples)
        if len(examples) < analogy.MIN_EXAMPLES:
            return Prediction(
                kind=kind,
                available=False,
                reliable=False,
                value=None,
                display="Not enough history",
                metric=ev.metric,
                model_error=None,
                baseline_error=None,
                examples=len(examples),
                reason=ev.reason,
                neighbours=[],
            )
        value, near = analogy.predict(akind, vec, examples)
        display = (
            f"{analogy.nearest_points(value)} story points"
            if akind == "regression"
            else f"{round(value * 100)}% {label}"
        )
        return Prediction(
            kind=kind,
            available=True,
            reliable=ev.reliable,
            value=round(value, 3),
            display=display,
            metric=ev.metric,
            model_error=ev.model_error,
            baseline_error=ev.baseline_error,
            examples=ev.n,
            reason=ev.reason,
            neighbours=[
                Neighbour(
                    key=names[n.ref][0],
                    title=names[n.ref][1],
                    outcome=outcome(n.label),
                    similarity=round(n.similarity, 2),
                )
                for n in near
            ],
        )

    return PredictionsOut(
        predictions=[
            run("effort", "", sets.effort, "regression", lambda v: f"{int(v)} points"),
            run(
                "defect",
                "chance of a linked bug",
                sets.defect,
                "binary",
                lambda v: "had bugs" if v else "no bugs",
            ),
            run(
                "late",
                "chance of finishing late",
                sets.late,
                "binary",
                lambda v: "finished late" if v else "on time",
            ),
        ],
        method=(
            "Analogy: the five most similarly worded finished items in this project vote. "
            "Similarity is by shared words, not meaning. A figure is marked reliable only if, "
            "tested on this project's own finished items, it beats a naive baseline."
        ),
    )

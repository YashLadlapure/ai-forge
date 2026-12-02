"""The Phase 6 agents: coding, testing, security, documentation, DevOps and monitoring.

Same contract as the Phase 4 agents: validated JSON in, Markdown rendered by the platform, a draft
artifact out, a human decision before anything counts. None of these agents executes code, calls
GitHub, or changes infrastructure; they only propose text.
"""

import json
import uuid

from pydantic import BaseModel, Field

from app.agents.definitions import _RULES, Short, _bullets
from app.agents.registry import AgentDefinition, register
from app.core.deps import AuthContext

Code = Field(max_length=6000)


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    esc = [[c.replace("|", "\\|").replace("\n", " ") for c in r] for r in rows]
    return [
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
        *("| " + " | ".join(r) + " |" for r in esc),
    ]


# ---- 4. Coding -----------------------------------------------------------------------------------
class CodeChange(BaseModel):
    path: str = Field(max_length=300)
    description: str = Short
    code: str = Code


class CodingOutput(BaseModel):
    summary: str = Short
    approach: str = Short
    changes: list[CodeChange] = Field(max_length=15)
    tests_to_add: list[str] = Field(max_length=20)
    risks: list[str] = Field(max_length=15)
    review_checklist: list[str] = Field(max_length=15)


def render_coding(o: BaseModel) -> str:
    assert isinstance(o, CodingOutput)
    out = [
        f"# Code proposal\n\n{o.summary}\n",
        "> Proposal only. It has not been run, compiled or tested. A developer must review it.\n",
        f"## Approach\n\n{o.approach}\n",
        "## Proposed changes\n",
    ]
    for c in o.changes:
        out.append(f"### `{c.path}`\n{c.description}\n\n````\n{c.code}\n````\n")
    out += [
        "## Tests to add\n",
        _bullets(o.tests_to_add),
        "\n## Risks\n",
        _bullets(o.risks),
        "\n## Review checklist\n",
        _bullets(o.review_checklist),
    ]
    return "\n".join(out)


CODING = register(
    AgentDefinition(
        key="coding",
        name="Coding Agent",
        description="Proposes code changes for a task from the design and requirements, with tests to add and a review checklist. Text only: nothing is run or committed.",
        allowed_roles=frozenset({"developer", "architect", "data_ml_engineer"}),
        artifact_type="code_proposal",
        default_title="Code proposal",
        input_types=("srs", "architecture", "design", "code_proposal"),
        system_prompt=(
            "You are a careful senior engineer. Propose the smallest change that satisfies the task "
            "and respects the supplied design. Give file paths, the code, tests that should be added, "
            "risks, and a checklist for the reviewer. State assumptions about the existing code you "
            "cannot see instead of inventing it. " + _RULES
        ),
        prompt_version="coding-1",
        output_model=CodingOutput,
        render=render_coding,
    )
)


# ---- 5. Testing and QA ---------------------------------------------------------------------------
class TestCase(BaseModel):
    __test__ = False  # not a pytest class
    title: str = Field(max_length=200)
    kind: str = Field(pattern="^(functional|edge|negative|security|performance|accessibility)$")
    requirement: str = Field(max_length=300)
    preconditions: str = Short
    steps: list[str] = Field(max_length=20)
    expected: str = Short


class TestingOutput(BaseModel):
    summary: str = Short
    test_cases: list[TestCase] = Field(max_length=50)
    coverage_gaps: list[str] = Field(max_length=20)
    risks: list[str] = Field(max_length=15)


def render_testing(o: BaseModel) -> str:
    assert isinstance(o, TestingOutput)
    out = [f"# Test plan\n\n{o.summary}\n", "## Test cases\n"]
    for i, t in enumerate(o.test_cases, 1):
        steps = "\n".join(f"   {n}. {s}" for n, s in enumerate(t.steps, 1))
        out.append(
            f"{i}. **{t.title}** ({t.kind}) — covers: {t.requirement}\n"
            f"   - Preconditions: {t.preconditions}\n   - Steps:\n{steps}\n   - Expected: {t.expected}"
        )
    out += ["\n## Coverage gaps\n", _bullets(o.coverage_gaps), "\n## Risks\n", _bullets(o.risks)]
    return "\n".join(out)


TESTING = register(
    AgentDefinition(
        key="testing",
        name="Testing and QA Agent",
        description="Designs test cases from requirements and designs, including edge and negative cases, and lists coverage gaps. It does not run tests.",
        allowed_roles=frozenset({"qa_engineer", "developer", "business_analyst"}),
        artifact_type="test_plan",
        default_title="Test plan",
        input_types=("srs", "prd", "design", "architecture", "code_proposal"),
        system_prompt=(
            "You are a QA lead. From the supplied requirements and designs, write test cases that a "
            "person could execute: each with the requirement it covers, preconditions, numbered "
            "steps and an expected result. Include edge, negative and security cases where they "
            "apply. List requirements the material leaves untestable or uncovered as coverage gaps. "
            + _RULES
        ),
        prompt_version="testing-1",
        output_model=TestingOutput,
        render=render_testing,
    )
)


# ---- 6. Security ---------------------------------------------------------------------------------
class Finding(BaseModel):
    title: str = Field(max_length=200)
    severity: str = Field(pattern="^(info|low|medium|high|critical)$")
    category: str = Field(max_length=100)
    evidence: str = Field(max_length=1500)  # where in the supplied material this comes from
    impact: str = Short
    remediation: str = Short
    confidence: str = Field(pattern="^(low|medium|high)$")


class SecurityOutput(BaseModel):
    summary: str = Short
    findings: list[Finding] = Field(max_length=40)
    threat_notes: list[str] = Field(max_length=20)
    not_assessed: list[str] = Field(max_length=15)


def render_security(o: BaseModel) -> str:
    assert isinstance(o, SecurityOutput)
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    fs = sorted(o.findings, key=lambda f: order[f.severity])
    out = [
        f"# Security review\n\n{o.summary}\n",
        "> Review of the supplied material only. It is not a scan or a penetration test, and "
        "findings are suggestions to be verified by a person.\n",
        "## Findings\n",
    ]
    out += (
        _table(
            ["Severity", "Finding", "Category", "Confidence"],
            [[f.severity, f.title, f.category, f.confidence] for f in fs],
        )
        if fs
        else ["_No findings reported._"]
    )
    for f in fs:
        out.append(
            f"\n### {f.title} ({f.severity})\n- Evidence: {f.evidence}\n- Impact: {f.impact}\n"
            f"- Remediation: {f.remediation}"
        )
    out += [
        "\n## Threat notes\n",
        _bullets(o.threat_notes),
        "\n## Not assessed\n",
        _bullets(o.not_assessed),
    ]
    return "\n".join(out)


SECURITY = register(
    AgentDefinition(
        key="security",
        name="Security Agent",
        description="Reviews designs, requirements and code proposals for security weaknesses, with severity, evidence and remediation. A review of text, not a scanner.",
        allowed_roles=frozenset({"security_engineer", "architect", "developer", "devops_engineer"}),
        artifact_type="security_report",
        default_title="Security review",
        input_types=("architecture", "design", "code_proposal", "srs", "devops_plan"),
        system_prompt=(
            "You are an application security engineer. Review only the supplied material. Report a "
            "finding only when you can point to the passage that supports it, quote or cite that "
            "passage in `evidence`, and rate your confidence honestly. Never invent vulnerabilities, "
            "CVE numbers or versions. List the areas you could not assess because the material did "
            "not cover them. " + _RULES
        ),
        prompt_version="security-1",
        output_model=SecurityOutput,
        render=render_security,
    )
)


# ---- 7. Documentation ----------------------------------------------------------------------------
class DocSection(BaseModel):
    heading: str = Field(max_length=200)
    paragraphs: list[str] = Field(max_length=15)
    bullets: list[str] = Field(max_length=25)


class DocumentationOutput(BaseModel):
    title: str = Field(max_length=200)
    audience: str = Field(max_length=200)
    summary: str = Short
    sections: list[DocSection] = Field(max_length=20)
    release_notes: list[str] = Field(max_length=30)
    open_questions: list[str] = Field(max_length=15)


def render_documentation(o: BaseModel) -> str:
    assert isinstance(o, DocumentationOutput)
    out = [f"# {o.title}\n\n_Audience: {o.audience}_\n\n{o.summary}\n"]
    for s in o.sections:
        out.append(f"## {s.heading}\n")
        out += [p + "\n" for p in s.paragraphs]
        if s.bullets:
            out.append(_bullets(s.bullets) + "\n")
    if o.release_notes:
        out += ["## Release notes\n", _bullets(o.release_notes), ""]
    out += ["## Open questions\n", _bullets(o.open_questions)]
    return "\n".join(out)


DOCUMENTATION = register(
    AgentDefinition(
        key="documentation",
        name="Documentation Agent",
        description="Writes technical or user documentation and release-note drafts from approved project material, and lists what it could not confirm.",
        allowed_roles=frozenset(
            {
                "developer",
                "business_analyst",
                "architect",
                "designer",
                "qa_engineer",
                "devops_engineer",
            }
        ),
        artifact_type="documentation",
        default_title="Documentation",
        input_types=("srs", "architecture", "design", "code_proposal", "release_plan"),
        system_prompt=(
            "You are a technical writer. Write clear documentation for the stated audience using only "
            "the supplied material. Do not describe behaviour the material does not state; put "
            "anything unclear in `open_questions`. Release notes list user-visible changes only. "
            + _RULES
        ),
        prompt_version="documentation-1",
        output_model=DocumentationOutput,
        render=render_documentation,
    )
)


# ---- 8. DevOps -----------------------------------------------------------------------------------
class PipelineStage(BaseModel):
    name: str = Field(max_length=100)
    purpose: str = Short
    steps: list[str] = Field(max_length=15)


class ConfigProposal(BaseModel):
    path: str = Field(max_length=300)
    purpose: str = Short
    content: str = Code


class DevOpsOutput(BaseModel):
    summary: str = Short
    pipeline: list[PipelineStage] = Field(max_length=12)
    configs: list[ConfigProposal] = Field(max_length=10)
    environments: list[str] = Field(max_length=10)
    release_checklist: list[str] = Field(max_length=25)
    rollback_plan: list[str] = Field(max_length=15)
    risks: list[str] = Field(max_length=15)


def render_devops(o: BaseModel) -> str:
    assert isinstance(o, DevOpsOutput)
    out = [
        f"# Delivery and operations plan\n\n{o.summary}\n",
        "> Proposal only. Nothing has been applied to any environment, pipeline or repository.\n",
        "## Pipeline\n",
    ]
    for st in o.pipeline:
        out.append(f"### {st.name}\n{st.purpose}\n\n{_bullets(st.steps)}\n")
    out.append("## Proposed configuration files\n")
    for c in o.configs:
        out.append(f"### `{c.path}`\n{c.purpose}\n\n````\n{c.content}\n````\n")
    out += [
        "## Environments\n",
        _bullets(o.environments),
        "\n## Release checklist\n",
        "\n".join(f"- [ ] {i}" for i in o.release_checklist) or "_None._",
        "\n## Rollback plan\n",
        "\n".join(f"{n}. {i}" for n, i in enumerate(o.rollback_plan, 1)) or "_None._",
        "\n## Risks\n",
        _bullets(o.risks),
    ]
    return "\n".join(out)


DEVOPS = register(
    AgentDefinition(
        key="devops",
        name="DevOps Agent",
        description="Proposes CI/CD stages, container and pipeline configuration, a release checklist and a rollback plan. It applies nothing.",
        allowed_roles=frozenset({"devops_engineer", "developer", "architect"}),
        artifact_type="devops_plan",
        default_title="Delivery and operations plan",
        input_types=("architecture", "design", "release_plan", "security_report"),
        system_prompt=(
            "You are a DevOps engineer. Propose a delivery pipeline, configuration files, a release "
            "checklist and a rollback plan that fit the supplied architecture. Never include real "
            "secrets, keys or hostnames; use clearly named placeholders. State assumptions about "
            "the hosting environment. " + _RULES
        ),
        prompt_version="devops-1",
        output_model=DevOpsOutput,
        render=render_devops,
    )
)


# ---- 9. Monitoring and Engineering Intelligence --------------------------------------------------
class HealthFinding(BaseModel):
    area: str = Field(max_length=100)
    observation: str = Short
    evidence: str = Field(max_length=1000)  # the metric values it is based on
    suggestion: str = Short


class MonitoringOutput(BaseModel):
    summary: str = Short
    health: str = Field(pattern="^(green|amber|red|unknown)$")
    findings: list[HealthFinding] = Field(max_length=20)
    bottlenecks: list[str] = Field(max_length=10)
    recommended_actions: list[str] = Field(max_length=10)
    data_limits: list[str] = Field(max_length=10)


def render_monitoring(o: BaseModel) -> str:
    assert isinstance(o, MonitoringOutput)
    out = [f"# Project health analysis\n\n**Overall: {o.health}.** {o.summary}\n", "## Findings\n"]
    for f in o.findings:
        out.append(
            f"- **{f.area}**: {f.observation}\n  - Evidence: {f.evidence}\n  - Suggestion: {f.suggestion}"
        )
    out += [
        "\n## Bottlenecks\n",
        _bullets(o.bottlenecks),
        "\n## Recommended actions\n",
        _bullets(o.recommended_actions),
        "\n## Limits of the data\n",
        _bullets(o.data_limits),
    ]
    return "\n".join(out)


def _metrics_context(ctx: AuthContext, project_id: uuid.UUID) -> str:
    from app.services import engineering  # local import: engineering imports the agent runner stats

    m = engineering.metrics(ctx, project_id)
    return json.dumps(m.model_dump(mode="json"), indent=1)


MONITORING = register(
    AgentDefinition(
        key="monitoring",
        name="Monitoring and Engineering Intelligence Agent",
        description="Reads the project's computed delivery metrics and explains health, bottlenecks and risks. It interprets numbers the platform calculated; it does not invent data.",
        allowed_roles=frozenset({"architect", "devops_engineer", "business_analyst"}),
        artifact_type="health_report",
        default_title="Project health analysis",
        input_types=("release_plan", "risk_register"),
        system_prompt=(
            "You are an engineering analyst. You receive a metrics snapshot that the platform "
            "computed from the project's own records. Explain what it shows: overall health, "
            "bottlenecks and risks, each finding citing the actual metric values. Where the "
            "snapshot has too little data for a conclusion (small counts, missing fields), say so in "
            "`data_limits` and use health `unknown` rather than guessing. " + _RULES
        ),
        prompt_version="monitoring-1",
        output_model=MonitoringOutput,
        render=render_monitoring,
        context=_metrics_context,
    )
)

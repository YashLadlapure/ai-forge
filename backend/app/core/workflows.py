"""Methodology templates: SDLC stages with exit criteria, board columns and sprint support.

Templates are code, not data (same reasoning as ADR-008): they change with releases, not at
runtime. A project copies its template into `workflow_stages` when it is created, so later edits
to a template never change an existing project.
"""

from dataclasses import dataclass, field

ARTIFACT_TYPES = (
    "vision",
    "prd",
    "srs",
    "architecture",
    "design",
    "test_plan",
    "test_report",
    "risk_register",
    "release_plan",
    "retrospective",
    "code_proposal",
    "security_report",
    "documentation",
    "devops_plan",
    "health_report",
    "other",
)

REQUIREMENT_STATUSES = ("proposed", "approved", "implemented", "rejected")


@dataclass(frozen=True)
class StageTemplate:
    key: str
    name: str
    owner_roles: tuple[str, ...]
    artifact_types: tuple[str, ...] = ()  # must exist before the stage can be completed
    approval_required: bool = False  # those artifacts must also be approved


@dataclass(frozen=True)
class Column:
    key: str
    name: str


@dataclass(frozen=True)
class MethodologyTemplate:
    key: str
    stages: tuple[StageTemplate, ...]
    columns: tuple[Column, ...]
    uses_sprints: bool
    final_column: str = "done"
    extra: dict[str, str] = field(default_factory=dict)


_BASIC = (
    Column("todo", "To do"),
    Column("in_progress", "In progress"),
    Column("in_review", "In review"),
    Column("done", "Done"),
)
_BLOCKABLE = (
    Column("todo", "To do"),
    Column("in_progress", "In progress"),
    Column("blocked", "Blocked"),
    Column("done", "Done"),
)
_VMODEL = (
    Column("todo", "To do"),
    Column("in_dev", "In development"),
    Column("in_verification", "In verification"),
    Column("verified", "Verified"),
    Column("done", "Done"),
)

TEMPLATES: dict[str, MethodologyTemplate] = {
    "agile_scrum": MethodologyTemplate(
        "agile_scrum",
        (
            StageTemplate(
                "discovery", "Discovery", ("business_analyst", "project_manager"), ("prd",), True
            ),
            StageTemplate(
                "planning", "Release planning", ("project_manager", "architect"), ("architecture",)
            ),
            StageTemplate("sprints", "Sprint delivery", ("developer", "designer")),
            StageTemplate(
                "hardening",
                "Testing and hardening",
                ("qa_engineer", "security_engineer"),
                ("test_report",),
            ),
            StageTemplate(
                "release",
                "Release",
                ("devops_engineer", "project_manager"),
                ("release_plan",),
                True,
            ),
        ),
        _BASIC,
        True,
    ),
    "waterfall": MethodologyTemplate(
        "waterfall",
        (
            StageTemplate("requirements", "Requirements", ("business_analyst",), ("srs",), True),
            StageTemplate(
                "design", "Design", ("architect", "designer"), ("architecture", "design"), True
            ),
            StageTemplate("implementation", "Implementation", ("developer",)),
            StageTemplate("verification", "Verification", ("qa_engineer",), ("test_report",), True),
            StageTemplate(
                "deployment", "Deployment", ("devops_engineer",), ("release_plan",), True
            ),
            StageTemplate("maintenance", "Maintenance", ("developer", "devops_engineer")),
        ),
        _BLOCKABLE,
        False,
    ),
    "iterative": MethodologyTemplate(
        "iterative",
        (
            StageTemplate(
                "inception", "Inception", ("business_analyst", "project_manager"), ("vision",)
            ),
            StageTemplate("elaboration", "Elaboration", ("architect",), ("architecture",), True),
            StageTemplate("construction", "Construction", ("developer", "qa_engineer")),
            StageTemplate(
                "transition",
                "Transition",
                ("devops_engineer", "project_manager"),
                ("release_plan",),
            ),
        ),
        _BASIC,
        True,
    ),
    "incremental": MethodologyTemplate(
        "incremental",
        (
            StageTemplate("requirements", "Requirements", ("business_analyst",), ("srs",), True),
            StageTemplate(
                "increment_plan",
                "Increment planning",
                ("project_manager", "architect"),
                ("architecture",),
            ),
            StageTemplate("increment_build", "Increment build", ("developer",)),
            StageTemplate(
                "integration", "Integration and test", ("qa_engineer",), ("test_report",)
            ),
            StageTemplate("delivery", "Delivery", ("devops_engineer",), ("release_plan",)),
        ),
        _BASIC,
        True,
    ),
    "v_model": MethodologyTemplate(
        "v_model",
        (
            StageTemplate("requirements", "Requirements", ("business_analyst",), ("srs",), True),
            StageTemplate(
                "system_design",
                "System design",
                ("architect",),
                ("architecture", "test_plan"),
                True,
            ),
            StageTemplate(
                "detailed_design", "Detailed design", ("architect", "designer"), ("design",), True
            ),
            StageTemplate("implementation", "Implementation", ("developer",)),
            StageTemplate(
                "verification",
                "Verification and validation",
                ("qa_engineer",),
                ("test_report",),
                True,
            ),
            StageTemplate(
                "acceptance",
                "Acceptance",
                ("project_manager", "business_analyst"),
                ("release_plan",),
                True,
            ),
        ),
        _VMODEL,
        False,
        "verified",
    ),
    "spiral": MethodologyTemplate(
        "spiral",
        (
            StageTemplate(
                "objectives", "Objectives", ("project_manager", "business_analyst"), ("vision",)
            ),
            StageTemplate(
                "risk_analysis",
                "Risk analysis",
                ("architect", "security_engineer"),
                ("risk_register",),
                True,
            ),
            StageTemplate("engineering", "Engineering", ("developer", "qa_engineer")),
            StageTemplate("evaluation", "Evaluation", ("project_manager",), ("retrospective",)),
        ),
        _BLOCKABLE,
        False,
    ),
    "hybrid": MethodologyTemplate(
        "hybrid",
        (
            StageTemplate(
                "initiation", "Initiation", ("project_manager", "business_analyst"), ("prd",), True
            ),
            StageTemplate(
                "planning", "Planning", ("architect", "project_manager"), ("architecture",), True
            ),
            StageTemplate(
                "delivery", "Iterative delivery", ("developer", "designer", "qa_engineer")
            ),
            StageTemplate(
                "release",
                "Release",
                ("devops_engineer", "project_manager"),
                ("release_plan",),
                True,
            ),
        ),
        _BASIC,
        True,
    ),
}


def template_for(methodology: str) -> MethodologyTemplate:
    return TEMPLATES[methodology]

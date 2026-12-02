"""Agent registry: every agent is a definition (who may run it, what it reads, what it must return)."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.core.deps import AuthContext


@dataclass(frozen=True)
class AgentDefinition:
    key: str
    name: str
    description: str
    # Roles that may run this agent. Project managers may always run every agent.
    allowed_roles: frozenset[str]
    artifact_type: str  # the kind of artifact its output becomes
    default_title: str
    input_types: tuple[str, ...]  # artifact types that make useful input (a hint, not a limit)
    system_prompt: str
    prompt_version: str
    output_model: type[BaseModel]
    render: Callable[[BaseModel], str]
    # Optional facts computed by the platform from the project's own data, added to the prompt.
    context: Callable[[AuthContext, uuid.UUID], str] | None = None


_REGISTRY: dict[str, AgentDefinition] = {}


def register(agent: AgentDefinition) -> AgentDefinition:
    _REGISTRY[agent.key] = agent
    return agent


def all_agents() -> list[AgentDefinition]:
    from app.agents import definitions, engineering  # noqa: F401  (importing registers the agents)

    return list(_REGISTRY.values())


def get_agent(key: str) -> AgentDefinition | None:
    all_agents()
    return _REGISTRY.get(key)

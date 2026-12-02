"""Central model router: picks models, retries transient failures, falls back, records every call."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import AgentRun, ModelCall, ModelConfig
from app.orchestration.providers import GenerateRequest, GenerateResult, LLMProvider, ProviderError


class RoutingError(Exception):
    """No model produced a usable result. The message is safe to show to users."""


@dataclass
class Routed[T]:
    value: T
    result: GenerateResult
    model: ModelConfig
    latency_ms: int


class ModelRouter:
    def __init__(
        self,
        providers: dict[str, LLMProvider],
        settings: Settings,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.providers = providers
        self.settings = settings
        self._sleep = sleep

    def candidates(
        self, models: list[ModelConfig], preferred: ModelConfig | None
    ) -> list[ModelConfig]:
        """Preferred (or default) model first, then the other enabled models as the fallback chain."""
        usable = [m for m in models if m.enabled and m.provider in self.providers]
        usable.sort(key=lambda m: (not m.is_default, m.label))
        if preferred is not None and preferred in usable:
            usable.remove(preferred)
            usable.insert(0, preferred)
        return usable

    def _record(
        self,
        s: Session,
        run: AgentRun,
        m: ModelConfig,
        status: str,
        started: float,
        result: GenerateResult | None = None,
        error: str | None = None,
    ) -> int:
        latency = round((time.perf_counter() - started) * 1000)
        s.add(
            ModelCall(
                organization_id=run.organization_id,
                run_id=run.id,
                provider=m.provider,
                model=m.model,
                status=status,
                error=error,
                tokens_in=result.tokens_in if result else None,
                tokens_out=result.tokens_out if result else None,
                latency_ms=latency,
            )
        )
        s.commit()
        return latency

    def generate[T](
        self,
        s: Session,
        run: AgentRun,
        candidates: list[ModelConfig],
        system: str,
        user: str,
        schema: dict[str, Any],
        parse: Callable[[str], T],
        max_tokens: int = 4096,
    ) -> Routed[T]:
        if not candidates:
            raise RoutingError(
                "No enabled model is available. Ask an admin to register one in Settings."
            )
        failures: list[str] = []
        for m in candidates:
            provider = self.providers[m.provider]
            prompt = user
            invalid_retry_used = False
            attempt = 0
            while attempt < self.settings.ai_max_attempts:
                attempt += 1
                started = time.perf_counter()
                try:
                    result = provider.generate(
                        GenerateRequest(m.model, system, prompt, schema, m.temperature, max_tokens)
                    )
                except ProviderError as exc:
                    self._record(s, run, m, "error", started, error=str(exc))
                    failures.append(f"{m.label}: {exc}")
                    if exc.transient and attempt < self.settings.ai_max_attempts:
                        self._sleep(self.settings.ai_backoff_seconds * 2 ** (attempt - 1))
                        continue
                    break  # fall back to the next model
                try:
                    value = parse(result.text)
                except (ValueError, ValidationError) as exc:
                    detail = _short(exc)
                    self._record(s, run, m, "invalid_output", started, result, detail)
                    if invalid_retry_used:
                        # Never fabricate or repair silently: after one corrective retry, stop.
                        raise RoutingError(
                            f"{m.label} did not return output matching the required format: {detail}"
                        ) from None
                    invalid_retry_used = True
                    attempt -= 1  # a corrective retry does not use up a transient-failure attempt
                    prompt = (
                        f"{user}\n\nYour previous reply was rejected: {detail}\n"
                        "Reply again with only JSON that matches the schema exactly."
                    )
                    continue
                latency = self._record(s, run, m, "ok", started, result)
                return Routed(value, result, m, latency)
        raise RoutingError("; ".join(failures) or "No model could be reached")


def _short(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    return text[:400]

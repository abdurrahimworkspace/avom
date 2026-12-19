"""Deterministic Hybrid Model Router for AVOM Core."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .providers import ModelProvider, ModelRequest, ModelResponse


class TaskComplexity(str, Enum):
    LIGHT = "light"
    COMPLEX = "complex"


@dataclass(frozen=True)
class RoutingContext:
    taints: frozenset[str] = frozenset()
    complexity: TaskComplexity = TaskComplexity.LIGHT
    online: bool = True
    cloud_enabled: bool = True
    preferred: str | None = None


@dataclass(frozen=True)
class RoutingDecision:
    target: str  # "local" | "cloud"
    provider_name: str
    model: str
    reason: str
    cloud_blocked: bool


class HybridModelRouter:
    """
    Deterministic privacy-preserving model router.

    Invariants:
    - Any session carrying `secret` taint is unconditionally routed to local inference.
    - Offline or cloud-disabled sessions always fall back cleanly to local inference.
    - Clean complex tasks route to cloud only when online, cloud_enabled, and configured.
    """

    def __init__(
        self,
        local_provider: ModelProvider,
        cloud_provider: ModelProvider | None = None,
    ) -> None:
        if not local_provider.is_local:
            raise ValueError("local_provider must have is_local=True")
        if cloud_provider is not None and cloud_provider.is_local:
            raise ValueError("cloud_provider must have is_local=False")
        self.local_provider = local_provider
        self.cloud_provider = cloud_provider

    def decide(self, ctx: RoutingContext) -> RoutingDecision:
        norm_taints = {t.strip().lower() for t in ctx.taints}

        if "secret" in norm_taints:
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="SECRET-tainted session must stay local; cloud inference blocked.",
                cloud_blocked=True,
            )

        if not ctx.cloud_enabled:
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="Cloud inference disabled by policy; routed locally.",
                cloud_blocked=True,
            )

        if not ctx.online:
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="Device is offline; falling back to local inference.",
                cloud_blocked=False,
            )

        if self.cloud_provider is None:
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="No cloud provider configured; using local inference.",
                cloud_blocked=False,
            )

        if ctx.preferred == "local":
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="Local provider explicitly preferred.",
                cloud_blocked=False,
            )

        if ctx.complexity == TaskComplexity.LIGHT and ctx.preferred != "cloud":
            return RoutingDecision(
                target="local",
                provider_name=self.local_provider.name,
                model=self.local_provider.model,
                reason="Light task routed locally to save latency and cloud cost.",
                cloud_blocked=False,
            )

        return RoutingDecision(
            target="cloud",
            provider_name=self.cloud_provider.name,
            model=self.cloud_provider.model,
            reason="Clean complex/cloud-preferred task routed to cloud provider.",
            cloud_blocked=False,
        )

    def dispatch(
        self, ctx: RoutingContext, req: ModelRequest
    ) -> tuple[RoutingDecision, ModelResponse]:
        decision = self.decide(ctx)
        provider = (
            self.cloud_provider
            if decision.target == "cloud" and self.cloud_provider is not None
            else self.local_provider
        )
        response = provider.generate(req)
        return decision, response

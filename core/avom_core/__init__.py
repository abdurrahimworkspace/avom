"""AVOM Core v0.1 — Model-neutral AI orchestrator, taint quarantine, and anti-lag lifecycle."""

from .lifecycle import (
    CgroupV2Controller,
    LifecycleDaemon,
    LifecycleEvent,
    LifecyclePolicy,
    MemStats,
    detect_heavy_processes,
    read_mem_stats,
    read_process_rss_kb,
)
from .providers import (
    CloudApiProvider,
    ModelMessage,
    ModelProvider,
    ModelRequest,
    ModelResponse,
    OllamaLocalProvider,
    SimulatedProvider,
)
from .quarantine import DualLlmOrchestrator, QuarantinedExtraction, detect_injection_signals
from .router import HybridModelRouter, RoutingContext, RoutingDecision, TaskComplexity
from .taint import SessionContext, TaintEvent

__all__ = [
    "CgroupV2Controller",
    "CloudApiProvider",
    "DualLlmOrchestrator",
    "HybridModelRouter",
    "LifecycleDaemon",
    "LifecycleEvent",
    "LifecyclePolicy",
    "MemStats",
    "ModelMessage",
    "ModelProvider",
    "ModelRequest",
    "ModelResponse",
    "OllamaLocalProvider",
    "QuarantinedExtraction",
    "RoutingContext",
    "RoutingDecision",
    "SessionContext",
    "SimulatedProvider",
    "TaintEvent",
    "TaskComplexity",
    "detect_heavy_processes",
    "detect_injection_signals",
    "read_mem_stats",
    "read_process_rss_kb",
]

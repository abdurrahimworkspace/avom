"""Monotonic session taint tracking for AVOM Core."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class TaintEvent:
    timestamp_ms: int
    label: str
    source: str
    reason: str


@dataclass
class SessionContext:
    """
    Monotonic taint tracker for an AI session.

    Once a session ingests SECRET or UNTRUSTED data, the corresponding taint
    sticks permanently for the lifetime of the session (no untaint/reset API).
    """

    session_id: str
    _taints: set[str] = field(default_factory=set)
    events: list[TaintEvent] = field(default_factory=list)

    def _add(self, label: str, source: str, reason: str) -> None:
        norm = label.strip().lower()
        if norm not in ("secret", "untrusted"):
            raise ValueError(f"Unsupported taint label: {label}")
        self._taints.add(norm)
        self.events.append(
            TaintEvent(
                timestamp_ms=int(time.time() * 1000),
                label=norm,
                source=source,
                reason=reason,
            )
        )

    def mark_secret(self, source: str, reason: str = "Sensitive data accessed") -> None:
        self._add("secret", source, reason)

    def mark_untrusted(
        self, source: str, reason: str = "Untrusted external content ingested"
    ) -> None:
        self._add("untrusted", source, reason)

    def taints(self) -> frozenset[str]:
        return frozenset(self._taints)

    def has_secret(self) -> bool:
        return "secret" in self._taints

    def has_untrusted(self) -> bool:
        return "untrusted" in self._taints

    def guard_taint_flags(self) -> list[str]:
        flags: list[str] = []
        for t in sorted(self._taints):
            flags.extend(["--taint", t])
        return flags

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "taints": sorted(self._taints),
            "events": [
                {
                    "timestamp_ms": e.timestamp_ms,
                    "label": e.label,
                    "source": e.source,
                    "reason": e.reason,
                }
                for e in self.events
            ],
        }

"""Anti-Lag Dynamic AI Lifecycle Daemon (cgroups v2 + memory/PSI watchdog)."""

from __future__ import annotations

import os
import signal
import time
from dataclasses import dataclass, field
from pathlib import Path

from .providers import ModelProvider


@dataclass(frozen=True)
class MemStats:
    mem_total_kb: int
    mem_available_kb: int
    mem_used_pct: float
    psi_some_avg10: float
    psi_full_avg10: float


@dataclass(frozen=True)
class LifecyclePolicy:
    mem_pressure_pct: float = 85.0
    psi_some_threshold: float = 10.0
    heavy_process_names: tuple[str, ...] = ("blender", "resolve", "avom-heavy-sim")
    idle_timeout_secs: float = 300.0


@dataclass(frozen=True)
class LifecycleEvent:
    timestamp_ms: int
    from_state: str
    to_state: str
    reason: str
    reclaimed_kb: int
    reaction_ms: float
    mode: str


def read_mem_stats(proc_root: str | Path = "/proc") -> MemStats:
    root = Path(proc_root)
    meminfo_path = root / "meminfo"
    total_kb = 0
    avail_kb = 0
    free_kb = 0

    if meminfo_path.exists():
        for line in meminfo_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split()
            if len(parts) < 2:
                continue
            key = parts[0].rstrip(":")
            if key == "MemTotal":
                total_kb = int(parts[1])
            elif key == "MemAvailable":
                avail_kb = int(parts[1])
            elif key == "MemFree":
                free_kb = int(parts[1])

    if avail_kb == 0 and free_kb > 0:
        avail_kb = free_kb

    used_pct = ((total_kb - avail_kb) / total_kb * 100.0) if total_kb > 0 else 0.0

    psi_some = 0.0
    psi_full = 0.0
    psi_path = root / "pressure" / "memory"
    if psi_path.exists():
        for line in psi_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            for tok in line.split():
                if tok.startswith("avg10="):
                    val = float(tok.split("=", 1)[1])
                    if line.startswith("some "):
                        psi_some = val
                    elif line.startswith("full "):
                        psi_full = val

    return MemStats(
        mem_total_kb=total_kb,
        mem_available_kb=avail_kb,
        mem_used_pct=round(used_pct, 2),
        psi_some_avg10=psi_some,
        psi_full_avg10=psi_full,
    )


def read_process_rss_kb(pid: int | None, proc_root: str | Path = "/proc") -> int:
    if pid is None or pid <= 0:
        return 0
    status_path = Path(proc_root) / str(pid) / "status"
    if not status_path.exists():
        return 0
    try:
        for line in status_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2:
                    return int(parts[1])
    except OSError:
        return 0
    return 0


def detect_heavy_processes(
    heavy_names: tuple[str, ...],
    proc_root: str | Path = "/proc",
    exclude_pids: set[int] | None = None,
) -> list[tuple[int, str]]:
    root = Path(proc_root)
    if not root.exists():
        return []

    needles = [n.strip().lower() for n in heavy_names if n.strip()]
    excluded = set(exclude_pids or ())
    excluded.add(os.getpid())
    matches: list[tuple[int, str]] = []

    try:
        entries = list(root.iterdir())
    except OSError:
        return []

    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid in excluded:
            continue
        comm = ""
        cmdline = ""
        try:
            comm_p = entry / "comm"
            if comm_p.exists():
                comm = comm_p.read_text(encoding="utf-8", errors="ignore").strip()
            cmd_p = entry / "cmdline"
            if cmd_p.exists():
                cmdline = cmd_p.read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
        except OSError:
            continue

        haystack = f"{comm} {cmdline}".lower()
        for needle in needles:
            if needle in haystack:
                matches.append((pid, comm or needle))
                break

    return matches


class CgroupV2Controller:
    """Interfaces with Linux cgroups v2 when writable (native VM or delegated slice)."""

    def __init__(
        self,
        cgroup_path: str | Path | None = None,
        root_path: str | Path = "/sys/fs/cgroup",
    ) -> None:
        self.root_path = Path(root_path)
        self.cgroup_path = Path(cgroup_path) if cgroup_path else None

    def probe(self) -> dict:
        ctrl_file = self.root_path / "cgroup.controllers"
        available = ctrl_file.exists()
        controllers: list[str] = []
        if available:
            try:
                controllers = ctrl_file.read_text(encoding="utf-8", errors="ignore").split()
            except OSError:
                controllers = []
        writable = bool(
            self.cgroup_path
            and self.cgroup_path != self.root_path
            and (self.cgroup_path / "cgroup.procs").exists()
            and os.access(self.cgroup_path, os.W_OK)
        )
        return {
            "cgroup2_available": available,
            "controllers": controllers,
            "target_path": str(self.cgroup_path) if self.cgroup_path else None,
            "target_writable": writable,
        }

    def apply_memory_cap(self, high_mb: int, max_mb: int) -> bool:
        if not self.cgroup_path or not os.access(self.cgroup_path, os.W_OK):
            return False
        try:
            (self.cgroup_path / "memory.high").write_text(
                str(high_mb * 1024 * 1024), encoding="utf-8"
            )
            (self.cgroup_path / "memory.max").write_text(
                str(max_mb * 1024 * 1024), encoding="utf-8"
            )
            return True
        except OSError:
            return False

    def set_freeze(self, frozen: bool) -> bool:
        if not self.cgroup_path or self.cgroup_path == self.root_path:
            return False
        freeze_file = self.cgroup_path / "cgroup.freeze"
        if not freeze_file.exists() or not os.access(freeze_file, os.W_OK):
            return False
        try:
            freeze_file.write_text("1" if frozen else "0", encoding="utf-8")
            return True
        except OSError:
            return False


class LifecycleDaemon:
    """Monitors memory/PSI/heavy workloads and auto-unloads local AI workers."""

    def __init__(
        self,
        policy: LifecyclePolicy | None = None,
        cgroup: CgroupV2Controller | None = None,
        ollama_provider: ModelProvider | None = None,
    ) -> None:
        self.policy = policy or LifecyclePolicy()
        self.cgroup = cgroup or CgroupV2Controller()
        self.ollama_provider = ollama_provider
        self.state = "IDLE"
        self.worker_pid: int | None = None
        self.last_active_ts: float = time.monotonic()
        self.history: list[LifecycleEvent] = []

    def register_worker(self, pid: int | None, now: float | None = None) -> None:
        self.worker_pid = pid
        self.state = "ACTIVE"
        self.last_active_ts = time.monotonic() if now is None else now

    def _terminate_worker(self, pid: int) -> None:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return

        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            try:
                waited, _ = os.waitpid(pid, os.WNOHANG)
                if waited == pid:
                    return
            except ChildProcessError:
                pass
            except OSError:
                return
            try:
                os.kill(pid, 0)
            except OSError:
                return
            time.sleep(0.02)

        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except OSError:
            pass

    def evaluate_once(
        self,
        proc_root: str | Path = "/proc",
        now: float | None = None,
    ) -> LifecycleEvent | None:
        if self.state != "ACTIVE":
            return None

        cur_now = time.monotonic() if now is None else now
        mem = read_mem_stats(proc_root)
        exclude = {self.worker_pid} if self.worker_pid else set()
        heavy = detect_heavy_processes(
            self.policy.heavy_process_names,
            proc_root=proc_root,
            exclude_pids=exclude,
        )

        trigger_reason: str | None = None
        if heavy:
            names = ",".join(name for _, name in heavy[:3])
            trigger_reason = f"heavy_process_detected:{names}"
        elif mem.mem_used_pct >= self.policy.mem_pressure_pct:
            trigger_reason = f"mem_pressure:{mem.mem_used_pct:.1f}%"
        elif mem.psi_some_avg10 >= self.policy.psi_some_threshold:
            trigger_reason = f"psi_memory:{mem.psi_some_avg10:.2f}"
        elif (cur_now - self.last_active_ts) >= self.policy.idle_timeout_secs:
            trigger_reason = "idle_timeout"

        if trigger_reason is None:
            return None

        t0 = time.monotonic()
        rss_before = read_process_rss_kb(self.worker_pid, proc_root=proc_root)

        if self.ollama_provider is not None:
            self.ollama_provider.unload()

        used_cgroup = self.cgroup.set_freeze(True)
        if used_cgroup:
            mode = "cgroups_v2_freeze"
            next_state = "FROZEN"
            rss_after = read_process_rss_kb(self.worker_pid, proc_root=proc_root)
        else:
            mode = "userspace_unload"
            next_state = "UNLOADED"
            if self.worker_pid is not None:
                self._terminate_worker(self.worker_pid)
            rss_after = read_process_rss_kb(self.worker_pid, proc_root=proc_root)

        reclaimed_kb = max(0, rss_before - rss_after)
        reaction_ms = round((time.monotonic() - t0) * 1000.0, 2)
        event = LifecycleEvent(
            timestamp_ms=int(time.time() * 1000),
            from_state=self.state,
            to_state=next_state,
            reason=trigger_reason,
            reclaimed_kb=reclaimed_kb,
            reaction_ms=reaction_ms,
            mode=mode,
        )
        self.state = next_state
        self.history.append(event)
        return event

"""CLI entrypoint for AVOM Core (`python -m avom_core`)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

from .lifecycle import (
    CgroupV2Controller,
    LifecycleDaemon,
    LifecyclePolicy,
    read_mem_stats,
    read_process_rss_kb,
)
from .providers import SimulatedProvider
from .router import HybridModelRouter, RoutingContext, TaskComplexity


def cmd_status() -> int:
    mem = read_mem_stats()
    cg = CgroupV2Controller().probe()
    out = {
        "mem_total_kb": mem.mem_total_kb,
        "mem_available_kb": mem.mem_available_kb,
        "mem_used_pct": mem.mem_used_pct,
        "psi_some_avg10": mem.psi_some_avg10,
        "psi_full_avg10": mem.psi_full_avg10,
        "cgroup2_available": cg["cgroup2_available"],
        "cgroup_controllers": cg["controllers"],
    }
    print(json.dumps(out, indent=2))
    return 0


def cmd_route(args: argparse.Namespace) -> int:
    local = SimulatedProvider("ollama-local", is_local=True, model="qwen2.5:1.5b")
    cloud = SimulatedProvider("cloud-api", is_local=False, model="frontier-pro")
    router = HybridModelRouter(local, cloud)
    ctx = RoutingContext(
        taints=frozenset(args.taint or []),
        complexity=TaskComplexity(args.complexity),
        online=not args.offline,
        cloud_enabled=not args.no_cloud,
        preferred=args.preferred,
    )
    dec = router.decide(ctx)
    print(
        json.dumps(
            {
                "target": dec.target,
                "provider": dec.provider_name,
                "model": dec.model,
                "cloud_blocked": dec.cloud_blocked,
                "reason": dec.reason,
            },
            indent=2,
        )
    )
    return 0


def cmd_watchdog_demo(args: argparse.Namespace) -> int:
    alloc_mb = args.alloc_mb
    worker = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                f"import sys, time; "
                f"buf = bytearray({alloc_mb} * 1024 * 1024); "
                f"buf[0::4096] = b'A' * len(buf[0::4096]); "
                f"print('READY', flush=True); "
                f"time.sleep(30)"
            ),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    heavy = None
    try:
        assert worker.stdout is not None
        ready = worker.stdout.readline().strip()
        if ready != "READY":
            raise RuntimeError(f"Worker failed to start: {ready}")

        rss_before = read_process_rss_kb(worker.pid)
        local_provider = SimulatedProvider("ollama-local", is_local=True, model="qwen2.5:1.5b")
        daemon = LifecycleDaemon(
            policy=LifecyclePolicy(heavy_process_names=("avom-heavy-sim",)),
            ollama_provider=local_provider,
        )
        daemon.register_worker(worker.pid)

        # Spawn simulated heavy workload (e.g. game/renderer tag)
        heavy = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(10)", "--avom-tag=avom-heavy-sim"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.05)

        ev = daemon.evaluate_once()
        if ev is None:
            raise RuntimeError("LifecycleDaemon did not trigger on heavy workload")

        rss_after = read_process_rss_kb(worker.pid)
        result = {
            "worker_pid": worker.pid,
            "rss_before_kb": rss_before,
            "rss_after_kb": rss_after,
            "reclaimed_kb": ev.reclaimed_kb,
            "reaction_ms": ev.reaction_ms,
            "mode": ev.mode,
            "reason": ev.reason,
            "state": daemon.state,
            "provider_unloaded_calls": local_provider.unloaded_count,
        }
        print(json.dumps(result, indent=2))
        return 0 if (ev.reclaimed_kb > 0 and ev.reaction_ms < 5000.0) else 1
    finally:
        if heavy is not None:
            heavy.terminate()
            heavy.wait(timeout=3)
        if worker.poll() is None:
            worker.terminate()
            worker.wait(timeout=3)
        if worker.stdout:
            worker.stdout.close()
        if worker.stderr:
            worker.stderr.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="avom_core", description="AVOM Core v0.1 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Inspect host memory, PSI, and cgroups v2 status")

    p_route = sub.add_parser("route", help="Evaluate Hybrid Model Router decision")
    p_route.add_argument("--complexity", choices=["light", "complex"], default="light")
    p_route.add_argument("--taint", action="append", choices=["secret", "untrusted"])
    p_route.add_argument("--offline", action="store_true")
    p_route.add_argument("--no-cloud", action="store_true")
    p_route.add_argument("--preferred", choices=["local", "cloud"], default=None)

    p_demo = sub.add_parser("watchdog-demo", help="Run real anti-lag memory reclamation demo")
    p_demo.add_argument("--alloc-mb", type=int, default=64)

    args = parser.parse_args(argv)
    if args.cmd == "status":
        return cmd_status()
    if args.cmd == "route":
        return cmd_route(args)
    if args.cmd == "watchdog-demo":
        return cmd_watchdog_demo(args)
    return 2

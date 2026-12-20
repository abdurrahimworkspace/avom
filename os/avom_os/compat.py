"""Proton/Wine/DXVK and Creator application sandbox planner with Anti-Cheat & Anti-Lag rules (Fase 4B)."""

from __future__ import annotations

import os
import re
import shutil
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

SENSITIVE_ENV_EXACT = frozenset({
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "GITHUB_TOKEN",
    "SSH_AUTH_SOCK",
})
SENSITIVE_ENV_RE = re.compile(r"(?:^AWS_|SECRET|TOKEN|PASSWORD|API_KEY)", re.IGNORECASE)


class CompatPolicyError(PermissionError):
    """Raised when compat profiles or launch requests violate anti-cheat, sandbox, or taint bounds."""


@dataclass(frozen=True)
class AppCompatSpec:
    app_id: str
    category: str
    runner: str
    process_name: str
    network: str
    anti_cheat: str
    ai_automation_allowed: bool
    heavy_workload: bool
    vulkan_required: bool
    description: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class CompatProfilesConfig:
    isolated_prefix_root: str
    proton_env: dict[str, str]
    block_ai_on_online_anticheat: bool
    require_isolated_wineprefix: bool
    block_host_home_mount: bool
    trigger_core_antilag_on_launch: bool
    apps: dict[str, AppCompatSpec]


def load_compat_profiles(path: Path) -> CompatProfilesConfig:
    """Parse and fail-closed validate os/compat/app-profiles.toml."""
    if not path.is_file():
        raise CompatPolicyError(f"Missing compat app profiles TOML: {path}")

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    runtime = raw.get("runtime") or {}
    policy = raw.get("policy") or {}

    block_ac = bool(policy.get("block_ai_on_online_anticheat", False))
    req_iso = bool(policy.get("require_isolated_wineprefix", False))
    block_home = bool(policy.get("block_host_home_mount", False))
    trigger_antilag = bool(policy.get("trigger_core_antilag_on_launch", False))

    if not block_ac:
        raise CompatPolicyError("policy.block_ai_on_online_anticheat MUST be true (fail-closed).")
    if not req_iso:
        raise CompatPolicyError("policy.require_isolated_wineprefix MUST be true (fail-closed).")
    if not block_home:
        raise CompatPolicyError("policy.block_host_home_mount MUST be true (fail-closed).")

    apps_raw = raw.get("apps") or {}
    if not apps_raw:
        raise CompatPolicyError("No application profiles defined in app-profiles.toml.")

    apps: dict[str, AppCompatSpec] = {}
    for app_id, entry in apps_raw.items():
        anti_cheat = str(entry.get("anti_cheat", "none")).strip().lower()
        ai_allowed = bool(entry.get("ai_automation_allowed", False))
        if anti_cheat != "none" and ai_allowed:
            raise CompatPolicyError(
                f"App '{app_id}' has anti_cheat={anti_cheat!r}; ai_automation_allowed MUST be false."
            )
        apps[app_id] = AppCompatSpec(
            app_id=app_id,
            category=str(entry.get("category", "")),
            runner=str(entry.get("runner", "")),
            process_name=str(entry.get("process_name", app_id)),
            network=str(entry.get("network", "isolated")),
            anti_cheat=anti_cheat,
            ai_automation_allowed=ai_allowed,
            heavy_workload=bool(entry.get("heavy_workload", False)),
            vulkan_required=bool(entry.get("vulkan_required", False)),
            description=str(entry.get("description", "")),
        )

    proton_env = {str(k): str(v) for k, v in (runtime.get("proton_env") or {}).items()}
    return CompatProfilesConfig(
        isolated_prefix_root=str(runtime.get("isolated_prefix_root", "/var/lib/avom/compat/prefixes")),
        proton_env=proton_env,
        block_ai_on_online_anticheat=block_ac,
        require_isolated_wineprefix=req_iso,
        block_host_home_mount=block_home,
        trigger_core_antilag_on_launch=trigger_antilag,
        apps=apps,
    )


def probe_compat_runtime(vulkan_icd_dir: Path | None = None) -> dict:
    """Detect Wine/Proton/Vulkan/creator binaries and ICD files on current Linux host/VM."""
    tools = {
        name: shutil.which(name) is not None
        for name in ("wine", "wine64", "vulkaninfo", "steam", "flatpak", "kdenlive", "blender")
    }
    icd_dir = vulkan_icd_dir or Path("/usr/share/vulkan/icd.d")
    icds = sorted(p.name for p in icd_dir.glob("*.json")) if icd_dir.is_dir() else []
    return {
        "tools": tools,
        "vulkan_icd_count": len(icds),
        "vulkan_icds": icds,
    }


def _scrub_env(base_env: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    src = dict(os.environ if base_env is None else base_env)
    clean: dict[str, str] = {}
    scrubbed: list[str] = []
    for k, v in src.items():
        if k in SENSITIVE_ENV_EXACT or SENSITIVE_ENV_RE.search(k):
            scrubbed.append(k)
        else:
            clean[k] = v
    return clean, sorted(scrubbed)


class CompatSandboxPlanner:
    """Constructs fail-closed sandboxed execution plans and Anti-Lag policies for games & creators."""

    def __init__(self, config: CompatProfilesConfig, repo_root: Path | None = None) -> None:
        self.config = config
        self.repo_root = repo_root or Path(__file__).resolve().parents[2]

    def plan_launch(
        self,
        app_id: str,
        actor: str = "ai_agent",
        prefix_dir: Path | None = None,
        tainted: bool = False,
        base_env: dict[str, str] | None = None,
    ) -> dict:
        if app_id not in self.config.apps:
            raise CompatPolicyError(f"Unknown app profile: {app_id!r}.")
        if actor not in ("ai_agent", "human"):
            raise CompatPolicyError(f"Invalid actor: {actor!r}.")

        app = self.config.apps[app_id]

        if actor == "ai_agent" and (app.anti_cheat != "none" or not app.ai_automation_allowed):
            raise CompatPolicyError(
                f"AI automation blocked for '{app_id}': anti_cheat={app.anti_cheat!r} forbids AI control."
            )

        if app.runner == "windows_kernel_anticheat":
            return {
                "app_id": app.app_id,
                "supported_on_linux": False,
                "ai_blocked": True,
                "reason": (
                    f"{app.app_id} uses {app.anti_cheat} ring-0 kernel anti-cheat and cannot run natively on Linux."
                ),
            }

        allow_net = app.network != "isolated"
        if tainted and allow_net:
            raise CompatPolicyError(
                f"Networked app '{app_id}' ({app.network}) is denied during tainted AI session."
            )

        clean_env, scrubbed_keys = _scrub_env(base_env)
        eff_prefix = str(prefix_dir or Path(self.config.isolated_prefix_root) / app.app_id)
        if app.runner in ("proton", "wine"):
            clean_env.update(self.config.proton_env)
            clean_env["WINEPREFIX"] = eff_prefix
            clean_env["AVOM_ISOLATE_Z_DRIVE"] = "1"
        clean_env["HOME"] = f"{eff_prefix}/sandbox-home"

        return {
            "app_id": app.app_id,
            "supported_on_linux": True,
            "actor": actor,
            "runner": app.runner,
            "category": app.category,
            "process_name": app.process_name,
            "guard_level": "L2",
            "allow_net": allow_net,
            "isolated_wineprefix": eff_prefix,
            "isolate_z_drive": app.runner in ("proton", "wine"),
            "host_home_blocked": self.config.block_host_home_mount,
            "scrubbed_env_keys": scrubbed_keys,
            "env_overrides": {k: clean_env[k] for k in sorted(clean_env) if k in (*self.config.proton_env, "WINEPREFIX", "AVOM_ISOLATE_Z_DRIVE", "HOME")},
            "trigger_core_antilag": app.heavy_workload and self.config.trigger_core_antilag_on_launch,
        }

    def prepare_antilag_policy(self, app_id: str) -> dict:
        """Build an AVOM Core LifecyclePolicy that includes the target game/creator process."""
        if app_id not in self.config.apps:
            raise CompatPolicyError(f"Unknown app profile: {app_id!r}.")
        app = self.config.apps[app_id]

        core_dir = str(self.repo_root / "core")
        if (self.repo_root / "core").is_dir() and core_dir not in sys.path:
            sys.path.insert(0, core_dir)

        from avom_core.lifecycle import LifecyclePolicy

        base = LifecyclePolicy()
        names = list(base.heavy_process_names)
        if app.process_name not in names:
            names.append(app.process_name)
        policy = LifecyclePolicy(
            mem_pressure_pct=base.mem_pressure_pct,
            psi_some_threshold=base.psi_some_threshold,
            heavy_process_names=tuple(names),
            idle_timeout_secs=base.idle_timeout_secs,
        )
        return {
            "app_id": app.app_id,
            "heavy_workload": app.heavy_workload,
            "trigger_core_antilag_on_launch": self.config.trigger_core_antilag_on_launch,
            "heavy_process_registered": app.process_name in policy.heavy_process_names,
            "heavy_process_names": list(policy.heavy_process_names),
        }

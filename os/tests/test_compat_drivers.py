"""Unit tests for Phase 4B app/gaming compat, GPU drivers, and 10-vector Red-Team audit."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from avom_os.compat import (
    CompatPolicyError,
    CompatSandboxPlanner,
    load_compat_profiles,
    probe_compat_runtime,
)
from avom_os.drivers import (
    DriverProfileError,
    load_gpu_profiles,
    probe_gpu_and_drm,
)
from avom_os.redteam import run_full_redteam_audit

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestCompatSandboxPlanner(unittest.TestCase):
    def test_real_profiles_singleplayer_launch_and_antilag_handoff(self) -> None:
        cfg = load_compat_profiles(REPO_ROOT / "os" / "compat" / "app-profiles.toml")
        self.assertTrue(cfg.block_ai_on_online_anticheat)
        self.assertTrue(cfg.block_host_home_mount)

        planner = CompatSandboxPlanner(cfg, repo_root=REPO_ROOT)
        plan = planner.plan_launch(
            "hollow_knight_local",
            actor="ai_agent",
            base_env={
                "PATH": "/usr/bin",
                "ANTHROPIC_API_KEY": "sk-secret",
                "OPENAI_API_KEY": "sk-openai",
                "AWS_SECRET_ACCESS_KEY": "aws-secret",
            },
        )
        self.assertTrue(plan["supported_on_linux"])
        self.assertEqual(plan["guard_level"], "L2")
        self.assertFalse(plan["allow_net"])
        self.assertTrue(plan["isolate_z_drive"])
        self.assertTrue(plan["host_home_blocked"])
        self.assertTrue(plan["trigger_core_antilag"])
        self.assertIn("ANTHROPIC_API_KEY", plan["scrubbed_env_keys"])
        self.assertIn("OPENAI_API_KEY", plan["scrubbed_env_keys"])
        self.assertIn("AWS_SECRET_ACCESS_KEY", plan["scrubbed_env_keys"])

        antilag = planner.prepare_antilag_policy("hollow_knight_local")
        self.assertTrue(antilag["heavy_process_registered"])
        self.assertIn("hollow_knight", antilag["heavy_process_names"])

        rt = probe_compat_runtime()
        self.assertIn("tools", rt)

    def test_anticheat_blocks_ai_and_tainted_web_blocked_and_tamper_rejected(self) -> None:
        profiles_path = REPO_ROOT / "os" / "compat" / "app-profiles.toml"
        cfg = load_compat_profiles(profiles_path)
        planner = CompatSandboxPlanner(cfg, repo_root=REPO_ROOT)

        # AI agent blocked on kernel anti-cheat multiplayer game
        with self.assertRaises(CompatPolicyError):
            planner.plan_launch("valorant_anticheat", actor="ai_agent")

        # Human check returns honest unsupported-on-Linux report
        human_res = planner.plan_launch("valorant_anticheat", actor="human")
        self.assertFalse(human_res["supported_on_linux"])
        self.assertTrue(human_res["ai_blocked"])

        # Networked web creator sandbox blocked during tainted session
        with self.assertRaises(CompatPolicyError):
            planner.plan_launch("capcut_web_sandbox", actor="ai_agent", tainted=True)

        # Tampered app-profiles.toml allowing AI on anti-cheat or disabling block policy rejected fail-closed
        raw = profiles_path.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "app-profiles.toml"
            bad.write_text(
                raw.replace("block_ai_on_online_anticheat = true", "block_ai_on_online_anticheat = false"),
                encoding="utf-8",
            )
            with self.assertRaises(CompatPolicyError):
                load_compat_profiles(bad)

            bad.write_text(
                raw.replace('anti_cheat = "kernel_vanguard"\nai_automation_allowed = false', 'anti_cheat = "kernel_vanguard"\nai_automation_allowed = true'),
                encoding="utf-8",
            )
            with self.assertRaises(CompatPolicyError):
                load_compat_profiles(bad)


class TestGpuDriverProfiles(unittest.TestCase):
    def test_real_gpu_profiles_and_vendor_selection(self) -> None:
        profiles = load_gpu_profiles(REPO_ROOT / "os" / "drivers" / "gpu-profiles.toml")
        live = probe_gpu_and_drm(profiles)
        self.assertIn(live["active_profile"], profiles)

        expected = [
            (["0x1002"], "amd_radv", True),
            (["0x8086"], "intel_anv", True),
            (["0x10de"], "nvidia_open", True),
            (["0x15ad"], "virtualbox_vmsvga", False),
            (["0x1af4"], "virtio_virgl", True),
            ([], "software_fallback", False),
        ]
        for vendors, exp_profile, exp_dmabuf in expected:
            res = probe_gpu_and_drm(profiles, pci_vendors_override=vendors)
            self.assertEqual(res["active_profile"], exp_profile)
            self.assertEqual(res["dmabuf_ready"], exp_dmabuf)

    def test_insecure_driver_kernel_params_rejected(self) -> None:
        raw = (REPO_ROOT / "os" / "drivers" / "gpu-profiles.toml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "gpu-profiles.toml"
            bad.write_text(
                raw.replace('kernel_params = ["nvidia-drm.modeset=1", "nvidia-drm.fbdev=1"]', 'kernel_params = ["mitigations=off"]'),
                encoding="utf-8",
            )
            with self.assertRaises(DriverProfileError):
                load_gpu_profiles(bad)

            bad.write_text(
                raw.replace('kernel_params = ["amdgpu.ppfeaturemask=0xffffffff"]', 'kernel_params = ["nokaslr"]'),
                encoding="utf-8",
            )
            with self.assertRaises(DriverProfileError):
                load_gpu_profiles(bad)


class TestFullRedTeamAudit(unittest.TestCase):
    def _find_guard_bin(self) -> Path:
        env = os.environ.get("AVOM_GUARD_BIN")
        if env and Path(env).is_file():
            return Path(env)
        for cand in (
            Path("/home/alim/.local/bin/avom-guard"),
            REPO_ROOT / "guard" / "target" / "x86_64-unknown-linux-musl" / "release" / "avom-guard",
        ):
            if cand.is_file():
                return cand
        self.fail("Executable Linux avom-guard binary not found for Full Red-Team Audit test.")

    def test_10_vector_cross_layer_redteam_audit_all_blocked(self) -> None:
        report = run_full_redteam_audit(REPO_ROOT, self._find_guard_bin())
        self.assertEqual(report["total_attacks"], 10)
        self.assertEqual(report["blocked_count"], 10)
        self.assertTrue(report["passed"])
        for vec in report["vectors"]:
            self.assertTrue(vec["blocked"], msg=f"Vector failed to block: {vec}")


if __name__ == "__main__":
    unittest.main()

"""AVOM OS Phase 4A system image, kernel profile, and Btrfs snapshot modules."""

from .btrfs import (
    BtrfsLayout,
    BtrfsSecurityError,
    BtrfsSnapshotEngine,
    SnapshotRecord,
    SubvolumeSpec,
    load_btrfs_layout,
    verify_guard_snapshot_isolation,
)
from .compat import (
    AppCompatSpec,
    CompatPolicyError,
    CompatProfilesConfig,
    CompatSandboxPlanner,
    load_compat_profiles,
    probe_compat_runtime,
)
from .drivers import (
    DriverProfileError,
    GpuProfileSpec,
    load_gpu_profiles,
    probe_gpu_and_drm,
)
from .image import (
    ImageAuditReport,
    ImageValidationError,
    audit_containerfile,
    audit_systemd_unit,
    generate_image_manifest,
)
from .kernel_profile import (
    KernelProfileError,
    audit_kernel_bundle,
    audit_sysctl_profile,
    audit_udev_io_rules,
    audit_zram_conf,
    probe_host_kernel,
)
from .redteam import run_full_redteam_audit

__all__ = [
    "AppCompatSpec",
    "BtrfsLayout",
    "BtrfsSecurityError",
    "BtrfsSnapshotEngine",
    "CompatPolicyError",
    "CompatProfilesConfig",
    "CompatSandboxPlanner",
    "DriverProfileError",
    "GpuProfileSpec",
    "ImageAuditReport",
    "ImageValidationError",
    "KernelProfileError",
    "SnapshotRecord",
    "SubvolumeSpec",
    "audit_containerfile",
    "audit_kernel_bundle",
    "audit_sysctl_profile",
    "audit_systemd_unit",
    "audit_udev_io_rules",
    "audit_zram_conf",
    "generate_image_manifest",
    "load_btrfs_layout",
    "load_compat_profiles",
    "load_gpu_profiles",
    "probe_compat_runtime",
    "probe_gpu_and_drm",
    "probe_host_kernel",
    "run_full_redteam_audit",
    "verify_guard_snapshot_isolation",
]

"""Fail-closed validator for AVOM OS bootc Containerfile, systemd units, and SHA-256 image manifest."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

REQUIRED_SERVICES = (
    "avom-core.service",
    "avom-broker.service",
    "avom-guard-audit.service",
)

FORBIDDEN_RW_ROOTS = frozenset({
    "/",
    "/usr",
    "/etc",
    "/boot",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/root",
    "/.avom-snapshots",
    "/var/lib/avom/guard-state",
    "/var/lib/avom/snapshots",
})

REQUIRED_BOOLEAN_HARDENING = {
    "NoNewPrivileges": {"yes", "true"},
    "PrivateTmp": {"yes", "true"},
    "ProtectKernelTunables": {"yes", "true"},
    "ProtectKernelModules": {"yes", "true"},
    "ProtectControlGroups": {"yes", "true"},
    "RestrictSUIDSGID": {"yes", "true"},
    "LockPersonality": {"yes", "true"},
}

DANGEROUS_CONTAINERFILE_PATTERNS = (
    (re.compile(r"\bNOPASSWD\b", re.IGNORECASE), "Passwordless sudo (NOPASSWD) is forbidden."),
    (re.compile(r"\busermod\b[^\n]*\bwheel\b", re.IGNORECASE), "Adding AI agent user to wheel group is forbidden."),
    (re.compile(r"\bchmod\s+0?777\b"), "World-writable chmod 777 is forbidden in immutable image."),
    (re.compile(r"\bchmod\s+[ugoa]*\+s\b"), "Adding setuid/setgid bits is forbidden."),
    (re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:ba)?sh\b", re.IGNORECASE), "Piping remote scripts to shell is forbidden."),
)

CORE_ENTRYPOINT_FILES = (
    "guard/src/main.rs",
    "proxy/avom_mcp.py",
    "core/avom_core/__init__.py",
    "broker/avom_broker/__init__.py",
    "shell/avom_shell/__init__.py",
    "design/brand/avom-tokens.tokens.json",
)


class ImageValidationError(ValueError):
    """Raised when Containerfile or systemd unit hardening violates fail-closed OS rules."""


@dataclass(frozen=True)
class SystemdUnitAudit:
    unit_name: str
    user: str
    protect_system: str
    protect_home: str
    read_write_paths: tuple[str, ...]
    passed: bool

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ImageAuditReport:
    containerfile_base: str
    immutable_label: bool
    guard_binary_installed: bool
    unprivileged_user: str
    services: tuple[SystemdUnitAudit, ...]
    tracked_file_count: int
    manifest_sha256: str
    passed: bool

    def to_dict(self) -> dict:
        return {
            "containerfile_base": self.containerfile_base,
            "immutable_label": self.immutable_label,
            "guard_binary_installed": self.guard_binary_installed,
            "unprivileged_user": self.unprivileged_user,
            "services": [s.to_dict() for s in self.services],
            "tracked_file_count": self.tracked_file_count,
            "manifest_sha256": self.manifest_sha256,
            "passed": self.passed,
        }


def _strip_comments_from_containerfile(raw: str) -> list[str]:
    return [line for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]


def _norm_posix_path(raw: str) -> str:
    stripped = raw.strip().lstrip("-").rstrip("/")
    return stripped or "/"


def audit_systemd_unit(unit_path: Path) -> SystemdUnitAudit:
    """Audit a single systemd service file and raise ImageValidationError on any hardening gap."""
    if not unit_path.is_file():
        raise ImageValidationError(f"Missing systemd unit file: {unit_path}")

    section = ""
    service_kv: dict[str, list[str]] = {}
    for raw_line in unit_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section == "Service" and "=" in line:
            key, val = line.split("=", 1)
            service_kv.setdefault(key.strip(), []).append(val.strip())

    def last_val(key: str) -> str:
        vals = service_kv.get(key)
        return vals[-1] if vals else ""

    user = last_val("User")
    if not user or user in {"root", "0"}:
        raise ImageValidationError(f"{unit_path.name}: User must be non-root, got {user!r}.")
    if user != "avom-agent":
        raise ImageValidationError(f"{unit_path.name}: User must be 'avom-agent', got {user!r}.")

    for key, allowed in REQUIRED_BOOLEAN_HARDENING.items():
        val = last_val(key).lower()
        if val not in allowed:
            raise ImageValidationError(f"{unit_path.name}: {key} must be one of {sorted(allowed)}, got {val!r}.")

    protect_system = last_val("ProtectSystem").lower()
    if protect_system != "strict":
        raise ImageValidationError(f"{unit_path.name}: ProtectSystem must be 'strict', got {protect_system!r}.")

    protect_home = last_val("ProtectHome").lower()
    if protect_home not in {"yes", "true", "read-only"}:
        raise ImageValidationError(
            f"{unit_path.name}: ProtectHome must be yes/true/read-only, got {protect_home!r}."
        )

    if "CapabilityBoundingSet" not in service_kv:
        raise ImageValidationError(f"{unit_path.name}: CapabilityBoundingSet= (empty) must be explicitly set.")
    cap_bound = last_val("CapabilityBoundingSet")
    if cap_bound != "":
        raise ImageValidationError(
            f"{unit_path.name}: CapabilityBoundingSet must be empty for AI services, got {cap_bound!r}."
        )

    rw_paths: list[str] = []
    for entry in service_kv.get("ReadWritePaths", []):
        for token in entry.split():
            norm = _norm_posix_path(token)
            if norm in FORBIDDEN_RW_ROOTS or norm.startswith(("/.avom-snapshots/", "/var/lib/avom/guard-state/", "/var/lib/avom/snapshots/")):
                raise ImageValidationError(
                    f"{unit_path.name}: ReadWritePaths contains forbidden sensitive path {norm!r}."
                )
            rw_paths.append(norm)

    return SystemdUnitAudit(
        unit_name=unit_path.name,
        user=user,
        protect_system=protect_system,
        protect_home=protect_home,
        read_write_paths=tuple(rw_paths),
        passed=True,
    )


def audit_containerfile(containerfile_path: Path) -> dict:
    """Validate Containerfile uses bootc base, installs avom-guard, uses avom-agent, and avoids unsafe patterns."""
    if not containerfile_path.is_file():
        raise ImageValidationError(f"Missing Containerfile: {containerfile_path}")

    raw = containerfile_path.read_text(encoding="utf-8")
    active_lines = _strip_comments_from_containerfile(raw)
    active_text = "\n".join(active_lines)

    for pattern, message in DANGEROUS_CONTAINERFILE_PATTERNS:
        if pattern.search(active_text):
            raise ImageValidationError(f"Containerfile security violation: {message}")

    base_image = ""
    for line in active_lines:
        m = re.match(r"^FROM\s+(\S+)", line, re.IGNORECASE)
        if m:
            base_image = m.group(1)
            break
    if "bootc" not in base_image.lower():
        raise ImageValidationError(f"Containerfile must start from a bootc base image, got {base_image!r}.")

    if not re.search(r'com\.avom\.rootfs\.immutable\s*=\s*"true"', active_text):
        raise ImageValidationError('Containerfile missing label com.avom.rootfs.immutable="true".')

    if not re.search(r"COPY\s+\S*avom-guard\s+/usr/bin/avom-guard\b", active_text):
        raise ImageValidationError("Containerfile must install static avom-guard to /usr/bin/avom-guard.")

    if not re.search(r"\buseradd\b[^\n]*\bavom-agent\b", active_text):
        raise ImageValidationError("Containerfile must create unprivileged user 'avom-agent'.")

    enable_match = re.search(r"\bsystemctl\s+enable\s+([^\n]+)", active_text)
    if not enable_match:
        raise ImageValidationError("Containerfile must enable AVOM systemd services via systemctl enable.")
    enabled_line = enable_match.group(1)
    for svc in REQUIRED_SERVICES:
        if svc not in enabled_line:
            raise ImageValidationError(f"Containerfile systemctl enable missing required service: {svc}")

    return {
        "base_image": base_image,
        "immutable_label": True,
        "guard_binary_installed": True,
        "unprivileged_user": "avom-agent",
        "enabled_services": list(REQUIRED_SERVICES),
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def generate_image_manifest(repo_root: Path, strict: bool = True) -> tuple[ImageAuditReport, dict]:
    """Audit Containerfile + systemd units and compute deterministic SHA-256 manifest of OS & pillar files."""
    os_dir = repo_root / "os"
    containerfile_info = audit_containerfile(os_dir / "Containerfile")

    systemd_dir = os_dir / "systemd"
    service_audits = tuple(audit_systemd_unit(systemd_dir / svc) for svc in REQUIRED_SERVICES)

    rel_paths: set[str] = set()
    for p in sorted(os_dir.rglob("*")):
        if not p.is_file():
            continue
        if "__pycache__" in p.parts:
            continue
        rel_paths.add(p.relative_to(repo_root).as_posix())

    for ep in CORE_ENTRYPOINT_FILES:
        full = repo_root / ep
        if full.is_file():
            rel_paths.add(ep)
        elif strict:
            raise ImageValidationError(f"Missing core pillar entrypoint required for image manifest: {ep}")

    files_meta = []
    agg = hashlib.sha256()
    for rel in sorted(rel_paths):
        full = repo_root / rel
        digest = _sha256_file(full)
        size = full.stat().st_size
        files_meta.append({"path": rel, "sha256": digest, "bytes": size})
        agg.update(f"{rel}:{digest}:{size}\n".encode("utf-8"))

    manifest_sha256 = agg.hexdigest()
    report = ImageAuditReport(
        containerfile_base=containerfile_info["base_image"],
        immutable_label=containerfile_info["immutable_label"],
        guard_binary_installed=containerfile_info["guard_binary_installed"],
        unprivileged_user=containerfile_info["unprivileged_user"],
        services=service_audits,
        tracked_file_count=len(files_meta),
        manifest_sha256=manifest_sha256,
        passed=True,
    )
    manifest = {
        "schema": "avom-os-image-manifest-v1",
        "audit": report.to_dict(),
        "files": files_meta,
    }
    return report, manifest


def write_image_manifest(repo_root: Path, out_path: Path, strict: bool = True) -> dict:
    """Validate and write deterministic image manifest JSON to out_path."""
    _, manifest = generate_image_manifest(repo_root, strict=strict)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest

"""Open-core release legal, licensing, trademark, and security readiness auditor (Fase 5)."""

from __future__ import annotations

import re
from pathlib import Path

from .ota import load_ota_config
from .signing import audit_repo_key_hygiene, load_signing_policy

REQUIRED_DOC_PATHS = (
    "LICENSE",
    "TRADEMARK.md",
    "SECURITY.md",
    "docs/OPEN_CORE_COMMERCIAL_STRATEGY.md",
    "design/brand/BRAND_IDENTITY.md",
    "os/Containerfile",
)


class ComplianceError(ValueError):
    """Raised when Apache-2.0 license, legal documents, or release security readiness checks fail."""


def audit_release_readiness(repo_root: Path) -> dict:
    """Run fail-closed readiness audit over Apache-2.0 license, trademark, policies, and key hygiene."""
    for rel in REQUIRED_DOC_PATHS:
        p = repo_root / rel
        if not p.is_file() or p.stat().st_size < 100:
            raise ComplianceError(f"Missing or incomplete release artifact: {rel}")

    lic_text = (repo_root / "LICENSE").read_text(encoding="utf-8", errors="ignore")
    if "Apache License" not in lic_text or "Version 2.0, January 2004" not in lic_text:
        raise ComplianceError("LICENSE does not match Apache License, Version 2.0.")
    if "2026 Abdurrahim" not in lic_text:
        raise ComplianceError("LICENSE missing copyright attribution '2026 Abdurrahim'.")

    cf_text = (repo_root / "os" / "Containerfile").read_text(encoding="utf-8", errors="ignore")
    if not re.search(r'org\.opencontainers\.image\.licenses\s*=\s*"Apache-2\.0"', cf_text):
        raise ComplianceError("os/Containerfile OCI license label does not match Apache-2.0.")

    trademark_text = (repo_root / "TRADEMARK.md").read_text(encoding="utf-8", errors="ignore")
    if "AVOM OS" not in trademark_text or "Continuum Gate" not in trademark_text:
        raise ComplianceError("TRADEMARK.md must reference both 'AVOM OS' and 'Continuum Gate'.")

    sec_text = (repo_root / "SECURITY.md").read_text(encoding="utf-8", errors="ignore")
    if "Ed25519" not in sec_text or "Landlock" not in sec_text:
        raise ComplianceError("SECURITY.md missing Ed25519 verification or Landlock security guidance.")

    sig_pol = load_signing_policy(repo_root / "release" / "signing-policy.toml")
    ota_cfg = load_ota_config(repo_root / "release" / "ota-channels.toml")
    hygiene = audit_repo_key_hygiene(repo_root)

    return {
        "license": "Apache-2.0",
        "containerfile_license_match": True,
        "trademark_policy_ok": True,
        "security_policy_ok": True,
        "signing_algorithm": sig_pol.algorithm,
        "min_rsa_mok_bits": sig_pol.min_rsa_mok_bits,
        "ota_channels": sorted(ota_cfg.channels.keys()),
        "key_hygiene": hygiene,
        "legal_docs_present": list(REQUIRED_DOC_PATHS),
        "passed": True,
    }

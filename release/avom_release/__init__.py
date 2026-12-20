"""AVOM OS Phase 5 release infrastructure: Ed25519 signing, MOK Secure Boot, OTA, and readiness."""

from .compliance import ComplianceError, audit_release_readiness
from .ota import (
    AtomicOtaUpdater,
    OtaConfig,
    OtaSecurityError,
    create_signed_ota_bundle,
    load_ota_config,
    parse_semver,
)
from .signing import (
    SigningError,
    SigningPolicy,
    audit_repo_key_hygiene,
    generate_ed25519_keypair,
    generate_mok_certificate,
    load_signing_policy,
    sign_manifest_ed25519,
    verify_manifest_ed25519,
)

__all__ = [
    "AtomicOtaUpdater",
    "ComplianceError",
    "OtaConfig",
    "OtaSecurityError",
    "SigningError",
    "SigningPolicy",
    "audit_release_readiness",
    "audit_repo_key_hygiene",
    "create_signed_ota_bundle",
    "generate_ed25519_keypair",
    "generate_mok_certificate",
    "load_ota_config",
    "load_signing_policy",
    "parse_semver",
    "sign_manifest_ed25519",
    "verify_manifest_ed25519",
]

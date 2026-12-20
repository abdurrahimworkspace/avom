"""AVOM OS Phase 5 release infrastructure: Ed25519 signing, MOK Secure Boot, OTA, and readiness."""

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
    "SigningError",
    "SigningPolicy",
    "audit_repo_key_hygiene",
    "generate_ed25519_keypair",
    "generate_mok_certificate",
    "load_signing_policy",
    "sign_manifest_ed25519",
    "verify_manifest_ed25519",
]

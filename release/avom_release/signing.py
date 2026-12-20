"""Real OpenSSL 3.0 Ed25519 code signing, RSA-4096 UEFI Secure Boot MOK, and key hygiene auditor."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

FORBIDDEN_KEY_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx", ".jks"})
SKIP_SCAN_DIRS = frozenset({".git", "target", "__pycache__", ".avom-guard", ".venv", "node_modules"})
REAL_PEM_PRIVKEY_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]*?)PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{32,}\r?\n[\s\S]{0,8192}?-----END (?:[A-Z0-9 ]*?)PRIVATE KEY-----"
)


class SigningError(ValueError):
    """Raised when signing policy, OpenSSL cryptographic execution, or key hygiene fails."""


@dataclass(frozen=True)
class SigningPolicy:
    algorithm: str
    hash_alg: str
    require_detached_signature: bool
    allow_unsigned_artifacts: bool
    forbid_private_keys_in_repo: bool
    min_rsa_mok_bits: int
    uefi_required: bool
    mok_cn: str
    mok_validity_days: int
    sign_targets: tuple[str, ...]
    forbid_shim_bypass: bool

    def to_dict(self) -> dict:
        return asdict(self)


def _require_openssl() -> str:
    exe = shutil.which("openssl")
    if not exe:
        raise SigningError("openssl executable not found in PATH.")
    return exe


def load_signing_policy(path: Path) -> SigningPolicy:
    """Parse and fail-closed validate release/signing-policy.toml."""
    if not path.is_file():
        raise SigningError(f"Missing signing policy TOML: {path}")

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    sig = raw.get("signing") or {}
    sb = raw.get("secure_boot") or {}

    algorithm = str(sig.get("algorithm", "")).strip().upper()
    if algorithm != "ED25519":
        raise SigningError(f"Signing algorithm MUST be ED25519, got {algorithm!r}.")

    hash_alg = str(sig.get("hash", "")).strip().upper()
    if hash_alg != "SHA-256":
        raise SigningError(f"Signing hash MUST be SHA-256, got {hash_alg!r}.")

    req_sig = bool(sig.get("require_detached_signature", False))
    allow_unsigned = bool(sig.get("allow_unsigned_artifacts", True))
    forbid_keys = bool(sig.get("forbid_private_keys_in_repo", False))
    min_mok = int(sig.get("min_rsa_mok_bits", 0))

    if not req_sig or allow_unsigned:
        raise SigningError("Fail-closed violation: unsigned artifacts are forbidden.")
    if not forbid_keys:
        raise SigningError("Fail-closed violation: forbid_private_keys_in_repo must be true.")
    if min_mok < 4096:
        raise SigningError(f"min_rsa_mok_bits must be >= 4096 for Secure Boot MOK, got {min_mok}.")

    uefi_req = bool(sb.get("uefi_required", False))
    forbid_shim = bool(sb.get("forbid_shim_bypass", False))
    mok_cn = str(sb.get("mok_cn", "")).strip()
    mok_days = int(sb.get("mok_validity_days", 0))
    targets = tuple(str(t) for t in sb.get("sign_targets", []))

    if not uefi_req or not forbid_shim:
        raise SigningError("Secure Boot requires uefi_required=true and forbid_shim_bypass=true.")
    if not mok_cn or mok_days < 365:
        raise SigningError("Invalid MOK CN or mok_validity_days < 365.")
    if not targets:
        raise SigningError("secure_boot.sign_targets must not be empty.")

    return SigningPolicy(
        algorithm=algorithm,
        hash_alg=hash_alg,
        require_detached_signature=req_sig,
        allow_unsigned_artifacts=allow_unsigned,
        forbid_private_keys_in_repo=forbid_keys,
        min_rsa_mok_bits=min_mok,
        uefi_required=uefi_req,
        mok_cn=mok_cn,
        mok_validity_days=mok_days,
        sign_targets=targets,
        forbid_shim_bypass=forbid_shim,
    )


def generate_ed25519_keypair(out_dir: Path, name_prefix: str = "avom-release") -> tuple[Path, Path]:
    """Generate a real Ed25519 private/public PEM keypair using OpenSSL 3.0."""
    openssl = _require_openssl()
    out_dir.mkdir(parents=True, exist_ok=True)
    priv = out_dir / f"{name_prefix}-ed25519.key"
    pub = out_dir / f"{name_prefix}-ed25519.pub"

    p1 = subprocess.run(
        [openssl, "genpkey", "-algorithm", "ED25519", "-out", str(priv)],
        capture_output=True,
        text=True,
        check=False,
    )
    if p1.returncode != 0 or not priv.is_file():
        raise SigningError(f"OpenSSL Ed25519 genpkey failed: {p1.stderr or p1.stdout}")
    os.chmod(priv, 0o600)

    p2 = subprocess.run(
        [openssl, "pkey", "-in", str(priv), "-pubout", "-out", str(pub)],
        capture_output=True,
        text=True,
        check=False,
    )
    if p2.returncode != 0 or not pub.is_file():
        raise SigningError(f"OpenSSL pkey -pubout failed: {p2.stderr or p2.stdout}")

    return priv, pub


def sign_manifest_ed25519(manifest_path: Path, private_key: Path, sig_out: Path) -> Path:
    """Create a detached binary Ed25519 signature via `openssl pkeyutl -sign -rawin`."""
    openssl = _require_openssl()
    if not manifest_path.is_file() or not private_key.is_file():
        raise SigningError("Manifest or private key missing for signing.")
    sig_out.parent.mkdir(parents=True, exist_ok=True)

    proc = subprocess.run(
        [openssl, "pkeyutl", "-sign", "-inkey", str(private_key), "-rawin", "-in", str(manifest_path), "-out", str(sig_out)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not sig_out.is_file():
        raise SigningError(f"OpenSSL Ed25519 signing failed: {proc.stderr or proc.stdout}")
    return sig_out


def verify_manifest_ed25519(manifest_path: Path, signature_path: Path, public_key: Path) -> bool:
    """Verify detached Ed25519 signature cleanly; returns True ONLY when OpenSSL returns 0."""
    openssl = _require_openssl()
    if not manifest_path.is_file() or not signature_path.is_file() or not public_key.is_file():
        return False

    proc = subprocess.run(
        [
            openssl,
            "pkeyutl",
            "-verify",
            "-pubin",
            "-inkey",
            str(public_key),
            "-rawin",
            "-in",
            str(manifest_path),
            "-sigfile",
            str(signature_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def generate_mok_certificate(out_dir: Path, policy: SigningPolicy) -> dict:
    """Generate a real RSA-4096 self-signed UEFI Secure Boot MOK X.509 PEM & DER certificate."""
    openssl = _require_openssl()
    out_dir.mkdir(parents=True, exist_ok=True)
    mok_key = out_dir / "avom-mok.key"
    mok_crt = out_dir / "avom-mok.crt"
    mok_der = out_dir / "avom-mok.der"

    req = subprocess.run(
        [
            openssl,
            "req",
            "-new",
            "-x509",
            "-newkey",
            f"rsa:{policy.min_rsa_mok_bits}",
            "-nodes",
            "-sha256",
            "-days",
            str(policy.mok_validity_days),
            "-subj",
            f"/CN={policy.mok_cn}",
            "-keyout",
            str(mok_key),
            "-out",
            str(mok_crt),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if req.returncode != 0 or not mok_crt.is_file():
        raise SigningError(f"OpenSSL MOK req failed: {req.stderr or req.stdout}")
    os.chmod(mok_key, 0o600)

    der = subprocess.run(
        [openssl, "x509", "-in", str(mok_crt), "-outform", "DER", "-out", str(mok_der)],
        capture_output=True,
        text=True,
        check=False,
    )
    if der.returncode != 0 or not mok_der.is_file():
        raise SigningError(f"OpenSSL MOK DER export failed: {der.stderr or der.stdout}")

    info = subprocess.run(
        [openssl, "x509", "-in", str(mok_crt), "-noout", "-text"],
        capture_output=True,
        text=True,
        check=False,
    )
    m = re.search(r"Public-Key:\s*\((\d+)\s+bit\)", info.stdout or "")
    bits = int(m.group(1)) if m else 0
    if bits < policy.min_rsa_mok_bits:
        raise SigningError(f"MOK RSA key bits too small: {bits} < {policy.min_rsa_mok_bits}")

    return {
        "mok_cn": policy.mok_cn,
        "rsa_bits": bits,
        "mok_crt": str(mok_crt),
        "mok_der": str(mok_der),
        "mok_der_bytes": mok_der.stat().st_size,
        "mokutil_import_cmd": f"mokutil --import {mok_der.name}",
        "sbsign_commands": [
            f"sbsign --key avom-mok.key --cert avom-mok.crt --output {t}.signed {t}"
            for t in policy.sign_targets
        ],
    }


def audit_repo_key_hygiene(repo_root: Path) -> dict:
    """Scan repository tree and fail if any private key files or PEM private key blocks exist."""
    violations: list[str] = []
    scanned = 0

    for cur_root, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_SCAN_DIRS]
        root_p = Path(cur_root)
        for fname in sorted(filenames):
            fpath = root_p / fname
            rel = fpath.relative_to(repo_root).as_posix()
            scanned += 1
            if fpath.suffix.lower() in FORBIDDEN_KEY_SUFFIXES:
                violations.append(f"Forbidden key extension file: {rel}")
                continue
            try:
                if fpath.stat().st_size > 512 * 1024:
                    continue
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if REAL_PEM_PRIVKEY_RE.search(content):
                violations.append(f"Embedded PEM private key material in: {rel}")

    if violations:
        raise SigningError("Repository private key hygiene failure:\n" + "\n".join(violations))

    return {
        "files_scanned": scanned,
        "violations": 0,
        "passed": True,
    }

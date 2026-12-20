# `release/` — Infrastruktur Rilis, OTA, Signing, & Komersialisasi AVOM OS (Fase 5 / Sprint 7)

Direktori ini menyediakan infrastruktur rilis siap produksi untuk **AVOM OS**:

- **`signing-policy.toml` & `avom_release/signing.py`**: Penandatanganan manifest kriptografis **Ed25519** dan pembuatan sertifikat **UEFI Secure Boot MOK (`RSA-4096`)** melalui OpenSSL 3.0 nyata, ditambah `audit_repo_key_hygiene` agar tidak ada kunci privat tersimpan di repositori.
- **`ota-channels.toml` & `avom_release/ota.py`**: Mesin **Atomic A/B OTA Update** terintegrasi langsung dengan `os/avom_os/btrfs.py` — memblokir downgrade SemVer, menolak AI tanpa izin L3 manusia, dan otomatis *rollback* ke snapshot Btrfs pra-update jika *health check* gagal.
- **`avom_release/compliance.py`**: Auditor kesiapan rilis atas `LICENSE` (**Apache-2.0**), `TRADEMARK.md`, `SECURITY.md`, `docs/OPEN_CORE_COMMERCIAL_STRATEGY.md`, dan label `os/Containerfile`.

## Uji Cepat (`Terminal 2 · WSL2 Ubuntu`)

```bash
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint7_release_demo.sh
```

# Roadmap Fase 5 — OTA Atomic Update, Code Signing, Secure Boot & Komersialisasi (SELESAI 100%)

Fase penutup (**Sprint 7 · Epic [`AVOM-97`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-97)**) melengkapi **AVOM OS** dengan infrastruktur rilis kriptografis, *Over-The-Air* atomik dengan auto-rollback Btrfs, paket legalitas *open-core* **Apache-2.0**, dan **Modul 08** sebagai penutup seluruh seri **Kurikulum AVOM Academy**.

- **Jira Board:** `https://abdurrahimworkspace.atlassian.net/jira/software/projects/AVOM/boards/2`
- **Epic Fase 5 (Selesai — Sprint 7):** [`AVOM-97`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-97) — **Done**
- **Status Sprint 7 (`id=10`):** **Closed (`state: closed`)** · **5/5 Story & Task (`29/29 Story Points`) + 12/12 Subtask Done**

---

## 1. Rekap Sprint 7 (`AVOM-97`, Sprint ID `10` — Selesai 5/5 Done)

| Key | Tipe | Poin | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- | :--- | :--- |
| `AVOM-98` | Story | 8 | **Code Signing (`Ed25519` OpenSSL 3.0) & Secure Boot (`RSA-4096` MOK/DB)** + `audit_repo_key_hygiene` (`AVOM-99`..`AVOM-101`) | **Done** (`0a5cfc1`) |
| `AVOM-102` | Story | 8 | **OTA Atomic A/B Update Engine** (verifikasi Ed25519, anti-downgrade SemVer, L3 human gate, auto-rollback Btrfs) (`AVOM-103`..`AVOM-105`) | **Done** (`317f154`) |
| `AVOM-106` | Story | 5 | **Paket Lisensi `Apache-2.0`, `TRADEMARK.md`, `SECURITY.md` & Strategi Komersialisasi Open-Core** (`AVOM-107`..`AVOM-108`) | **Done** (`2eb4c5d`) |
| `AVOM-109` | Task | 5 | **Release Packager CLI (`release/avom_release/cli.py`), `tests/sprint7_release_demo.sh` & CI** (`AVOM-110`..`AVOM-111`) | **Done** (`5fe0430`) |
| `AVOM-112` | Task | 3 | **Kurikulum Modul 08** (*OTA Atomic Update, Signing, Secure Boot & Komersialisasi*) + DOCX hitam-transparan (`AVOM-113`..`AVOM-114`) | **Done** (`5b90174`) |

---

## 2. Rekap Agung Keseluruhan Proyek AVOM OS (**7/7 Sprint · 8/8 Modul · 100% Selesai**)

| Sprint / Fase | Epic Jira | Fokus Utama & Pilar Terbangun | Kurikulum | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Sprint 1** (Fase 0–1) | [`AVOM-1`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-1) | `avom-guard` v0.2 (Rust, Landlock, NetNS, CAS rollback, `avom.toml`, `rlimit`) + **MCP Proxy** (`proxy/`) + CI | Modul 01 & 02 | **Done** |
| **Sprint 2** (Fase 1–2) | [`AVOM-2`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-2) | **AVOM Core** (`core/`): Hybrid Model Router (`SECRET` lokal), Dual-LLM Quarantine, Anti-Lag `cgroups v2` | Modul 03 | **Done** |
| **Sprint 3** (Fase 2) | [`AVOM-3`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-3) | **Display & Input Broker** (`broker/`): Wayland headless, PipeWire/PNG, Focus Guard, **L3 Hardware-Only Gate** | Modul 04 | **Done** |
| **Sprint 4** (Fase 3) | [`AVOM-4`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-4) | **AVOM Shell** (`shell/`): **Continuum Gate × Astral Violet** + custom warna bebas, Floating/Tiling/AI Flow, Prompt-to-Theme, `.avomignore` | Modul 05 | **Done** |
| **Sprint 5** (Fase 4A) | [`AVOM-61`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-61) | **Fondasi OS** (`os/`): `bootc` Containerfile, `systemd` hardened, CachyOS-style kernel tuning, Btrfs atomic snapshot + Guard, UEFI ISO staging | Modul 06 | **Done** |
| **Sprint 6** (Fase 4B) | [`AVOM-62`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-62) | **Compat, Driver & Red-Team** (`os/compat/`, `os/drivers/`, `redteam.py`): Proton/Wine + Anti-Cheat Guard, 6 profil GPU/Wayland, **10/10 Red-Team** | Modul 07 | **Done** |
| **Sprint 7** (Fase 5) | [`AVOM-97`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-97) | **Release & Komersial** (`release/`): Ed25519 + RSA-4096 MOK (OpenSSL 3.0), OTA A/B Btrfs auto-rollback, `LICENSE` Apache-2.0, `TRADEMARK.md`, `SECURITY.md` | Modul 08 | **Done** |

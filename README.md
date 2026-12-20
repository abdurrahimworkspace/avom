<p align="center">
  <img src="design/brand/official/avom-continuum-lockup-dark.svg" alt="AVOM OS — Continuum Gate (Astral Violet)" width="420" />
</p>

# AVOM OS

**Autonomous Intelligence, Governed by Open-Source Independent Security**  
*Terinspirasi dari kata Latin Kuno **aevom** (*aevum*): era baru, masa hidup, aliran waktu tanpa putus, dan daya hidup (*vital force*).*

Repositori resmi untuk merancang dan membangun **AVOM OS**: sistem operasi berbasis AI (*AI-native*) yang cepat, ringan, dapat dikustomisasi penuh (*AVOM Shell*, default **Astral Violet `#A78BFA`** & bebas warna kustom user), netral terhadap model AI lokal maupun cloud (*AVOM Core*), aman untuk GUI (*Display & Input Broker*), dan dijaga oleh otoritas keamanan deterministik *open-source* (*AVOM Guard*).

## Dokumen & Identitas Utama
- [Cetak Biru Teknis AVOM v2.0](docs/AVOM_BLUEPRINT_v2.md)
- [Roadmap Libur 2 Bulan (4 Sprint)](docs/ROADMAP_2MONTHS.md) — Jira Board: `abdurrahimworkspace.atlassian.net` (`AVOM`)
- [Roadmap Fase 4: Immutable OS, Kernel Tuning, Compat & Red-Team](docs/ROADMAP_FASE4.md) — **Fase 4 Selesai 100% (`AVOM-61` & `AVOM-62` Done)**
- [Roadmap Fase 5: OTA Atomic Update, Code Signing, Secure Boot & Komersialisasi](docs/ROADMAP_FASE5.md) — **Fase 5 Selesai 100% (`AVOM-97` Done · 7/7 Sprint & 8/8 Modul Selesai!)**
- [Kurikulum AVOM Academy (30% Teori / 70% Praktik)](curriculum/README.md) — **Modul 01–08 Lengkap Tersedia**
- [Identitas Visual & Logo Resmi (`Varian A Architectural` × `Astral Violet`)](design/brand/BRAND_IDENTITY.md)
- [Aturan Rekayasa, Dokumen & Git](docs/ENGINEERING_RULES.md)
- [Lisensi Apache-2.0](LICENSE) · [Kebijakan Merek (`TRADEMARK.md`)](TRADEMARK.md) · [Kebijakan Keamanan (`SECURITY.md`)](SECURITY.md) · [Strategi Open-Core & Komersialisasi](docs/OPEN_CORE_COMMERCIAL_STRATEGY.md)

## Komponen Aktif Saat Ini
- **`guard/` — AVOM Guard v0.2 (Rust murni, nol dependensi crate eksternal):**
  - *Deterministic Policy Engine* (`L0`–`L4` + *Taint State*), `avom.toml` *fail-closed*, Landlock LSM + User/Net Namespace + `PR_SET_NO_NEW_PRIVS` + `setrlimit`, CAS SHA-256 *instant rollback* dengan dukungan **`.avomignore`**, dan log audit `audit.jsonl` berantai hash.
- **`proxy/` — AVOM MCP Tool Proxy (`avom_mcp.py`):**
  - Jembatan JSON-RPC 2.0 `stdio` bagi Antigravity, Claude, GPT, dan LLM lokal melewati `avom-guard` dengan taint monotonik dan tanpa celah `confirm_human`.
- **`core/` — AVOM Core v0.1 (`avom_core/`):**
  - *Hybrid Model Router* (`SECRET` selalu lokal), *Dual-LLM Quarantine*, dan *Anti-Lag Lifecycle Daemon* (`cgroups v2` / `userspace_unload`).
- **`broker/` — Display & Input Broker v0.1 (`avom_broker/`):**
  - Output Wayland headless terisolasi (stabil di VirtualBox VMSVGA), pipeline capture PNG berbatas FPS + probe PipeWire, *Virtual Input Broker* + *Focus Guard*, dan **Secure Attention Layer (`L3 Hardware-Only Gate`)** yang kebal terhadap klik virtual AI.
- **`shell/` — AVOM Shell v0.1 (`avom_shell/`):**
  - *ThemeEngine* (`Astral Violet` resmi + warna hex kustom bebas user + WCAG), *LayoutModeController* (**Floating / Tiling / AI Flow**), *Top Bar* & desktop SVG, serta *Prompt-to-Theme Engine* deklaratif anti-injeksi.
- **`os/` — AVOM OS System Foundation (Fase 4A & 4B / `avom_os/`):**
  - *Immutable Bootc Containerfile* + unit `systemd` ber-hardening ketat (`User=avom-agent`, `ProtectSystem=strict`, `CapabilityBoundingSet=`), profil kernel responsif ala CachyOS (`sysctl`, `zram zstd`, `udev` I/O), skema Btrfs terlindung `avom-guard`, pipeline **UEFI ISO (`os/iso/`)**, profil **Compat Proton/Wine/Kreator (`os/compat/`)** anti-cheat & Anti-Lag, manajemen driver **GPU/Wayland (`os/drivers/`)**, dan audit **Full Red-Team 10 vektor**.
- **`release/` — Infrastruktur Rilis, Signing, OTA, & Komersialisasi (Fase 5 / `avom_release/`):**
  - Penandatanganan manifest **Ed25519** & sertifikat **UEFI Secure Boot MOK (`RSA-4096`)** lewat OpenSSL 3.0, mesin **Atomic A/B OTA** anti-downgrade & *auto-rollback* Btrfs, pemindai anti-leak kunci privat, dan auditor kesiapan legal **Apache-2.0 / Trademark / Security**.

## Build & Uji Cepat

### 1. Uji Unit Rust & Cross-Compile (`Terminal 1 · PowerShell Windows`)
```powershell
cd guard
cargo test
cargo build --release --target x86_64-unknown-linux-musl
```

### 2. Jalankan Suite Keamanan, Core, & GUI Broker (`Terminal 2 · WSL2 Ubuntu`)
```bash
cp /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom

bash tests/redteam_suite.sh /tmp/avom-guard
AVOM_GUARD_BIN=/tmp/avom-guard python3 proxy/test_mcp.py
bash tests/sprint2_core_demo.sh /tmp/avom-guard
bash tests/sprint3_broker_demo.sh /tmp/avom-guard
bash tests/sprint4_shell_demo.sh /tmp/avom-guard
bash tests/sprint5_os_demo.sh /tmp/avom-guard
bash tests/sprint6_compat_redteam_demo.sh /tmp/avom-guard
bash tests/sprint7_release_demo.sh
```

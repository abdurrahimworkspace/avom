# Roadmap Fase 4 — Immutable OS, Kernel Tuning, Btrfs & Bootable ISO

Setelah **4/4 Sprint Prototipe AVOM OS** pada [Roadmap 2 Bulan](ROADMAP_2MONTHS.md) selesai 100% (`guard/`, `proxy/`, `core/`, `broker/`, `shell/`, serta Kurikulum Modul 01–05), Fase 4 mengangkat seluruh komponen userspace tersebut menjadi **arsitektur sistem operasi penuh** yang *immutable*, cepat, dapat melakukan *atomic rollback* tingkat sistem, dan siap dibangun menjadi ISO bootable untuk VirtualBox EFI maupun perangkat keras nyata.

- **Jira Board:** `https://abdurrahimworkspace.atlassian.net/jira/software/projects/AVOM/boards/2`
- **Epic Fase 4A (Selesai — Sprint 5):** [`AVOM-61`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-61) — **Done** (*Immutable OS Image, Kernel Tuning, Btrfs & Bootable ISO*)
- **Epic Fase 4B (Siap Dimulai — Sprint 6):** [`AVOM-62`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-62) — *App/Gaming Compatibility (Proton/Wine), Driver & Full Red-Team* (unblocked setelah `AVOM-61` Done)
- **Status Sprint 5 (`id=8`):** **Closed (`state: closed`)** · **5/5 Story & Task (`29/29 Story Points`) + 12/12 Subtask Done**

---

## 1. Rekap Sprint 5 (`AVOM-61`, Sprint ID `8` — Selesai 5/5 Done)

| Key | Tipe | Poin | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- | :--- | :--- |
| `AVOM-63` | Story | 8 | **Immutable RootFS & OCI Bootable Containerfile (`bootc`)** + hardened `systemd` units & SHA-256 manifest (`AVOM-64`..`AVOM-66`) | **Done** (`5e580d7`) |
| `AVOM-67` | Story | 5 | **Kernel Performance Tuning Profile** ala CachyOS (`sysctl`, `sched_ext`/BORE, `zram` zstd, I/O scheduler, anti-downgrade security audit) (`AVOM-68`..`AVOM-69`) | **Done** (`0fd4df2`) |
| `AVOM-70` | Story | 8 | **Btrfs Atomic Subvolume & System-Level Snapshot Engine** (`@`, `@home`, `@avom-snapshots`, `@avom-guard-state`) terintegrasi dengan batas AVOM Guard (`AVOM-71`..`AVOM-73`) | **Done** (`2c1f749`) |
| `AVOM-74` | Task | 5 | **Bootable ISO Builder Pipeline (UEFI/VirtualBox EFI)** dengan tema bootloader *Continuum Gate × Astral Violet*, `tests/sprint5_os_demo.sh`, & CI (`AVOM-75`..`AVOM-76`) | **Done** (`11c25e3`) |
| `AVOM-77` | Task | 3 | **Kurikulum Modul 06** (*Boot Process, Kernel Tuning, Btrfs & Immutable Image*) + DOCX hitam-transparan & audit CI (`AVOM-78`..`AVOM-79`) | **Done** (`1b7dfd6`) |

---

## 2. Rancangan Struktur Direktori Baru (`os/`)

Seluruh artefak fondasi OS Fase 4A ditempatkan terpisah agar rapi dan modular:

```text
avom/
├── os/
│   ├── Containerfile                  # Definisi rootfs immutable berbasis OCI / bootc
│   ├── systemd/                       # Hardened systemd service units (avom-core, avom-broker, avom-guard-audit)
│   ├── kernel/                        # 99-avom-performance.conf, zram-generator.conf, 60-avom-io-scheduler.rules
│   ├── storage/                       # btrfs-layout.toml (skema subvolume @, @home, @avom-snapshots, @avom-guard-state)
│   ├── iso/                           # Konfigurasi bootloader UEFI Astral Violet, build_iso.sh, panduan VirtualBox EFI
│   ├── avom_os/                       # Validator & engine Python (image.py, kernel_profile.py, btrfs.py, cli.py)
│   └── tests/                         # Unit & integration test (test_os.py)
└── tests/
    └── sprint5_os_demo.sh             # Demo E2E Fase 4A (Containerfile + Kernel + Btrfs + ISO staging + avom-guard)
```

---

## 3. Peta Lanjutan (Fase 4B & Fase 5)

- **Fase 4B — Epic [`AVOM-62`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-62) (Sprint 6):**
  - Dukungan aplikasi kreator & game lokal (**Vulkan / DXVK / Proton / Wine**) terisolasi dalam sandbox + Auto-Unload `cgroups v2` (dengan mematuhi batas realistis game *kernel anti-cheat*).
  - Manajemen driver GPU/DRM/KMS (VirtualBox VMSVGA, VirGL, host AMD/Intel/NVIDIA) & Wayland display stack.
  - **Full Red-Team Audit** gabungan seluruh lapisan OS + penulisan **Kurikulum Modul 07**.
- **Fase 5 — Distribusi & Produk Rilis:**
  - *OTA Atomic Update*, *Code Signing* & *Secure Boot* (MOK/DB keys), dokumentasi lisensi open-core, strategi komersialisasi, & **Kurikulum Modul 08**.

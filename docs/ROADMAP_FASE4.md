# Roadmap Fase 4 — Immutable OS, Kernel Tuning, Btrfs & Bootable ISO

Setelah **4/4 Sprint Prototipe AVOM OS** pada [Roadmap 2 Bulan](ROADMAP_2MONTHS.md) selesai 100% (`guard/`, `proxy/`, `core/`, `broker/`, `shell/`, serta Kurikulum Modul 01–05), Fase 4 mengangkat seluruh komponen userspace tersebut menjadi **arsitektur sistem operasi penuh** yang *immutable*, cepat, dapat melakukan *atomic rollback* tingkat sistem, dan siap dibangun menjadi ISO bootable untuk VirtualBox EFI maupun perangkat keras nyata.

- **Jira Board:** `https://abdurrahimworkspace.atlassian.net/jira/software/projects/AVOM/boards/2`
- **Epic Fase 4A (Selesai — Sprint 5):** [`AVOM-61`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-61) — **Done** (*Immutable OS Image, Kernel Tuning, Btrfs & Bootable ISO*)
- **Epic Fase 4B (Selesai — Sprint 6):** [`AVOM-62`](https://abdurrahimworkspace.atlassian.net/browse/AVOM-62) — **Done** (*App/Gaming Compatibility Proton/Wine, Driver GPU/Wayland & Full Red-Team*)
- **Status Fase 4:** **Selesai 100% (`Sprint 5 id=8` & `Sprint 6 id=9` closed)** · **10/10 Story & Task (`58/58 Story Points`) + 24/24 Subtask Done**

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

## 2. Rekap Sprint 6 (`AVOM-62`, Sprint ID `9` — Selesai 5/5 Done)

| Key | Tipe | Poin | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- | :--- | :--- |
| `AVOM-80` | Story | 8 | **Sandbox Kompatibilitas Aplikasi & Gaming (`Proton`/`Wine`/`DXVK`)** + blokir AI di *kernel anti-cheat* & handoff Anti-Lag (`AVOM-81`..`AVOM-83`) | **Done** (`f8356b6`) |
| `AVOM-84` | Story | 5 | **Manajemen Driver GPU/DRM/KMS & Wayland** (`amd_radv`, `intel_anv`, `nvidia_open`, `virtualbox_vmsvga`, `virtio_virgl`, `software_fallback`) (`AVOM-85`..`AVOM-86`) | **Done** (`92d4346`) |
| `AVOM-87` | Story | 8 | **10-Vector Full Cross-Layer Red-Team Audit** melintasi Guard + Proxy + Core + Broker + Shell + OS/Btrfs/Compat (`AVOM-88`..`AVOM-90`) | **Done** (`f86fdf8`) |
| `AVOM-91` | Task | 5 | **Integrasi CLI Fase 4B, Containerfile/ISO Sync, Sprint 6 Demo (`tests/sprint6_compat_redteam_demo.sh`) & CI** (`AVOM-92`..`AVOM-93`) | **Done** (`a8496c9`) |
| `AVOM-94` | Task | 3 | **Kurikulum Modul 07** (*App/Gaming Compatibility, Driver GPU & Full Red-Teaming*) + DOCX hitam-transparan & audit CI (`AVOM-95`..`AVOM-96`) | **Done** (`7288760`) |

---

## 3. Struktur Direktori Penuh (`os/`)

Seluruh artefak fondasi OS Fase 4A & 4B tersusun modular dan tervalidasi di Linux & CI:

```text
avom/
├── os/
│   ├── Containerfile                  # Definisi rootfs immutable berbasis OCI / bootc (+ compat & drivers)
│   ├── systemd/                       # Hardened systemd service units (avom-core, avom-broker, avom-guard-audit)
│   ├── kernel/                        # 99-avom-performance.conf, zram-generator.conf, 60-avom-io-scheduler.rules
│   ├── storage/                       # btrfs-layout.toml (skema subvolume @, @home, @avom-snapshots, @avom-guard-state)
│   ├── iso/                           # Konfigurasi bootloader UEFI Astral Violet, build_iso.sh, panduan VirtualBox EFI
│   ├── compat/                        # app-profiles.toml (Proton/Wine/DXVK, native creator, anti-cheat block)
│   ├── drivers/                       # gpu-profiles.toml (AMD/Intel/NVIDIA/VMSVGA/VirGL/Software fallback)
│   ├── avom_os/                       # Validator & engine Python (image.py, kernel_profile.py, btrfs.py, compat.py, drivers.py, redteam.py, cli.py)
│   └── tests/                         # Unit & integration test (test_os.py, test_compat_drivers.py)
└── tests/
    ├── sprint5_os_demo.sh             # Demo E2E Fase 4A (Containerfile + Kernel + Btrfs + ISO staging + avom-guard)
    └── sprint6_compat_redteam_demo.sh # Demo E2E Fase 4B (Compat + Drivers + 10/10 Full Red-Team Audit)
```

---

## 4. Peta Lanjutan — Fase 5 (Siap Dimulai)

- **Fase 4A (`AVOM-61`) & Fase 4B (`AVOM-62`) Selesai 100%.**
- **Fase 5 — Distribusi & Produk Rilis (Modul 08):**
  - *OTA Atomic Update*, *Code Signing* & *Secure Boot* (MOK/DB keys), dokumentasi lisensi open-core, strategi komersialisasi, & **Kurikulum Modul 08**.

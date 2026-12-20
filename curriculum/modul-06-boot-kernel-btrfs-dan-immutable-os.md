# Modul 06: Boot Process, Kernel Tuning, Btrfs, & Immutable OS Image

**Fase:** 4A (`os/` — Immutable `bootc`, Kernel Profile ala CachyOS, Btrfs Snapshot, & UEFI ISO)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01–05, WSL2 Ubuntu, Windows PowerShell (Rust `cargo`), Python 3.12+, dan binary `/home/alim/.local/bin/avom-guard` (opsional: Oracle VirtualBox untuk uji ISO EFI).

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Perjalanan Boot Modern: UEFI GPT → GRUB2 → Kernel → `systemd` Hardening
Ketika tombol daya ditekan, sistem operasi tidak langsung masuk ke desktop atau agen AI. Ada rantai kepercayaan yang harus dijaga sejak awal:
1. **Firmware UEFI → Bootloader (`os/iso/grub.cfg`):** Membaca partisi EFI (`FAT32`/GPT), memuat `vmlinuz` + `initramfs.img`, serta meneruskan parameter kernel keamanan wajib seperti `lsm=landlock,lockdown,yama,integrity,apparmor` dan subvolume root `rootflags=subvol=@,compress=zstd:1,noatime`.
2. **Kernel Linux → PID 1 (`systemd`):** Menyalakan seluruh layanan dasar OS. Pada OS AI-native, kesalahan fatal pemula adalah menjalankan daemon AI sebagai `root` tanpa pembatasan.
3. **Hardening Layanan (`os/systemd/*.service`):** `avom-core.service`, `avom-broker.service`, dan `avom-guard-audit.service` diwajibkan berjalan sebagai user non-privilese `User=avom-agent` dengan pengunci kernel `NoNewPrivileges=yes`, `ProtectSystem=strict`, `CapabilityBoundingSet=` (kosong), serta `ReadWritePaths=` sempit agar layanan yang terkompromi tidak bisa menulis ke `/usr`, `/etc`, maupun direktori snapshot.

### 1.2 Tuning Kernel Responsif ala CachyOS tanpa Melemahkan Keamanan
Janji **AVOM OS** adalah terasa sangat cepat (*anti-ngelag*) saat desktop, gaming lokal, maupun editing berat—tanpa mengorbankan keamanan:
- **Memori & ZRAM (`zram-generator.conf`):** Mengaktifkan swap terkompresi `zstd` di RAM dengan prioritas tinggi dan `vm.swappiness = 100` agar halaman memori dingin langsung dikompres cepat daripada membekukan aplikasi aktif, dibarengi pembatasan *dirty page* (`vm.dirty_bytes`) agar *frame-time* stabil dan `vm.max_map_count = 1048576` untuk game modern (Proton/DXVK).
- **Scheduler Jaringan & I/O (`60-avom-io-scheduler.rules`):** Memakai `fq + bbr` di jaringan, `none` untuk NVMe, `mq-deadline` untuk SSD/VM virtio, dan `bfq` untuk HDD mekanikal **tanpa satu pun** hook `RUN+=` shell liar di aturan `udev`.
- **Auditor Fail-Closed (`kernel_profile.py`):** Menolak profil apa pun yang mencoba menurunkan `kernel.kptr_restrict = 2`, `kernel.dmesg_restrict = 1`, `kernel.randomize_va_space = 2`, `kernel.yama.ptrace_scope >= 1`, atau membuka `kernel.unprivileged_bpf_disabled = 0`.

### 1.3 Immutable RootFS (`bootc`) & Btrfs Atomic Snapshot Engine
Mengapa OS AI modern tidak boleh menaruh biner sistem di direktori yang bebas diubah seenaknya?
- **Immutable OCI Containerfile (`os/Containerfile`):** Memaketkan seluruh `/usr/bin/avom-guard`, `/usr/lib/avom/`, unit `systemd`, dan profil kernel di atas basis `fedora-bootc` dengan label `com.avom.rootfs.immutable="true"`. Sistem user biasa hanya bekerja di `/home` atau workspace proyek, sementara biner sistem inti bersifat *read-only*.
- **Subvolume Btrfs (`os/storage/btrfs-layout.toml`):** Memisahkan `@` (`/`), `@home` (`/home`), `@var-log` (`/var/log`), `@avom-snapshots` (`/.avom-snapshots`), dan `@avom-guard-state` (`/var/lib/avom/guard-state`).
- **Isolasi Anti-Tamper Ganda (`btrfs.py` + `avom-guard`):** Sebelum mutasi root atau home, mesin membuat snapshot *read-only* pra-mutasi. Apabila pembaruan sistem rusak, `rollback_to` memulihkan tree secara atomik dan bit-exact. Sementara itu, agen AI **dilarang keras** menghapus snapshot (`BtrfsSecurityError`) dan diblokir langsung oleh Linux **Landlock LSM** ketika mencoba menyentuh direktori snapshot dari dalam sesi `avom-guard`.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 06
Setelah menuntaskan Modul 06, kamu membuktikan secara langsung di terminal bahwa:
1. `os/Containerfile` berbasis `bootc` dan 3 unit `systemd` lolos audit keamanan *fail-closed* serta menghasilkan manifest SHA-256 deterministik.
2. Auditor profil kernel menolak parameter sysctl yang melemahkan keamanan dan membaca kapabilitas `x86-64-v3`, `/proc/sys`, serta syscall Linux Landlock ABI pada host/WSL2.
3. Engine Btrfs memulihkan mutasi rusak secara bit-exact, menolak penghapusan snapshot oleh agen AI, dan `avom-guard` memblokir akses ke folder snapshot lewat Landlock (`PermissionError`).
4. Pipeline `os/iso/build_iso.sh --mode stage` dan `tests/sprint5_os_demo.sh` berjalan sukses penuh.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | `cargo test`, build binary Linux musl di `guard/`, Git, dan ekspor `.docx`. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** Lab 6.1–6.4 (`avom_os`, `os/tests`, `build_iso.sh`, dan `sprint5_os_demo.sh`). |
| **Opsional · Oracle VirtualBox EFI** | VirtualBox VM (`Ubuntu 25.04` / EFI) | Pengaturan VM | Uji booting file `.iso` setelah paket `xorriso grub-efi-amd64-bin mtools` terpasang. |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 6.1)

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"
ls -la /home/alim/.local/bin/avom-guard os/Containerfile os/storage/btrfs-layout.toml
```

---

### Lab 6.1 — Audit Immutable `Containerfile`, `systemd` Hardening, & Manifest SHA-256

**Tujuan Praktikum:** Memastikan definisi image `bootc`, ketiga service `systemd`, dan checksum seluruh file inti AVOM valid serta kebal terhadap celah privilese root/sudo liar.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os audit-image --manifest-out /tmp/avom-image-manifest.json
head -n 25 /tmp/avom-image-manifest.json
```

**Output yang Harus Muncul:**
- JSON memperlihatkan `"containerfile_base": "quay.io/fedora/fedora-bootc:41"`, `"immutable_label": true`, `"unprivileged_user": "avom-agent"`, dan `"passed": true` untuk `avom-core.service`, `avom-broker.service`, dan `avom-guard-audit.service`.
- Hash 64-hex `manifest_sha256` tercatat di `/tmp/avom-image-manifest.json`.

**Troubleshooting Cepat:**
- Jika muncul `ImageValidationError`, baca pesan kolom tepatnya (misalnya `NoNewPrivileges` atau `ReadWritePaths` yang terlalu lebar) — validator memang didesain *fail-closed*.

---

### Lab 6.2 — Audit Profil Kernel ala CachyOS & Probe Linux/WSL2

**Tujuan Praktikum:** Memverifikasi profil `sysctl`, `zram`, dan `udev` lolos audit keamanan sekaligus memeriksa kapabilitas CPU `x86-64-v3` serta Landlock ABI kernel Linux yang sedang berjalan.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os audit-kernel
```

**Output yang Harus Muncul:**
- `"bundle_audit"` menampilkan `"security_invariants_verified": true`, `"compression_algorithm": "zstd"`, dan `"no_shell_hooks": true`.
- `"host_probe"` menampilkan `"kernel_release"`, status `"x86_64_v3_supported"`, serta `"landlock_lsm_active": true` (beserta `landlock_abi >= 1`).

**Troubleshooting Cepat:**
- Di WSL2 standar, `sched_ext_available` bernilai `false` dan `/sys/kernel/security/lsm` mungkin belum ter-mount (`securityfs_mounted: false`). Hal ini normal karena `probe_host_kernel` langsung mengecek syscall `landlock_create_ruleset` untuk memverifikasi Landlock ABI aktif.

---

### Lab 6.3 — Simulasi Atomic Rollback Btrfs & Blokir Snapshot oleh `avom-guard`

**Tujuan Praktikum:** Menyaksikan pemulihan bit-exact atas mutasi rusak pada subvolume `@`, penolakan perintah hapus snapshot oleh agen AI, serta pembuktian langsung bahwa `avom-guard` memblokir sesi AI yang mencoba menyentuh direktori snapshot di level kernel.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os btrfs-demo --guard-bin /home/alim/.local/bin/avom-guard
```

**Output yang Harus Muncul:**
- JSON menampilkan semua flag keamanan bernilai `true`: `"rollback_bit_exact": true`, `"ai_snapshot_delete_blocked": true`, `"blocked_snapshot_delete": true`, `"blocked_snapshot_write": true`, `"snapshot_intact": true`, dan `"guard_audit_valid": true`.

**Troubleshooting Cepat:**
- Pastikan binary Linux `avom-guard` tersedia di `/home/alim/.local/bin/avom-guard` (hasil `cargo build --release --target x86_64-unknown-linux-musl` dari PowerShell).

---

### Lab 6.4 — Staging UEFI ISO, Verifikasi Checksum, & Suite Penuh Sprint 5

**Tujuan Praktikum:** Membangun pohon file media bootable UEFI bertema Continuum Gate × Astral Violet, memvalidasi `SHA256SUMS`, dan menjalankan seluruh unit test + demo Fase 4A dalam satu perintah.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom

# 1. Jalankan staging tree ISO + verifikasi checksum deterministik
bash os/iso/build_iso.sh --mode stage --guard-bin /home/alim/.local/bin/avom-guard --output-dir /tmp/avom-iso-lab

# 2. Jalankan suite integrasi lengkap Sprint 5 (8 unit test + 4 demo end-to-end)
bash tests/sprint5_os_demo.sh /home/alim/.local/bin/avom-guard
```

*(Opsional untuk membuat file `.iso` utuh siap pasang ke Drive Optik VirtualBox EFI:)*

```bash
# [Terminal 2 · WSL2 Ubuntu / Ubuntu 25.04 VM]
sudo apt update && sudo apt install -y xorriso grub-efi-amd64-bin mtools
bash os/iso/build_iso.sh --mode iso --guard-bin /home/alim/.local/bin/avom-guard --output-dir /tmp/avom-iso-lab
```

**Output yang Harus Muncul:**
- Perintah 1 menghasilkan `/tmp/avom-iso-lab/iso-root/avom/SHA256SUMS` terverifikasi lengkap (termasuk `EFI/BOOT/grub.cfg`, `avom/bin/avom-guard`, dan aset `avom/brand/`).
- Perintah 2 diakhiri dengan `Ran 8 tests ... OK`, `PASS [2]`–`PASS [5]`, dan baris `ALL SPRINT 5 OS IMAGE, KERNEL, BTRFS & ISO PIPELINE TESTS PASSED`.

---

### Checklist Kelulusan Modul 06
- [ ] `python3 -m avom_os audit-image` lolos 100% dan menolak unit `systemd` atau `Containerfile` yang dimanipulasi privilesenya.
- [ ] `python3 -m avom_os audit-kernel` memverifikasi invarian keamanan `sysctl`, `zram zstd`, dan aturan I/O tanpa hook eksekusi.
- [ ] `python3 -m avom_os btrfs-demo` mengembalikan `rollback_bit_exact: true`, memblokir penghapusan snapshot oleh agen AI, dan lolos isolasi `avom-guard`.
- [ ] `bash tests/sprint5_os_demo.sh` lulus seluruh 8 unit test dan verifikasi `SHA256SUMS` media UEFI ISO.
- [ ] Siap melangkah ke **Modul 07 (Fase 4B)** untuk kompatibilitas aplikasi/gaming (**Proton/Wine/Vulkan**), manajemen driver GPU/Wayland, dan *Full Red-Teaming*.

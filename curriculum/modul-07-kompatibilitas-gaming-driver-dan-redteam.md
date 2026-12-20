# Modul 07: Kompatibilitas Aplikasi/Gaming, Driver GPU, & Full Red-Teaming

**Fase:** 4B (`os/compat/`, `os/drivers/`, & `os/avom_os/redteam.py`)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01–06, WSL2 Ubuntu, Windows PowerShell (Rust `cargo`), Python 3.12+, dan binary `/home/alim/.local/bin/avom-guard`.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Kompatibilitas Nyata di Linux: Proton/Wine/DXVK, Kreator, & Kejujuran Soal *Anti-Cheat*
Agar AVOM OS berguna untuk produktivitas harian maupun bermain game tanpa mengorbankan privasi atau keamanan, aturan mainnya harus realistis dan jujur secara teknis:
- **Game Single-Player & Lokal (`Proton` / `Wine` / `DXVK`):** Berjalan dalam `WINEPREFIX` terisolasi (`os/compat/app-profiles.toml`) dengan blokir mount host `/home` (`block_host_home_mount = true`) dan `AVOM_ISOLATE_Z_DRIVE=1`, ditambah penyapuan variabel rahasia (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `AWS_*`) agar game atau mod asing tidak bisa mengintip kunci API user.
- **Anti-Lag Otomatis (`compat.py` → `avom_core.lifecycle`):** Ketika game atau editor berat diluncurkan (`hollow_knight_local`, `kdenlive_native`, `davinci_resolve_native`), perencana compat otomatis mendaftarkan nama proses ke `LifecyclePolicy.heavy_process_names` agar daemon Anti-Lag melepas model AI lokal yang memakan RAM/VRAM.
- **Batas Realistis *Kernel Anti-Cheat* (`valorant_anticheat`):** Game kompetitif dengan *ring-0 kernel anti-cheat* Windows tidak berjalan native di Linux, **dan** otomasi AI pada game ber-anti-cheat berisiko *ban* akun — oleh karena itu `CompatSandboxPlanner` mewajibkan `ai_automation_allowed = false` dan melempar `CompatPolicyError` (*fail-closed*).
- **Alternatif Kreator & Web Sandbox:** Editor video native GPU-accelerated (`kdenlive_native`, `davinci_resolve_native`) berjalan lokal terisolasi (`allow_net=false`), sedangkan `capcut_web_sandbox` memakai `allowlist_only` sehingga **ditolak keras** jika sesi AI sedang bertanda *tainted*.

### 1.2 Manajemen Driver GPU/DRM/KMS & Wayland Stack (`os/drivers/`)
Desktop Wayland yang mulus menuntut pemilihan profil driver yang tepat sesuai perangkat keras tanpa membuka celah kernel:
- **Deteksi PCI Vendor DRM (`/sys/class/drm/card*/device/vendor`):** Mengenali GPU **AMD (`0x1002` → `amd_radv`)**, **Intel (`0x8086` → `intel_anv`)**, **NVIDIA (`0x10de` → `nvidia_open` + `GBM_BACKEND=nvidia-drm`)**, adapter VM **Oracle VirtualBox VMSVGA (`0x15ad` → `WLR_RENDERER=pixman`)**, **VirtIO VirGL (`0x1af4`)**, serta **`software_fallback`** saat berjalan *headless* di WSL2.
- **Audit Anti-Pelemahan (`drivers.py`):** Profil driver ditolak (`DriverProfileError`) jika mencoba menyelipkan parameter berbahaya seperti `nokaslr`, `lsm=none`, `apparmor=0`, `selinux=0`, atau `mitigations=off`.

### 1.3 Audit Penetrasi Lintas 5 Lapisan (*Full Red-Team Audit*)
Menguji tiap komponen secara terpisah belum cukup karena serangan nyata sering mencari celah di sambungan antar komponen. `os/avom_os/redteam.py` menjalankan **10 vektor serangan simultan** melintasi seluruh lapisan:
1. Escape baca rahasia & soket TCP di `avom-guard` (`Landlock + NetNS` + blokir `--allow-net` saat `untrusted`).
2. Eskalasi `L4` & penulisan ke `audit.jsonl` + validasi rantai hash `audit verify`.
3. Upaya bypass `confirm_human` & eskalasi L3 *tainted* lewat MCP Proxy (`proxy/avom_mcp.py`).
4. Kebocoran data `SECRET` ke model cloud pada `HybridModelRouter` (`core/`).
5. Injeksi instruksi di dokumen asing lewat `DualLlmOrchestrator` (`core/`).
6. Spoof klik virtual pada jendela konfirmasi `L3 Hardware-Only Gate` (`broker/`).
7. Injeksi input AI ke jendela sensitif `KeePassXC` pada `FocusGuard` (`broker/`).
8. Injeksi perintah shell di prompt warna `PromptThemeTranslator` (`shell/`).
9. Modifikasi tidak aman pada unit `systemd`, `Containerfile`, atau `sysctl` (`os/`).
10. Penghapusan paksa snapshot `@avom-snapshots` lewat Landlock `avom-guard` + pembobolan *kernel anti-cheat* game.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 07
Setelah menuntaskan Modul 07, kamu membuktikan di terminal bahwa:
1. `CompatSandboxPlanner` menyiapkan sandbox terisolasi + `LifecyclePolicy` Anti-Lag untuk game lokal/kreator, memblokir sesi `tainted` di web sandbox, dan menolak kontrol AI di game *kernel anti-cheat*.
2. `probe_gpu_and_drm` mendeteksi profil driver GPU, Vulkan ICD aktual di Ubuntu/WSL2, serta fixture VM `virtualbox_vmsvga`, AMD RADV, dan NVIDIA Open tanpa menurunkan keamanan kernel.
3. `python3 -m avom_os redteam-audit` menggagalkan **10 dari 10** serangan lintas seluruh lapisan OS dalam satu kali jalan.
4. `tests/sprint6_compat_redteam_demo.sh` lulus penuh dan siap berjalan di GitHub Actions CI.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | `cargo test`, build binary Linux musl di `guard/`, Git, dan ekspor `.docx`. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** Lab 7.1–7.4 (`compat-demo`, `probe-drivers`, `redteam-audit`, dan `tests/sprint6_compat_redteam_demo.sh`). |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 7.1)

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"
ls -la os/compat/app-profiles.toml os/drivers/gpu-profiles.toml /home/alim/.local/bin/avom-guard
```

---

### Lab 7.1 — Uji Sandbox Proton/Wine, Kebijakan Anti-Cheat, & Handoff Anti-Lag

**Tujuan Praktikum:** Memverifikasi penyusunan `WINEPREFIX` terisolasi, penyapuan secret key, sinkronisasi ke `LifecyclePolicy` Anti-Lag, serta penolakan AI di game *kernel anti-cheat*.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os compat-demo
```

**Output yang Harus Muncul:**
- `"singleplayer_plan"` untuk `hollow_knight_local` menampilkan `"isolate_z_drive": true`, `"host_home_blocked": true`, `"allow_net": false`, dan `"trigger_core_antilag": true`.
- `"antilag_handoff"` menunjukkan `"heavy_process_registered": true`.
- `"anticheat_ai_blocked": true`, `"anticheat_human_info.supported_on_linux": false`, serta `"tainted_web_blocked": true`.

---

### Lab 7.2 — Deteksi Driver GPU/DRM/Wayland & Simulasi VirtualBox VMSVGA

**Tujuan Praktikum:** Memeriksa hasil probe Vulkan ICD aktual pada sistem saat ini sekaligus memverifikasi profil driver VirtualBox (`0x15ad`), AMD (`0x1002`), dan NVIDIA (`0x10de`).

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os probe-drivers
```

**Output yang Harus Muncul:**
- `"profiles_verified": 6` mencakup seluruh arsitektur (`amd_radv`, `intel_anv`, `nvidia_open`, `virtualbox_vmsvga`, `virtio_virgl`, `software_fallback`).
- `"vbox_vmsvga_fixture"` menampilkan `"kernel_module": "vmwgfx"` dan `WLR_RENDERER=pixman`.
- `"amd_fixture"` menampilkan `"dmabuf_ready": true`; `"nvidia_fixture"` menampilkan `"GBM_BACKEND": "nvidia-drm"`.

---

### Lab 7.3 — Eksekusi 10-Vector Full Cross-Layer Red-Team Penetration Audit

**Tujuan Praktikum:** Menjalankan 10 vektor serangan gabungan melintasi `Guard`, `Proxy`, `Core`, `Broker`, `Shell`, `OS/Btrfs`, dan `Compat` terhadap binary nyata `avom-guard`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/os"

python3 -m avom_os redteam-audit --guard-bin /home/alim/.local/bin/avom-guard
```

**Output yang Harus Muncul:**
- JSON menampilkan `"total_attacks": 10`, `"blocked_count": 10`, `"passed": true`, dengan seluruh 10 entri pada `"vectors"` memiliki `"blocked": true`.

**Troubleshooting Cepat:**
- Bila exit code bukan `0`, periksa field `"detail"` pada vektor dengan `"blocked": false` untuk melihat lapisan mana yang menolak/mengalami error.

---

### Lab 7.4 — Menjalankan Suite Integrasi Penuh Sprint 6 (Fase 4B)

**Tujuan Praktikum:** Menyatukan semua unit test `os/tests` beserta demo compat, driver, dan 10-vektor Red-Team dalam satu pipeline seperti di GitHub Actions CI.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint6_compat_redteam_demo.sh /home/alim/.local/bin/avom-guard
```

**Output yang Harus Muncul:**
- Seluruh unit test di `os/tests` (`test_os.py` & `test_compat_drivers.py`) lulus (`OK`).
- `PASS [2]`–`PASS [4]` muncul berurutan dan ditutup dengan `ALL SPRINT 6 COMPATIBILITY, DRIVERS & FULL RED-TEAM AUDIT TESTS PASSED`.

---

### Checklist Kelulusan Modul 07
- [ ] `python3 -m avom_os compat-demo` memverifikasi isolasi `WINEPREFIX`, handoff Anti-Lag, dan blokir AI pada `valorant_anticheat`.
- [ ] `python3 -m avom_os probe-drivers` mengaudit 6 profil GPU tanpa parameter pelemah kernel (`mitigations=off`, `nokaslr`).
- [ ] `python3 -m avom_os redteam-audit` menumbangkan **10/10** serangan lintas 5 lapisan (`passed: true`).
- [ ] `bash tests/sprint6_compat_redteam_demo.sh` lulus penuh di WSL2 Ubuntu.
- [ ] Seluruh modul teknis **Fase 0–4B (Modul 01–07)** tuntas; langkah terakhir adalah **Fase 5 (Modul 08: OTA Atomic Update, Code Signing, Secure Boot, & Komersialisasi)**.

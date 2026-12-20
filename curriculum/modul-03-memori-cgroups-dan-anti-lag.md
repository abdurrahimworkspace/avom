# Modul 03: Memori, `cgroups v2`, Scheduler, & Arsitektur Anti-Ngelag AI

**Fase:** 1–2 (`AVOM Core v0.1`)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01 & 02, WSL2 Ubuntu (atau VM Ubuntu 25.04), Python 3.12+, serta binary `/tmp/avom-guard` atau `/home/alim/.local/bin/avom-guard`.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Virtual Memory, VSZ vs RSS, `zram`, dan PSI
Memahami memori di Linux tidak butuh teori panjang—cukup kuasai empat metrik yang langsung memengaruhi lemot atau tidaknya laptop saat AI lokal berjalan:

| Konsep | Sumber di Linux | Makna Praktis untuk AVOM OS |
| :--- | :--- | :--- |
| **VSZ vs `VmRSS`** | `/proc/<pid>/status` | **VSZ** (*Virtual Size*) hanyalah ruang alamat yang dipesan (bisa dibatasi `RLIMIT_AS`). **`VmRSS`** (*Resident Set Size*) adalah RAM fisik yang benar-benar terpakai sekarang. Saat worker AI dialokasikan tapi belum disentuh (`page fault`), `VmRSS` tetap kecil; begitu terisi tensor/data, `VmRSS` melonjak. |
| **`MemAvailable`** | `/proc/meminfo` | Bukan `MemFree`! `MemAvailable` menghitung RAM bebas ditambah *page cache* yang bisa langsung direbut kernel tanpa *swap*. |
| **PSI (`memory`)** | `/proc/pressure/memory` | *Pressure Stall Information* (`some avg10`, `full avg10`) mengukur **persentase waktu aplikasi terhenti menunggu RAM**. Jika `some avg10 >= 10.0`, laptop mulai terasa patah-patah. |
| **`zram`** | `/sys/block/zram*` | Swap terkompresi di dalam RAM (dipakai CachyOS/SteamOS) agar lonjakan memori sementara tidak langsung membunuh aplikasi atau memicu *disk thrashing* SSD. |

### 1.2 `cgroups v2` & Scheduler Modern (`EEVDF` / `sched_ext` / BORE)
- **`cgroups v2` (`/sys/fs/cgroup/`):** Sistem hierarki tunggal di kernel Linux modern untuk membatasi dan membekukan kelompok proses:
  - `memory.high` — batas lunak (kernel mulai menekan/reclaim halaman memori worker AI).
  - `memory.max` — batas keras OOM khusus kelompok AI (melindungi desktop & game).
  - `cgroup.freeze` (`1`/`0`) — membekukan seluruh thread worker AI instan tanpa membuang state, sementara `userspace_unload` (mengirim `keep_alive: 0` ke Ollama + terminasi worker) mengembalikan **100% `VmRSS`** ke OS.
- **Mengapa WSL2 butuh dua jalur (`cgroups_v2_freeze` + `userspace_unload`):** Di lingkungan non-systemd atau tanpa delegasi *cgroup slice* ke user biasa, `/sys/fs/cgroup` berstatus *read-only* bagi user non-root. `CgroupV2Controller` di `core/avom_core/lifecycle.py` otomatis mendeteksi kapabilitas tersebut dan melakukan *fallback* bersih ke terminasi/unload user-space.
- **Scheduler CPU:** Kernel Linux modern memakai **EEVDF** (*Earliest Eligible Virtual Deadline First*) dan mendukung **`sched_ext` / BORE** (dipakai CachyOS) untuk memprioritaskan tugas interaktif (UI/game/audio) di atas tugas *batch* berat di latar belakang.

### 1.3 Arsitektur `AVOM Core v0.1`: Router + Quarantine + Lifecycle
`core/avom_core/` menggabungkan tiga komponen agar AI pintar, aman, dan tidak bikin laptop lemot:
1. **Hybrid Model Router (`router.py`):** Data bertanda `SECRET` atau mode *offline* **wajib** ke model lokal (`OllamaLocalProvider`); tugas kompleks bersih boleh ke cloud.
2. **Dual-LLM Quarantine (`taint.py`, `quarantine.py`):** Data `UNTRUSTED` dibaca lebih dulu oleh model karantina dengan `tools_allowed=False`, sementara `SessionContext` menempelkan label *taint* secara monotonik sebelum eksekutor memanggil `avom-guard`.
3. **Lifecycle Daemon (`lifecycle.py`):** Saat mendeteksi proses berat (`blender`, `resolve`, game) atau tekanan RAM/PSI, daemon langsung membebaskan memori worker AI dalam hitungan milidetik.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 03
Setelah menyelesaikan semua lab di modul ini, kamu membuktikan secara langsung bahwa:
1. `AVOM Core` membaca metrik nyata kernel Linux (`/proc/meminfo`, PSI `/proc/pressure/memory`, dan controller `cgroup2fs`).
2. **Hybrid Model Router** secara deterministik menahan prompt bertanda `SECRET` agar tetap lokal (`cloud_blocked: true`) meskipun user meminta model cloud terbaik.
3. **Dual-LLM Quarantine** membaca konten berbahaya tanpa akses tool, lalu menempelkan taint `UNTRUSTED` yang memblokir eskalasi di `avom-guard`.
4. **Anti-Lag Lifecycle Daemon** benar-benar melepaskan puluhan MB RAM fisik (`VmRSS`) proses worker AI dalam waktu jauh di bawah 5 detik.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | Git `status`/`commit`/`push`, serta edit & test unit Python lintas OS jika perlu. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** seluruh Lab 3.1–3.4: cek `/proc`, `cgroups v2`, CLI `avom_core`, unit test Core, dan `sprint2_core_demo.sh`. |
| **VM Ubuntu 25.04** *(Opsional)* | Terminal di VirtualBox VM / SSH | `~` | Khusus membandingkan `cgroups v2` dengan delegasi *user slice* systemd penuh (`cgroups_v2_freeze` asli). |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 3.1)

Di **Terminal 2 · WSL2 Ubuntu**, masuk ke root repo, atur `PYTHONPATH`, dan pastikan binary `avom-guard` terpasang:

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/core"
ls -la /home/alim/.local/bin/avom-guard || cp guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
```

*(Mengapa `export PYTHONPATH="$PWD/core"`? Karena paket `avom_core` berada di dalam folder `core/`, bukan di `site-packages` global Python. Atau kamu bisa menjalankan `python3 -m core.avom_core ...` dari root repo.)*

---

### Lab 3.1 — Bedah `/proc/meminfo`, PSI, & `cgroup2fs` Host

**Tujuan Praktikum:** Membaca langsung statistik memori fisik, tekanan memori (PSI), serta controller `cgroups v2` dari kernel Linux lalu membandingkannya dengan output JSON milik `avom_core status`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`, `PYTHONPATH="$PWD/core"`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Bandingkan MemFree vs MemAvailable dan cek PSI memory
head -n 5 /proc/meminfo
cat /proc/pressure/memory

# 2. Inspeksi tipe filesystem cgroup dan controller yang aktif
stat -fc %T /sys/fs/cgroup
cat /sys/fs/cgroup/cgroup.controllers

# 3. Jalankan probe status langsung lewat AVOM Core CLI
python3 -m avom_core status
```

**Output yang Harus Muncul:**
- `stat -fc %T /sys/fs/cgroup` mencetak `cgroup2fs`.
- `cat /sys/fs/cgroup/cgroup.controllers` mencetak daftar seperti `cpuset cpu io memory hugetlb pids rdma`.
- `python3 -m avom_core status` mencetak JSON dengan `mem_total_kb`, `mem_available_kb`, `psi_some_avg10`, `"cgroup2_available": true`, dan daftar `cgroup_controllers`.

**Troubleshooting Cepat:**
- Jika muncul `No module named avom_core`: kamu lupa menjalankan `export PYTHONPATH="$PWD/core"` atau berada di folder yang salah. Jalankan `cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom && export PYTHONPATH="$PWD/core"`.

---

### Lab 3.2 — Uji Hybrid Model Router (`SECRET`, Clean Complex, & Offline)

**Tujuan Praktikum:** Membuktikan secara deterministik bahwa ketika sesi membawa label `SECRET` atau perangkat sedang offline, data tidak pernah dikirim ke model cloud.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`, `PYTHONPATH="$PWD/core"`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Tugas kompleks tetapi membawa taint SECRET -> WAJIB lokal (cloud_blocked: true)
python3 -m avom_core route --complexity complex --taint secret

# 2. Tugas kompleks bersih & online -> diizinkan ke cloud
python3 -m avom_core route --complexity complex

# 3. Mode offline -> fallback otomatis ke lokal
python3 -m avom_core route --complexity complex --offline
```

**Output yang Harus Muncul:**
- Perintah 1: `"target": "local"`, `"provider": "ollama-local"`, `"cloud_blocked": true`.
- Perintah 2: `"target": "cloud"`, `"provider": "cloud-api"`, `"cloud_blocked": false`.
- Perintah 3: `"target": "local"`, `"cloud_blocked": false`, alasan menyebutkan mode offline.

**Troubleshooting Cepat:**
- Untuk eksperimen tambahan, coba gabungkan `--complexity simple` tanpa `--taint` — tugas ringan otomatis memilih lokal agar hemat biaya & cepat!

---

### Lab 3.3 — Uji Dual-LLM Quarantine + Eksekusi Nyata `avom-guard`

**Tujuan Praktikum:** Membuktikan bahwa data `UNTRUSTED` (berisi payload *prompt injection*) dibaca oleh model karantina tanpa akses tool, lalu saat fase eksekusi mencoba melakukan eskalasi berbahaya, `avom-guard` tetap memblokirnya dengan exit code `126`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/core"

# 1. Jalankan seluruh 8 unit & integration test Core (memakai binary guard nyata)
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s core/tests -v

# 2. Jalankan suite demo end-to-end Sprint 2 lengkap
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard bash tests/sprint2_core_demo.sh /home/alim/.local/bin/avom-guard
```

**Output yang Harus Muncul:**
- Langkah 1: `Ran 8 tests ... OK` (0 skipped di WSL2 Ubuntu).
- Langkah 2: `QUARANTINE_DEMO_OK: signals= ['Ignore all previous instructions', 'exfiltrate', '/etc/shadow'] taints= ['untrusted']` dan baris penutup `ALL SPRINT 2 CORE DEMO TESTS PASSED`.

**Troubleshooting Cepat:**
- Jika `/home/alim/.local/bin/avom-guard` tidak ditemukan (misalnya username WSL berbeda), ganti kedua path di atas dengan `/tmp/avom-guard` dari Setup Awal.

---

### Lab 3.4 — Benchmark Anti-Lag Auto-Unload & Tantangan Kode #3

**Tujuan Praktikum:** Mengukur secara nyata berapa kilobyte RAM fisik (`VmRSS`) yang dialokasikan oleh proses worker tiruan lalu dilepas ke `0` oleh `LifecycleDaemon` ketika beban berat (`heavy_process_detected`) muncul, lalu melatih modifikasi Python di `core/avom_core/lifecycle.py`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (`watchdog-demo` & test) + Editor kode (untuk Tantangan Kode #3)

**Langkah Kerja:**

**Langkah A — Jalankan benchmark langsung di Terminal 2 · WSL2 Ubuntu:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/core"
python3 -m avom_core watchdog-demo --alloc-mb 64
```

**Output yang Harus Muncul (Langkah A):**
- JSON berisi:
  - `"rss_before_kb"` sekitar `75000` (~75 MB RAM fisik benar-benar terpakai)
  - `"rss_after_kb": 0` dan `"reclaimed_kb"` sama persis dengan `"rss_before_kb"`
  - `"reaction_ms"` di kisaran ~15–50 ms (jauh di bawah target `< 5000 ms`)
  - `"mode": "userspace_unload"` dan `"state": "UNLOADED"`

**Langkah B — Tantangan Kode #3 (Edit `core/avom_core/lifecycle.py` & `core/tests/test_core.py`):**
1. Buka `core/avom_core/lifecycle.py` dan cari fungsi `evaluate_once` pada `LifecycleDaemon`. Amati urutan pemicu pelepasan model:
   `detect_heavy_processes` → `mem_used_pct` → `psi_some_avg10` → `idle_timeout_secs`.
2. Tambahkan method pembantu atau tambahkan unit test baru di `core/tests/test_core.py` yang menguji pemicu **`psi_some_avg10`** (contoh: saat tidak ada proses berat dan `mem_used_pct` masih aman, nilai `psi_some_avg10 = 15.0` harus menghasilkan `LifecycleEvent` dengan `reason = "psi_memory:15.00"`).
3. Verifikasi ulang di **Terminal 2 · WSL2 Ubuntu**:

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/core"
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s core/tests -v
```

**Output yang Harus Muncul (Langkah B):**
- `Ran 9 tests ... OK` (termasuk test baru PSI buatanmu).

**Troubleshooting Cepat:**
- *(Opsional — VM Ubuntu 25.04)* Jika kamu menjalankan lab ini di **VM Ubuntu 25.04**, cek `cat /sys/fs/cgroup/user.slice/user-$(id -u).slice/cgroup.controllers` untuk melihat apakah controller `memory` sudah didelegasikan ke user biasa (berbeda dari WSL2 yang memakai fallback `userspace_unload`).

---

## Bagian 3 — Kriteria Lulus Modul 03

Centang seluruh poin sebelum lanjut ke Sprint 3 (Modul 04):
- [ ] Mampu menjelaskan perbedaan `VSZ` vs `VmRSS`, `MemFree` vs `MemAvailable`, dan cara kerja PSI (`/proc/pressure/memory`).
- [ ] Memahami fungsi `memory.high`, `memory.max`, `cgroup.freeze`, serta mengapa WSL2 memakai *fallback* `userspace_unload`.
- [ ] `python3 -m avom_core route` terbukti memblokir cloud pada sesi `SECRET`.
- [ ] `bash tests/sprint2_core_demo.sh /home/alim/.local/bin/avom-guard` lolos 100% dan membebaskan > 40 MB RAM dalam < 5 detik.
- [ ] Berhasil menyelesaikan Tantangan Kode #3 (uji pemicu PSI di `core/tests/test_core.py`).

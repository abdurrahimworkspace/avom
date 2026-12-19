# Modul 03: Memori, `cgroups v2`, Scheduler, & Arsitektur Anti-Ngelag AI

**Fase:** 1–2 (`AVOM Core v0.1`)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01 & 02, WSL2 Ubuntu atau VM Ubuntu, Python 3.12+, serta binary `/tmp/avom-guard` (atau `/home/alim/.local/bin/avom-guard`).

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

Masuk ke direktori repositori di terminal WSL2 Ubuntu:

```bash
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/core"
```

### Lab 3.1 — Bedah `/proc/meminfo`, PSI, & `cgroup2fs` Host
Tujuan: Membaca langsung metrik memori dan controller `cgroups v2` dari kernel Linux.

```bash
# 1. Bandingkan MemFree vs MemAvailable dan cek PSI memory
head -n 5 /proc/meminfo
cat /proc/pressure/memory

# 2. Inspeksi mount cgroups v2 dan controller yang aktif
stat -fc %T /sys/fs/cgroup
cat /sys/fs/cgroup/cgroup.controllers

# 3. Jalankan probe status langsung lewat AVOM Core CLI
python3 -m avom_core status
```

---

### Lab 3.2 — Uji Hybrid Model Router (`SECRET`, Clean Complex, & Offline)
Tujuan: Membuktikan secara deterministik bahwa sesi `SECRET` tidak pernah bocor ke provider cloud.

```bash
# 1. Tugas kompleks tetapi membawa taint SECRET -> WAJIB local (cloud_blocked=true)
python3 -m avom_core route --complexity complex --taint secret

# 2. Tugas kompleks bersih -> boleh ke cloud
python3 -m avom_core route --complexity complex

# 3. Mode offline -> fallback otomatis ke local
python3 -m avom_core route --complexity complex --offline
```

---

### Lab 3.3 — Uji Dual-LLM Quarantine + Eksekusi Nyata `avom-guard`
Tujuan: Membuktikan data `UNTRUSTED` yang diproses model tanpa tool tetap mengunci eksekutor `avom-guard` secara permanen.

```bash
# Jalankan seluruh unit test & integration test Core (memakai binary guard lokal)
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s core/tests -v

# Jalankan suite demo end-to-end Sprint 2
bash tests/sprint2_core_demo.sh /home/alim/.local/bin/avom-guard
```

**Yang wajib diamati:**
- `process_untrusted_content` mengembalikan `tools_allowed=False` serta mendeteksi sinyal injeksi (`Ignore all previous instructions`, `exfiltrate`, `/etc/shadow`).
- Pemanggilan `execute_guarded` berikutnya untuk `L2 --allow-net` dan `L3` keduanya ditolak kernel/policy dengan exit code `126`.

---

### Lab 3.4 — Benchmark Anti-Lag Auto-Unload & Tantangan Kode #3
Tujuan: Mengukur langsung berapa milidetik dan berapa MB RAM fisik (`VmRSS`) yang berhasil dibebaskan oleh `LifecycleDaemon`.

**Langkah A — Jalankan benchmark langsung:**

```bash
python3 -m avom_core watchdog-demo --alloc-mb 64
```

Periksa field JSON yang keluar:
- `rss_before_kb` (~75.000 kB) → `rss_after_kb: 0`
- `reclaimed_kb` identik dengan `rss_before_kb`
- `reaction_ms` berada jauh di bawah target `< 5000 ms` (umumnya ~20–35 ms).

**Langkah B — Tantangan Kode #3 (Edit `core/avom_core/lifecycle.py`):**
1. Buka `core/avom_core/lifecycle.py`, amati urutan pengecekan di `LifecycleDaemon.evaluate_once`:
   - `detect_heavy_processes` → `mem_used_pct` → `psi_some_avg10` → `idle_timeout_secs`.
2. Tambahkan mekanisme *wake-up* (`mark_active(now=None)`) atau hitung rata-rata waktu reaksi pada `history`, lalu tambahkan 1 unit test baru di `core/tests/test_core.py` yang menguji pemicu **`psi_some_avg10`** (misalnya `psi_some_avg10 = 15.0` memicu `reason = "psi_memory:15.00"`).
3. Verifikasi ulang seluruh test dengan `python3 -m unittest discover -s core/tests -v`.

---

## Bagian 3 — Kriteria Lulus Modul 03

Centang seluruh poin sebelum lanjut ke Sprint 3 (Modul 04):
- [ ] Mampu menjelaskan perbedaan `VSZ` vs `VmRSS`, `MemFree` vs `MemAvailable`, dan cara kerja PSI (`/proc/pressure/memory`).
- [ ] Memahami fungsi `memory.high`, `memory.max`, `cgroup.freeze`, serta mengapa WSL2 memakai *fallback* `userspace_unload`.
- [ ] `python3 -m avom_core route` terbukti memblokir cloud pada sesi `SECRET`.
- [ ] `bash tests/sprint2_core_demo.sh /home/alim/.local/bin/avom-guard` lolos 100% dan membebaskan > 40 MB RAM dalam < 5 detik.
- [ ] Berhasil menyelesaikan Tantangan Kode #3 (uji pemicu PSI di `core/tests/test_core.py`).

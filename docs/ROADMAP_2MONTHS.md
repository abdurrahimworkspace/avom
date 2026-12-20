# Roadmap Libur 2 Bulan (4 Sprint = 8 Minggu)

Rencana eksekusi **AVOM OS** selama masa libur 2 bulan menuju prototipe nyata di Ubuntu 25.04 VM, dipadukan dengan pembelajaran bertahap **30% teori / 70% praktik**.

- **Jira Board:** `https://abdurrahimworkspace.atlassian.net/jira/software/projects/AVOM/boards/2`
- **GitHub Repo:** `https://github.com/abdurrahimworkspace/avom`

---

## 1. Peta 4 Sprint (8 Minggu)

| Sprint | Epic Jira | Minggu | Fokus Build (Praktik) | Kurikulum (30/70) | Demo Akhir Sprint |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Sprint 1** | `AVOM-1` | M1–M2 | **AVOM Guard v0.2, CI & MCP Proxy:** GitHub Actions CI, `avom.toml`, *timeout* + `rlimit` anti-*fork-bomb*, dan jembatan **MCP Proxy** ke AI lokal/cloud | Tuntaskan lab **Modul 01** + tulis **Modul 02** | AI nyata menjalankan tugas di proyek lewat `avom-guard`, dijebak *prompt injection* → diblokir + rollback 1 detik |
| **Sprint 2** | `AVOM-2` | M3–M4 | **AVOM Core v0.1 & Anti-Lag (`cgroups v2`):** Router model lokal/cloud, pelacak *taint* sesi otomatis, *auto-unload* model saat beban berat | Tulis & praktikkan **Modul 03** | Simulasi beban berat/game → `avom-core` otomatis melepas RAM/GPU AI agar tidak ngelag |
| **Sprint 3** | `AVOM-3` | M5–M6 | **Display & Input Broker (Ubuntu 25.04 VM):** Layar virtual Wayland, capture GPU PipeWire/DMA-BUF, input virtual `libei`, **Pop-up L3 Hardware-Only** | Tulis & praktikkan **Modul 04** | AI menggerakkan aplikasi GUI di layar virtual VM dan gagal mengklik tombol "Allow" L3 dengan mouse virtual |
| **Sprint 4** | `AVOM-4` | M7–M8 | **AVOM Shell v0.1 & Continuum Gate (`Astral Violet` + Custom):** Desktop adaptif (Floating / Tiling / AI Flow) di VM Ubuntu 25.04 + tema custom user & prompt AI + `.avomignore` | Tulis & praktikkan **Modul 05** | Demo lengkap **AVOM OS Prototype** di VM dengan tema dinamis berbasis prompt dan sandbox aktif |

---

## 2. Rekap Sprint 1 (`AVOM-1` — Selesai 5/5 Done)

| Key | Ringkasan Tugas | Status |
| :--- | :--- | :--- |
| `AVOM-5` | Pasang GitHub Actions CI & selesaikan tantangan Lab 1.3 Modul 01 | **Done** (`05ce43d`) |
| `AVOM-6` | Tambah kebijakan deklaratif `avom.toml` di `avom-guard` | **Done** (`7a41530`) |
| `AVOM-7` | Tambah *timeout* & `rlimit` (`CPU`/`RAM`/`nproc`) di `sandbox.rs` | **Done** (`7039d07`) |
| `AVOM-8` | Bangun AVOM MCP / Tool Proxy (`proxy/`) untuk LLM lokal & cloud | **Done** (`06f0f28`) |
| `AVOM-9` | Tulis Kurikulum Modul 02 + ekspor `.docx` hitam-transparan | **Done** (`172bd72`) |

---

## 3. Rekap Sprint 2 (`AVOM-2`, Sprint ID `5` — Selesai 5/5 Done)

| Key | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- |
| `AVOM-10` | Fondasi `core/` & Hybrid Model Router (`AVOM-11`..`AVOM-13`) | **Done** (`0ebcb74`) |
| `AVOM-14` | Pelacak *taint* otomatis & Dual-LLM Quarantine (`AVOM-15`..`AVOM-17`) | **Done** (`99476a5`) |
| `AVOM-18` | Daemon Anti-Ngelag `cgroups v2` & auto-unload (`AVOM-19`..`AVOM-21`) | **Done** (`948b7a5`) |
| `AVOM-22` | Demo E2E Sprint 2, benchmark anti-lag & CI (`AVOM-23`..`AVOM-24`) | **Done** (`e5ad768`) |
| `AVOM-25` | Kurikulum Modul 03 + DOCX hitam-transparan (`AVOM-26`..`AVOM-27`) | **Done** (`f55cd43`) |

---

## 4. Rekap Sprint 3 (`AVOM-3`, Sprint ID `6` — Selesai 5/5 Done)

| Key | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- |
| `AVOM-28` | Setup Headless Wayland Output VM (`AVOM-29`..`AVOM-31`) | **Done** (`33b7fe9`) |
| `AVOM-32` | Pipeline Capture Layar GPU/PipeWire & Headless (`AVOM-33`..`AVOM-34`) | **Done** (`178ce5e`) |
| `AVOM-35` | Virtual Input Broker (`libei`/`uinput`) & Focus Guard (`AVOM-36`..`AVOM-38`) | **Done** (`23f02b6`) |
| `AVOM-39` | Pop-up Konfirmasi L3 Hardware-Only / Anti-Klik AI (`AVOM-40`..`AVOM-41`) | **Done** (`39f1228`) |
| `AVOM-42` | Demo E2E Sprint 3, CI & Kurikulum Modul 04 + DOCX (`AVOM-43`..`AVOM-44`) | **Done** (`c6fcff3`) |

---

## 5. Rekap Sprint 4 (`AVOM-4`, Sprint ID `7` — Selesai 5/5 Done)

| Key | Ringkasan Tugas & Subtask | Status |
| :--- | :--- | :--- |
| `AVOM-45` | User Custom Color & Theme Engine + Continuum Gate `Astral Violet` (`AVOM-46`..`AVOM-47`) | **Done** (`8c2bb01`) |
| `AVOM-48` | AVOM Shell v0.1 — Desktop Adaptif Floating / Tiling / AI Flow (`AVOM-49`..`AVOM-50`) | **Done** (`30fadda`) |
| `AVOM-51` | AI Prompt-to-Theme Engine & Guard `.avomignore` Hardening (`AVOM-52`..`AVOM-54`) | **Done** (`605ea6d`) |
| `AVOM-55` | Integrasi End-to-End Prototype AVOM OS + CI (`AVOM-56`..`AVOM-57`) | **Done** (`2f8370d`) |
| `AVOM-58` | Kurikulum Modul 05 (AVOM Shell & Tema AI) + DOCX hitam-transparan (`AVOM-59`..`AVOM-60`) | **Done** (`a6bf227`) |

---

## 6. Status Pencapaian & Horizon Fase 4

- **Pencapaian Roadmap 2 Bulan:** **4/4 Sprint Selesai (100% — 20/20 Story/Task + seluruh Subtask Done)**. Seluruh 4 pilar prototipe AVOM OS (`guard/`, `proxy/`, `core/`, `broker/`, `shell/`) beserta Kurikulum **Modul 01–05** (`.md` + `.docx` hitam-transparan) dan CI otomatis telah terintegrasi penuh.
- **Horizon Berikutnya (Fase 4 — OS Image & Distribusi Nyata):**
  1. Uji coba interaktif langsung di **Ubuntu 25.04 VM** (Wayland real session + demo 4 pilar).
  2. Immutable OS Image (`bootc` / NixOS / Ostree) dengan Btrfs atomic snapshot tingkat sistem penuh.
  3. Kernel tuning performa tinggi (jadwal CPU ala CachyOS / `scx` / low-latency audio-render) & pembungkusan **ISO AVOM OS**.
  4. Penyusunan Kurikulum **Modul 06–08** (Immutable RootFS, Kernel Performance Tuning, & Packaging ISO Siap Rilis).

---

## 7. Alur Kerja Harian Profesional
1. **Satu Tiket Fokus:** Kerjakan 1–2 tiket aktif di kolom *In Progress* sampai selesai dan teruji.
2. **Format Commit:** `type(scope): [AVOM-X] deskripsi singkat` (contoh: `feat(guard): [AVOM-6] parse avom.toml project policy`), lalu tautkan commit ke tiket Jira.
3. **Aturan 10 Baris/Hari:** Di hari paling sibuk sekalipun, minimal kirim 10 baris kode, 1 unit test, atau 1 langkah lab yang terverifikasi—tidak boleh nol.
4. **Sprint Review Mingguan:** Setiap akhir minggu cek demo nyata terhadap kriteria selesai sebelum lanjut ke tiket berikutnya.

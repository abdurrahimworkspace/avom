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
| **Sprint 4** | `AVOM-4` | M7–M8 | **AVOM Shell v0.1 & Logo Baru:** Desktop adaptif (Floating / Tiling / AI Flow) di VM Ubuntu 25.04 + ubah tema lewat prompt AI | Tulis & praktikkan **Modul 05** | Demo lengkap **AVOM OS Prototype** di VM dengan tema dinamis berbasis prompt dan sandbox aktif |

---

## 2. Tiket Aktif Sprint 1 (`AVOM-1`)

| Key | Ringkasan Tugas | Target Utama |
| :--- | :--- | :--- |
| `AVOM-5` | Pasang GitHub Actions CI & selesaikan tantangan Lab 1.3 Modul 01 | `.github/workflows/ci.yml` + unit test `guard/src/policy.rs` |
| `AVOM-6` | Tambah kebijakan deklaratif `avom.toml` di `avom-guard` | Konfigurasi allowlist, level default, & timeout per proyek |
| `AVOM-7` | Tambah *timeout* & `rlimit` (`CPU`/`RAM`/`nproc`) di `sandbox.rs` | Tahan *fork-bomb* dan kebocoran memori agen |
| `AVOM-8` | Bangun AVOM MCP / Tool Proxy (`proxy/`) untuk LLM lokal & cloud | Eksekusi tool Ollama / Claude / GPT / Antigravity lewat Guard |
| `AVOM-9` | Tulis Kurikulum Modul 02 + ekspor `.docx` hitam-transparan | `curriculum/modul-02-policy-dan-mcp-proxy.md` + `.docx` |

---

## 3. Alur Kerja Harian Profesional
1. **Satu Tiket Fokus:** Kerjakan 1–2 tiket aktif di kolom *In Progress* sampai selesai dan teruji.
2. **Format Commit:** `type(scope): [AVOM-X] deskripsi singkat` (contoh: `feat(guard): [AVOM-6] parse avom.toml project policy`), lalu tautkan commit ke tiket Jira.
3. **Aturan 10 Baris/Hari:** Di hari paling sibuk sekalipun, minimal kirim 10 baris kode, 1 unit test, atau 1 langkah lab yang terverifikasi—tidak boleh nol.
4. **Sprint Review Mingguan:** Setiap akhir minggu cek demo nyata terhadap kriteria selesai sebelum lanjut ke tiket berikutnya.

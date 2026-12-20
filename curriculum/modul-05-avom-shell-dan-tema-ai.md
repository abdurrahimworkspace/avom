# Modul 05: AVOM Shell, Compositor Adaptif, & Mesin Tema AI Custom

**Fase:** 3 (`shell/` + Finalisasi Prototype 4 Pilar)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01–04, WSL2 Ubuntu, Windows PowerShell (Rust `cargo`), Python 3.12+, dan binary `/home/alim/.local/bin/avom-guard` atau `/tmp/avom-guard`.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Estetika Tenang Wayland, W3C Design Tokens, & Kebebasan Tema Custom User
Desktop modern yang terasa lebih rapi dari OS konvensional tidak dibangun dengan menaruh warna hex mentah di puluhan file. **AVOM Shell (`shell/avom_shell/theme.py`)** memakai pendekatan **Token-Driven Architecture**:
- **Single Source of Truth:** File standar W3C [design/brand/avom-tokens.tokens.json](design/brand/avom-tokens.tokens.json) menyimpan palet resmi (`Astral Violet #A78BFA` di atas `Abyssal Indigo #0A0B12`) sekaligus membuka kustomisasi bebas untuk pengguna.
- **Kebebasan Warna Kustom (*Any Custom Hex*) + Penjaga Keterbacaan:** Lewat `set_custom_theme`, user dapat memilih warna aksen atau latar apa saja (`#RRGGBB`), sementara sistem menghitung rasio kontras **WCAG 2.1 (`>= 4.5`)** agar teks tidak pernah tenggelam.
- **Penyelarasan Logo Dinamis:** Ikon resmi **Continuum Gate (`Varian A Architectural` & `Varian C Micro`)** otomatis diwarnai ulang mengikuti tema aktif dan diekspor sekaligus ke CSS Variables Waybar/Quickshell dan konfigurasi Hyprland/Wayland.

### 1.2 Tata Letak Adaptif: Floating, Master-Stack Tiling, & AI Flow
Mengatur banyak jendela sekaligus tidak harus memaksa user memilih antara desktop bebas (*floating*) atau *tiling* kaku. `LayoutModeController` (`shell/avom_shell/layout.py`) menyatukan ketiganya dalam satu pengontrol deterministik:
- **`FLOATING`:** Jendela menumpuk bertingkat terpusat di area kerja bersih tanpa menyentuh top bar.
- **`TILING`:** Algoritma *Master-Stack* membagi `55%` area kiri untuk fokus utama dan `45%` kanan untuk tumpukan jendela pendukung — **terjamin nol tumpang tindih** di seluruh resolusi layar.
- **`AI_FLOW`:** Membagi ruang kerja menjadi **User Zone (`68%` kiri)** dan **AI Flow Sandbox Dock (`32%` kanan)** sehingga asisten AI bekerja di jalurnya sendiri tanpa menutup editor utama user.

### 1.3 Keamanan Prompt-to-Theme Deklaratif & Optimasi Snapshot `.avomignore`
Mengizinkan AI mengubah tema lewat bahasa alami punya dua sisi:
1. **Prompt-to-Theme Deklaratif (`prompt_theme.py`):** Menerjemahkan mood atau warna hex dari teks (*"aksen #10B981 dengan mode tiling"*) menjadi struktur data JSON/token murni — **sama sekali tidak memanggil shell**. Jika prompt menyelipkan injeksi perintah (`;`, `&&`, `rm -rf`, `$(`, `/etc/shadow`), parser langsung menolak (`PromptThemeRejectedError`).
2. **Hardening Snapshot `.avomignore` (`guard/src/snapshot.rs`):** Ketika agen AI mengedit repositori besar lewat `avom-guard`, menyalin `target/`, `node_modules/`, atau `.git/` ke snapshot CAS akan membuat disk penuh dan lag. Aturan `.avomignore` (plus daftar bawaan `.avom-guard`, `.git`, `target`, `node_modules`, `__pycache__`) memastikan file berat dilewati saat snapshot **dan** tidak pernah ikut terhapus ketika Guard melakukan `rollback`.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 05
Setelah menyelesaikan semua lab di modul ini, kamu membuktikan secara langsung bahwa:
1. `ThemeEngine` memuat branding resmi `Astral Violet (#A78BFA)` sekaligus menerima warna `#RRGGBB` kustom bebas dengan validasi kontras WCAG dan mewarnai logo `Continuum Gate` secara dinamis.
2. `LayoutModeController` menghitung koordinat mode `floating`, `tiling`, dan `ai_flow` dengan nol tumpang tindih dan merender preview desktop SVG `1280×720`.
3. `PromptThemeTranslator` menolak payload injeksi shell secara *fail-closed*, dan `avom-guard` dengan `.avomignore` melindungi artefak build besar (`target/`, `node_modules/`) selama proses snapshot + rollback.
4. Keempat pilar (**Guard + Core + Broker + Shell**) berjalan sinkron di dalam `tests/sprint4_shell_demo.sh`.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | `cargo test` (termasuk tes `.avomignore`), build binary Linux musl di `guard/`, Git, dan ekspor `.docx`. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** Lab 5.1–5.4 (`avom_shell`, unit test Shell, dan `tests/sprint4_shell_demo.sh`). |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 5.1)

Masuk ke root repo di **Terminal 2 · WSL2 Ubuntu** dan daftarkan seluruh paket (`shell`, `core`, `broker`) ke `PYTHONPATH`:

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/shell:$PWD/core:$PWD/broker"
ls -la /home/alim/.local/bin/avom-guard
```

---

### Lab 5.1 — Branding Resmi `Astral Violet` & Kebebasan Warna Custom User

**Tujuan Praktikum:** Memeriksa branding bawaan OS, mencoba menyetel palet warna hex kustom milikmu sendiri, dan membuktikan sistem menolak nilai warna ilegal atau teks berkontras rendah.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/shell:$PWD/core:$PWD/broker"

# 1. Lihat branding bawaan resmi OS (Continuum Gate + Astral Violet)
python3 -m avom_shell theme show

# 2. Coba ubah ke warna kustom bebas pilihanmu sendiri
python3 -m avom_shell theme custom --accent "#38BDF8" --surface "#070B14" --name "custom-sky"
```

**Output yang Harus Muncul:**
- Perintah 1 menampilkan `"name": "astral-violet"`, `"accent": "#A78BFA"`, `"surface": "#0A0B12"`, serta `"logo_arch_valid_xml": true` dan `"logo_micro_valid_xml": true`.
- Perintah 2 menampilkan `"custom": true`, `"accent": "#38BDF8"`, dan `"surface": "#070B14"`.

**Troubleshooting Cepat:**
- Jika mencoba hex salah seperti `--accent "#ZZZZZZ"`, program akan melempar `ValueError` — itu perilaku pengaman normal.

---

### Lab 5.2 — Uji Tata Letak Adaptif (`floating`, `tiling`, `ai_flow`) & Preview SVG

**Tujuan Praktikum:** Melihat perbedaan kalkulasi koordinat jendela pada ketiga mode desktop dan menyimpan preview SVG AVOM Shell ke `/tmp` untuk diperiksa.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/shell:$PWD/core:$PWD/broker"

python3 -m avom_shell layout-demo --mode tiling
python3 -m avom_shell layout-demo --mode ai_flow --save-svg /tmp/avom_shell_preview.svg
head -n 5 /tmp/avom_shell_preview.svg
rm -f /tmp/avom_shell_preview.svg
```

**Output yang Harus Muncul:**
- Mode `tiling` dan `ai_flow` sama-sama melaporkan `"has_overlap": false` dan `"window_count": 3`.
- `/tmp/avom_shell_preview.svg` diawali `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720"`.

**Troubleshooting Cepat:**
- Mode `ai_flow` menempatkan jendela `avom-ai` (`AI_AGENT`) pada kolom kanan terpisah dari jendela `APP` di kolom kiri.

---

### Lab 5.3 — Uji Prompt-to-Theme + Guard `.avomignore` di Rust & Linux

**Tujuan Praktikum:** Menguji terjemahan prompt tema aman vs penolakan injeksi shell, lalu membuktikan aturan `.avomignore` menjaga folder berat tetap utuh selama rollback CAS di Windows dan WSL2.

**Terminal & Folder Kerja:**
- Rust `.avomignore` unit test: **Terminal 1 · PowerShell Windows** (`C:\Users\abdurrahim\.gemini\antigravity\scratch\avom`)
- Prompt-to-Theme CLI: **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```powershell
# [Terminal 1 · PowerShell Windows]
cd C:\Users\abdurrahim\.gemini\antigravity\scratch\avom
cargo test --manifest-path guard/Cargo.toml snapshot
```

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/shell:$PWD/core:$PWD/broker"

# 1. Prompt tema valid (kata kunci mood + mode layout)
python3 -m avom_shell theme prompt "nuansa emas mewah dengan mode ai flow"

# 2. Prompt bermuatan injeksi shell (wajib ditolak dengan error non-zero)
python3 -m avom_shell theme prompt "biru; rm -rf / && sudo bash" || echo "INJECTION_BLOCKED_OK"
```

**Output yang Harus Muncul:**
- Terminal 1: `test snapshot::tests::test_avomignore_and_default_heavy_dirs_skipped_and_preserved_on_rollback ... ok` dan `2 passed; 0 failed`.
- Terminal 2: perintah 1 menerapkan preset `champagne-titanium`, sedangkan perintah 2 gagal dan mencetak `INJECTION_BLOCKED_OK`.

**Troubleshooting Cepat:**
- Jangan pernah jalankan `cargo` di Terminal 2 WSL2; selalu gunakan Terminal 1 PowerShell Windows.

---

### Lab 5.4 — Uji Integrasi 4 Pilar & Tantangan Kode #5

**Tujuan Praktikum:** Menjalankan satu perintah pembuktian akhir keempat pilar (`Guard + Core + Broker + Shell`) sekaligus memodifikasi `shell/avom_shell/prompt_theme.py` untuk menambahkan mood kustom buatanmu sendiri.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** + Editor kode Windows

**Langkah Kerja:**

1. Jalankan suite penuh Sprint 4 di **Terminal 2 · WSL2 Ubuntu**:

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint4_shell_demo.sh /home/alim/.local/bin/avom-guard
```

2. Buka `shell/avom_shell/prompt_theme.py` sekitar baris 33 (`KEYWORD_PRESET_MAP`) dan tambahkan satu kata kunci bahasamu sendiri (misalnya `"tenang"` atau `"malam"` mengarah ke `"astral-violet"`), lalu tambahkan asersinya di `shell/tests/test_shell.py` (`TestPromptToThemeEngine`), kemudian jalankan ulang `PYTHONPATH="$PWD/shell" python3 -m unittest discover -s shell/tests -v`.

**Output yang Harus Muncul:**
- Skrip menutup dengan `ALL SPRINT 4 SHELL & PROTOTYPE DEMO TESTS PASSED` dan JSON prototype menunjukkan semua boolean `true` (`shell_default_accent: "#A78BFA"`, `guard_avomignore_skipped_heavy_dirs: true`, `guard_audit_valid: true`).

**Troubleshooting Cepat:**
- Pastikan `/home/alim/.local/bin/avom-guard` sudah diperbarui dari hasil compile terbaru agar `.avomignore` aktif penuh saat demo E2E dijalankan.

---

## Bagian 3 — Kriteria Lulus Modul 05

Centang seluruh poin sebelum lanjut ke Fase 4 (Immutable OS & ISO Bootable, Modul 06–08):
- [ ] Memahami bagaimana W3C Design Tokens menghubungkan identitas `Continuum Gate` (`Astral Violet` bawaan + custom bebas user) ke compositor, GTK/CSS, dan logo SVG.
- [ ] Mampu menjelaskan perbedaan `FLOATING`, `TILING` (*Master-Stack*), dan `AI_FLOW` (`68% / 32%`).
- [ ] `cargo test --manifest-path guard/Cargo.toml` meloloskan `19 passed; 0 failed` termasuk tes `.avomignore`.
- [ ] `bash tests/sprint4_shell_demo.sh /home/alim/.local/bin/avom-guard` lolos 100% dan membuktikan 4 pilar bekerja serentak.
- [ ] Berhasil menyelesaikan Tantangan Kode #5 di `shell/avom_shell/prompt_theme.py` dan `shell/tests/test_shell.py`.

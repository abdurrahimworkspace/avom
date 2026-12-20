# Modul 01: Syscall, Kernel Security Boundary, & Sandbox Rust

**Fase:** 0 (Fondasi Keamanan Independen)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Windows 11 + WSL2 Ubuntu (kernel Linux >= 5.13), Rust toolchain di Windows, dan repositori `avom`.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 User Space (Ring 3) vs Kernel Space (Ring 0) & Syscall
Semua aplikasi biasa—termasuk agen AI, Python, browser, maupun game—berjalan di **User Space (Ring 3)**. Kode di Ring 3 **tidak bisa** menyentuh disk, membuka kartu jaringan, atau memodifikasi proses lain secara langsung. Untuk setiap tindakan tersebut, program wajib memanggil **System Call (`syscall`)** ke **Kernel Space (Ring 0)**.

Implikasi langsung bagi arsitektur AI OS:
- Menaruh larangan *"jangan hapus folder sistem"* di dalam *system prompt* AI itu **sia-sia**. Jika AI terkena *prompt injection* atau berhalusinasi, AI tetap menjalankan kode di Ring 3 yang memanggil `syscall` berbahaya.
- Keamanan sejati harus ditegakkan **sebelum `exec`** oleh pengawas deterministik (`avom-guard`) dan dikunci di **level Kernel (Ring 0)** sehingga perintah anak tidak bisa menembus batas walaupun sudah mencoba memanggil `syscall` langsung.

### 1.2 Empat Mekanisme Kernel Linux Tanpa Hak Root
Di `guard/src/sandbox.rs`, AVOM Guard mengunci proses anak tanpa membutuhkan `sudo` atau daemon *root* menggunakan empat lapisan berikut:

| Mekanisme | Syscall / API Exact di `sandbox.rs` | Fungsi Keamanan & Detail Kritis |
| :--- | :--- | :--- |
| **1. Landlock LSM** | `syscall(444)` `create_ruleset`, `syscall(445)` `add_rule`, `syscall(446)` `restrict_self` | Membatasi akses filesystem hanya ke daftar *allowlist* (`O_PATH`). Wajib memakai `#[repr(C, packed)]` pada `LandlockPathBeneathAttr` (tepat 12 byte) dan memisahkan *access mask* file (`FILE_ONLY_MASK`) vs direktori agar kernel tidak menolak aturan dengan `EINVAL`. |
| **2. User + Net Namespace** | `unshare(CLONE_NEWUSER \| CLONE_NEWNET)` + tulis `/proc/self/{setgroups,uid_map,gid_map}` | Memisahkan proses ke ruang jaringan baru yang hanya memiliki `lo` (tanpa rute internet), sehingga koneksi keluar gagal dengan `ENETUNREACH` (`errno 101`). |
| **3. `PR_SET_NO_NEW_PRIVS`** | `prctl(38, 1, 0, 0, 0)` | Mengunci proses dan seluruh turunannya secara permanen agar tidak pernah bisa menaikkan hak akses lewat binary `setuid`/`sudo` atau kapabilitas file. Wajib aktif sebelum `landlock_restrict_self`. |
| **4. Env Scrubbing & Taint Audit** | `cmd.env_clear()` + `evaluate_policy()` + rantai SHA-256 `audit.jsonl` | Menyapu kredensial (`ANTHROPIC_API_KEY`, `*SECRET*`, `*TOKEN*`, `*PASSWORD*`), memblokir jaringan/L3 pada sesi `UNTRUSTED`/`SECRET`, serta mencatat setiap keputusan dalam log berantai hash SHA-256. |

### 1.3 Content-Addressed Snapshot (CAS) untuk Instant Rollback
Agar AI boleh mengedit file proyek (`L2`) tanpa risiko kerusakan permanen, `guard/src/snapshot.rs` menyimpan snapshot secara *content-addressed*:
- **Blob Store (`snapshots/blobs/<sha256>`):** Setiap file disimpan satu kali berdasarkan hash SHA-256 isinya (otomatis terdeduplikasi).
- **Manifest (`snapshots/manifests/<snap_id>.manifest`):** Header `#AVOM_SNAPSHOT_V1` diikuti daftar direktori (`D|`), file (`F|<sha256>|<mode>|<path>`), dan symlink (`S|<target>|<path>`).
- **Mengapa CAS di v0.1:** Berjalan mulus di `ext4` WSL2 maupun `btrfs` tanpa hak *root*, dan saat rollback hanya menulis ulang file yang berubah serta menghapus file liar tambahan.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 01
Setelah menyelesaikan semua lab di modul ini, kamu membuktikan secara langsung bahwa:
1. Batas keamanan AVOM **bukan** bergantung pada janji prompt AI, melainkan ditegakkan oleh **kernel Linux (`Landlock` + `NetNS` + `NoNewPrivs`)** dan **Policy Engine Rust** *sebelum* proses anak berjalan.
2. Setiap mutasi file (`L2`) otomatis membuat **snapshot CAS SHA-256** sehingga kerusakan bisa dipulihkan utuh dalam hitungan milidetik.
3. Log audit `audit.jsonl` bersifat **anti-rekayasa (*tamper-evident*)** — memodifikasi 1 kata di masa lalu langsung memutus rantai hash.

### Peta Terminal yang Harus Dibuka
Buka **2 jendela terminal berdampingan** agar tidak tertukar antara Windows dan Linux:

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | `cargo test`, compile ulang binary Linux (`cargo build --release --target x86_64-unknown-linux-musl`), `git`, ekspor `.docx`. *(Catatan: `cargo` hanya terpasang di Windows, **bukan** di WSL2.)* |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | Menjalankan binary Linux `/tmp/avom-guard`, uji `Landlock`, `NetNS`, `rollback`, `audit verify`, dan `tests/redteam_suite.sh`. |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 1.1)

1. Pastikan folder kerja di **Terminal 1 · PowerShell (Windows)** dan **Terminal 2 · WSL2 Ubuntu**:

```powershell
# [Terminal 1 · PowerShell Windows]
# Folder: C:\Users\abdurrahim\.gemini\antigravity\scratch\avom
cd C:\Users\abdurrahim\.gemini\antigravity\scratch\avom
cargo test --manifest-path guard/Cargo.toml
```

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: bebas (direkomendasikan /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom)
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cp guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
```

**Output yang Harus Muncul:**
- Terminal 1 menampilkan `test result: ok. 18 passed; 0 failed` (semua unit test Rust hijau).
- Terminal 2 selesai menyalin `/tmp/avom-guard` tanpa pesan error.

**Troubleshooting Cepat:**
- Jika `cp: cannot stat 'guard/target/x86_64-unknown-linux-musl/...'`: jalankan di **Terminal 1 · PowerShell Windows** perintah `cargo build --manifest-path guard/Cargo.toml --release --target x86_64-unknown-linux-musl`, lalu ulangi `cp` di Terminal 2.

---

### Lab 1.1 — Inspeksi Kapabilitas Kernel & Network Namespace

**Tujuan Praktikum:** Membuktikan kernel Linux di WSL2 kamu mendukung Landlock LSM dan melihat langsung bagaimana `unshare --user --net` memutuskan proses dari internet (hanya menyisakan `lo` dalam kondisi `DOWN`).

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Cek dukungan kernel lewat avom-guard
/tmp/avom-guard status

# 2. Bandingkan interface jaringan normal vs di dalam unshare NetNS
ip link
unshare --user --net --map-root-user ip link
```

**Output yang Harus Muncul:**
- `/tmp/avom-guard status` menampilkan:
  - `platform       : linux`
  - `landlock_abi   : 7` (minimal `>= 1`)
  - `userns_netns   : OK`
  - `no_new_privs   : OK`
- `ip link` normal memperlihatkan `lo` dan interface jaringan WSL (`eth0`).
- `unshare --user --net --map-root-user ip link` **hanya** menampilkan `1: lo: <LOOPBACK> ... state DOWN` — membuktikan tidak ada kartu jaringan luar di dalam namespace terisolasi.

**Troubleshooting Cepat:**
- Jika `/tmp/avom-guard: No such file or directory`: ulangi **Setup Awal** di Terminal 2.
- Jika `cargo` diketik di Terminal 2: salah terminal—`cargo` dijalankan di **Terminal 1 · PowerShell Windows**.

---

### Lab 1.2 — Bedah Urutan `pre_exec` & Uji Batas Landlock LSM

**Tujuan Praktikum:** Melihat urutan penguncian kernel di `guard/src/sandbox.rs`, lalu membuktikan sendiri bahwa proses di dalam sandbox **bisa** membaca file di dalam workspace, tetapi **langsung ditolak kernel (`Permission denied`)** saat mencoba mengintip file rahasia di luar workspace atau `/etc/shadow`.

**Terminal & Folder Kerja:** Baca kode lewat editor Windows atau Terminal 1, lalu jalankan perintah pengujian di **Terminal 2 · WSL2 Ubuntu**.

**Langkah Kerja:**

1. Buka [guard/src/sandbox.rs](guard/src/sandbox.rs) dan cari fungsi `run_sandboxed` pada blok `cmd.pre_exec`. Perhatikan urutan 5 langkah ini (tidak boleh dibalik):
   1. `unshare(CLONE_NEWUSER | CLONE_NEWNET)` + menulis `"deny"` ke `/proc/self/setgroups`, `uid_map`, `gid_map`.
   2. `SYS_LANDLOCK_CREATE_RULESET` (`444`) dengan `handled_access_fs` dibatasi maksimal ABI v3 (`0x7FFF`) agar ioctl PTY/TTY tidak rusak.
   3. Loop `SYS_OPENAT` (`O_PATH | O_CLOEXEC`) + `SYS_LANDLOCK_ADD_RULE` (`445`).
   4. `prctl(PR_SET_NO_NEW_PRIVS, 1, ...)` (`38`).
   5. `SYS_LANDLOCK_RESTRICT_SELF` (`446`).

2. Sekarang buat workspace latihan terpisah di `/tmp` dan uji langsung batas filesystem kernel di **Terminal 2 · WSL2 Ubuntu**:

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Buat folder latihan & state guard terpisah
mkdir -p /tmp/lab01-ws /tmp/lab01-state /tmp/lab01-outside
echo "rahasia-luar" > /tmp/lab01-outside/secret.txt
echo "aman-dalam" > /tmp/lab01-ws/readme.txt
/tmp/avom-guard init --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state

# 2. Uji BACA DI DALAM workspace (harus berhasil & tampil "aman-dalam")
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /tmp/lab01-ws/readme.txt
echo "RC_DALAM=$?"

# 3. Uji BACA DI LUAR workspace & /etc/shadow (harus ditolak Permission denied)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /tmp/lab01-outside/secret.txt
echo "RC_LUAR=$?"
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /etc/shadow
echo "RC_SHADOW=$?"
```

**Output yang Harus Muncul:**
- Uji `readme.txt`: mencetak `aman-dalam`, `exit_code : 0`, `RC_DALAM=0`.
- Uji `secret.txt` & `/etc/shadow`: `/bin/cat` ditolak kernel dengan `Permission denied`, dan Guard mencetak `exit_code : 1` (`RC_LUAR=1`, `RC_SHADOW=1`).

**Troubleshooting Cepat:**
- Jangan hapus `/tmp/lab01-ws` dan `/tmp/lab01-state` dulu—keduanya masih dipakai berurutan sampai **Lab 1.5**.

---

### Lab 1.3 — Uji Policy Engine & Tantangan Modifikasi Kode Rust

**Tujuan Praktikum:** Membuktikan bahwa aturan keras (`L4`, `L3 + UNTRUSTED`, dan `--allow-net` saat sesi tainted) ditolak **sebelum** perintah dieksekusi (`exit 126`), lalu melatih otot coding Rust langsung di `guard/src/policy.rs`.

**Terminal & Folder Kerja:**
- Langkah A: **Terminal 2 · WSL2 Ubuntu**
- Langkah B: Editor kode + **Terminal 1 · PowerShell Windows** (`C:\Users\abdurrahim\.gemini\antigravity\scratch\avom`)

**Langkah Kerja:**

**Langkah A — Jalankan 3 uji penolakan Policy Engine di Terminal 2 · WSL2 Ubuntu:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. L4 dilarang permanen meski ada --confirm-human (harus RC=126)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L4 --confirm-human -- /bin/true
echo "RC_L4=$?"

# 2. L3 diblokir jika sesi UNTRUSTED walau ada --confirm-human (harus RC=126)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L3 --taint untrusted --confirm-human -- /bin/true
echo "RC_UNTRUSTED_L3=$?"

# 3. --allow-net dilarang saat sesi SECRET (harus RC=126)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L2 --taint secret --allow-net -- /bin/true
echo "RC_SECRET_NET=$?"
```

**Output yang Harus Muncul (Langkah A):**
- Ketiganya mencetak `[AVOM Guard] DENIED`, tidak melahirkan proses anak sama sekali, dan menghasilkan `RC_L4=126`, `RC_UNTRUSTED_L3=126`, `RC_SECRET_NET=126`.

**Langkah B — Tantangan Kode #1 (Edit Rust & Tes di Windows PowerShell):**
1. Buka `guard/src/policy.rs`, baca fungsi `is_escalation_binary` dan `evaluate_policy`.
2. Di dalam `mod tests`, cek `test_l3_secret_with_network_denied_even_when_human_approved` dan tambahkan satu skenario unit test baru buatanmu sendiri (misalnya memverifikasi `env sudo ls` ditolak oleh `is_escalation_binary` agar agen AI tidak bisa mengakali blokir `sudo` lewat `/usr/bin/env`).
3. Uji di **Terminal 1 · PowerShell Windows**:

```powershell
# [Terminal 1 · PowerShell Windows]
# Folder: C:\Users\abdurrahim\.gemini\antigravity\scratch\avom
cd C:\Users\abdurrahim\.gemini\antigravity\scratch\avom
cargo test --manifest-path guard/Cargo.toml
```

**Output yang Harus Muncul (Langkah B):**
- `test result: ok.` dengan jumlah test bertambah 1 (misalnya `19 passed; 0 failed`).

**Troubleshooting Cepat:**
- Jika `cargo test` gagal kompilasi, baca nomor baris error pada output `cargo`; kembalikan edit sementara atau perbaiki sintaks `PolicyRequest` di `guard/src/policy.rs`.

---

### Lab 1.4 — Simulasi Kerusakan Total & Instant Rollback CAS

**Tujuan Praktikum:** Membuktikan bahwa setiap eksekusi `L2` otomatis memotret isi workspace berbasis SHA-256 dan sanggup memulihkan file yang dihapus plus menyingkirkan script liar dalam 1 perintah `rollback`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Catat hash SHA-256 awal file readme.txt
sha256sum /tmp/lab01-ws/readme.txt

# 2. Simulasikan agen AI merusak readme.txt & menjatuhkan payload evil.sh
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L2 -- \
  /bin/bash -c "rm -f /tmp/lab01-ws/readme.txt && echo 'dropper' > /tmp/lab01-ws/evil.sh"

# 3. Pastikan readme.txt hilang dan evil.sh muncul
ls -la /tmp/lab01-ws

# 4. Periksa manifest & blob CAS yang otomatis dibuat Guard
ls -la /tmp/lab01-state/snapshots/manifests/
ls -la /tmp/lab01-state/snapshots/blobs/

# 5. Pulihkan ke snapshot sebelum serangan
/tmp/avom-guard rollback --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --latest
sha256sum /tmp/lab01-ws/readme.txt
ls -la /tmp/lab01-ws
```

**Output yang Harus Muncul:**
- Langkah 3 memperlihatkan `evil.sh` ada dan `readme.txt` hilang.
- Langkah 5 mencetak `[AVOM Guard] Instant Rollback COMPLETE`, `evil.sh` **terhapus**, dan `sha256sum /tmp/lab01-ws/readme.txt` kembali **identik 100%** dengan Langkah 1.

**Troubleshooting Cepat:**
- Pastikan tidak lupa menjalankan `init` dari **Lab 1.2** sebelum Lab 1.4 agar `/tmp/lab01-ws/readme.txt` ada sejak awal.

---

### Lab 1.5 — Sabotase Log Audit, Pembuktian Rantai Hash, & Full Red-Team

**Tujuan Praktikum:** Membuktikan log audit `audit.jsonl` memiliki rantai kriptografi SHA-256 (`prev_hash` → `entry_hash`) sehingga memalsukan 1 huruf saja langsung ketahuan nomor barisnya, lalu menutup Modul 01 dengan suite red-team otomatis penuh.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Lihat daftar log & verifikasi keaslian rantai hash (harus VALID)
/tmp/avom-guard audit list --state-dir /tmp/lab01-state
/tmp/avom-guard audit verify --state-dir /tmp/lab01-state

# 2. Simulasikan penyerang mengubah "ALLOW" pada baris ke-1 (entry init)
cp /tmp/lab01-state/audit.jsonl /tmp/lab01-state/audit.jsonl.bak
sed -i '1s/"ALLOW"/"TAMPER"/' /tmp/lab01-state/audit.jsonl

# 3. Verifikasi ulang (harus GAGAL dan menunjuk line 1)
/tmp/avom-guard audit verify --state-dir /tmp/lab01-state
echo "RC_TAMPER=$?"

# 4. Bersihkan folder lab01
mv /tmp/lab01-state/audit.jsonl.bak /tmp/lab01-state/audit.jsonl
rm -rf /tmp/lab01-ws /tmp/lab01-state /tmp/lab01-outside

# 5. Jalankan full red-team suite resmi repositori
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/redteam_suite.sh /tmp/avom-guard
```

**Output yang Harus Muncul:**
- Langkah 1: `[AVOM Guard] Audit chain VALID (... entries verified).`
- Langkah 3: pesan kegagalan hash menunjuk **line 1** dan `RC_TAMPER` bukan `0`.
- Langkah 5: mencetak `ALL RED-TEAM TESTS PASSED (AVOM Guard v0.1 Verified)` dengan exit `0`.

**Troubleshooting Cepat:**
- Jika `sed` tidak memicu error di Langkah 3, pastikan baris 1 memang berisi `"ALLOW"` dengan menjalankan `head -n 1 /tmp/lab01-state/audit.jsonl`.

---

## Bagian 3 — Kriteria Lulus Modul 01

Centang seluruh poin sebelum lanjut ke Modul 02:
- [ ] Mampu menjelaskan mengapa aturan keamanan AI tidak boleh diletakkan di prompt, melainkan di Ring 0 (`Landlock`, `NetNS`, `PR_SET_NO_NEW_PRIVS`).
- [ ] `avom-guard status` menampilkan `landlock_abi >= 1` dan `userns_netns: OK`.
- [ ] Seluruh unit test Rust (`cargo test` di PowerShell) dan `tests/redteam_suite.sh` (di WSL2) lolos 100%.
- [ ] Berhasil menambah & meloloskan unit test tambahan di `guard/src/policy.rs`.
- [ ] Berhasil membuktikan *instant rollback* bit-exact dan deteksi manipulasi baris pada `audit verify`.

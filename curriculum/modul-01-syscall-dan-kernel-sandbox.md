# Modul 01: Syscall, Kernel Security Boundary, & Sandbox Rust

**Fase:** 0 (Fondasi Keamanan Independen)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** WSL2 Ubuntu atau VM Ubuntu (kernel Linux >= 5.13), Rust toolchain, dan repositori `avom`.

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

Pastikan posisi terminal WSL2 Ubuntu berada di root proyek atau salin binary statis ke `/tmp/avom-guard`:

```bash
cp /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
```

### Lab 1.1 — Inspeksi Kapabilitas Kernel & Network Namespace
Tujuan: Memverifikasi dukungan Landlock dan membandingkan antarmuka jaringan host vs namespace terisolasi.

```bash
# 1. Cek dukungan kernel lewat avom-guard
/tmp/avom-guard status

# 2. Bandingkan interface jaringan normal vs di dalam unshare NetNS
ip link
unshare --user --net --map-root-user ip link
```

**Yang wajib diamati:**
- `landlock_abi` bernilai >= 1 (pada WSL2 kernel 6.18 terdeteksi ABI `7`) dan `userns_netns: OK`.
- Di host ada antarmuka `eth0`; di dalam `unshare --user --net` hanya muncul `1: lo: <LOOPBACK>` dalam kondisi `DOWN`.

---

### Lab 1.2 — Bedah Urutan `pre_exec` & Uji Batas Landlock LSM
Tujuan: Memahami mengapa urutan eksekusi di `guard/src/sandbox.rs` tidak boleh dibalik, lalu menguji blokir filesystem kernel.

Buka `guard/src/sandbox.rs` dan telusuri fungsi `run_sandboxed` pada blok `cmd.pre_exec`:
1. `unshare(CLONE_NEWUSER | CLONE_NEWNET)` + menulis `"deny"` ke `/proc/self/setgroups`, lalu `uid_map` dan `gid_map`.
2. `SYS_LANDLOCK_CREATE_RULESET` (`444`) dengan `handled_access_fs` dibatasi maksimal ABI v3 (`0x7FFF`) agar ioctl PTY/TTY tidak rusak.
3. Loop `SYS_OPENAT` (`O_PATH | O_CLOEXEC`) + `SYS_LANDLOCK_ADD_RULE` (`445`).
4. `prctl(PR_SET_NO_NEW_PRIVS, 1, ...)` (`38`).
5. `SYS_LANDLOCK_RESTRICT_SELF` (`446`).

Sekarang uji langsung batas kernel di terminal WSL2:

```bash
mkdir -p /tmp/lab01-ws /tmp/lab01-state /tmp/lab01-outside
echo "rahasia-luar" > /tmp/lab01-outside/secret.txt
echo "aman-dalam" > /tmp/lab01-ws/readme.txt
/tmp/avom-guard init --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state

# Uji 1: Baca file di dalam workspace (harus berhasil)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /tmp/lab01-ws/readme.txt

# Uji 2: Baca file di luar workspace dan /etc/shadow (harus ditolak Permission denied)
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /tmp/lab01-outside/secret.txt
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L0 -- /bin/cat /etc/shadow
```

---

### Lab 1.3 — Uji Policy Engine & Tantangan Modifikasi Kode Rust
Tujuan: Menguji aturan deterministik `L0`–`L4` dan menambah aturan nyata ke `guard/src/policy.rs`.

**Langkah A — Jalankan penolakan kebijakan di terminal:**

```bash
# Harus ditolak (exit 126): L4 dilarang permanen
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L4 --confirm-human -- /bin/true

# Harus ditolak (exit 126): L3 diblokir jika sesi UNTRUSTED walau ada --confirm-human
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L3 --taint untrusted --confirm-human -- /bin/true

# Harus ditolak (exit 126): --allow-net dilarang saat sesi tainted
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L2 --taint secret --allow-net -- /bin/true
```

**Langkah B — Tantangan Kode #1 (Edit `guard/src/policy.rs`):**
1. Buka `guard/src/policy.rs`, amati fungsi `is_escalation_binary` dan `evaluate_policy`.
2. Tambahkan fungsi pengecekan atau perluas tes di `mod tests` untuk memastikan jika `ActionLevel::L3` dipanggil dengan kombinasi `TaintFlag::Secret` + `allow_net: true` + `human_approved: true`, keputusan tetap `allowed == false`.
3. Jalankan `cargo test` di dalam `guard/` (PowerShell) dan pastikan seluruh unit test lolos.

---

### Lab 1.4 — Simulasi Kerusakan Total & Instant Rollback CAS
Tujuan: Memverifikasi pembuatan *auto-snapshot* sebelum aksi `L2` dan pemulihan bit-exact.

```bash
# Catat hash awal
sha256sum /tmp/lab01-ws/readme.txt

# Simulasikan agen merusak file & menanam payload berbahaya
/tmp/avom-guard run --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --level L2 -- \
  /bin/bash -c "rm -f /tmp/lab01-ws/readme.txt && echo 'dropper' > /tmp/lab01-ws/evil.sh"

# Periksa isi manifest & blob yang dibuat Guard
ls -la /tmp/lab01-state/snapshots/manifests/
ls -la /tmp/lab01-state/snapshots/blobs/

# Pulihkan ke snapshot terakhir
/tmp/avom-guard rollback --workspace /tmp/lab01-ws --state-dir /tmp/lab01-state --latest
sha256sum /tmp/lab01-ws/readme.txt
ls -la /tmp/lab01-ws
```

**Hasil wajib:** `readme.txt` kembali dengan SHA-256 identik dan `evil.sh` hilang.

---

### Lab 1.5 — Sabotase Log Audit & Pembuktian Rantai Hash
Tujuan: Membuktikan sifat *tamper-evident* pada `guard/src/audit.rs`.

```bash
# 1. Cek rantai hash asli (harus VALID)
/tmp/avom-guard audit list --state-dir /tmp/lab01-state
/tmp/avom-guard audit verify --state-dir /tmp/lab01-state

# 2. Simulasikan penyerang mengubah 1 kata di baris ke-2 audit.jsonl
cp /tmp/lab01-state/audit.jsonl /tmp/lab01-state/audit.jsonl.bak
sed -i '2s/"ALLOW"/"TAMPER"/' /tmp/lab01-state/audit.jsonl

# 3. Verifikasi ulang (harus GAGAL dan menunjuk line 2)
/tmp/avom-guard audit verify --state-dir /tmp/lab01-state

# 4. Bersihkan lab
mv /tmp/lab01-state/audit.jsonl.bak /tmp/lab01-state/audit.jsonl
rm -rf /tmp/lab01-ws /tmp/lab01-state /tmp/lab01-outside
```

---

## Bagian 3 — Kriteria Lulus Modul 01

Centang seluruh poin sebelum lanjut ke Modul 02:
- [ ] Mampu menjelaskan mengapa aturan keamanan AI tidak boleh diletakkan di prompt, melainkan di Ring 0 (`Landlock`, `NetNS`, `PR_SET_NO_NEW_PRIVS`).
- [ ] `avom-guard status` menampilkan `landlock_abi >= 1` dan `userns_netns: OK`.
- [ ] Seluruh unit test Rust (`cargo test`) dan `tests/redteam_suite.sh` lolos 100%.
- [ ] Berhasil melakukan modifikasi & tes tambahan pada `guard/src/policy.rs`.
- [ ] Berhasil membuktikan *instant rollback* bit-exact dan deteksi manipulasi baris pada `audit verify`.

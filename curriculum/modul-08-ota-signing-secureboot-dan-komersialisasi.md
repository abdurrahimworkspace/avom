# Modul 08: OTA Atomic Update, Code Signing, Secure Boot, & Komersialisasi

**Fase:** 5 (`release/` — Infrastruktur Rilis, Kriptografi, & Kesiapan Produk)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01–07, WSL2 Ubuntu, Windows PowerShell (Rust `cargo`), Python 3.12+, dan OpenSSL 3.0+.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Ed25519 Code Signing & UEFI Secure Boot (`MOK` / `DB`)
Mengapa OS baru wajib menandatangani setiap artefak rilisnya? Tanpa tanda tangan kriptografis, pembaruan OTA yang dibajak (*MitM*) atau diubah 1 byte bisa menanam backdoor di rootfs sebelum menyala:
- **Detached Ed25519 (`release/signing.py`):** OpenSSL 3.0 menghasilkan pasangan kunci privat–publik **Ed25519** dan menandatangani `manifest.json` menjadi `manifest.json.sig` (`openssl pkeyutl -sign -rawin`). Mengubah 1 byte isi manifest atau memakai kunci publik palsu otomatis membatalkan verifikasi.
- **UEFI Secure Boot (`RSA-4096 MOK`):** Untuk menjaga *chain of trust* dari firmware UEFI hingga kernel Linux (`EFI/BOOT/BOOTX64.EFI`, `vmlinuz`), sistem memakai sertifikat X.509 **RSA-4096** (`mok.crt` / `mok.der`) yang dapat didaftarkan ke firmware lewat `mokutil --import avom-mok.der` dan menandatangani kernel via `sbsign`.
- **Kebersihan Kunci Repo (`audit_repo_key_hygiene`):** Aturan wajib — kunci privat (`.key`, `.pem`, `.p12`, atau blok PEM privat) **tidak pernah** boleh masuk ke repositori publik. Semua penandatanganan rilis dilakukan di enclave/mesin terpisah dari Git.

### 1.2 OTA Atomic A/B Update dengan Anti-Downgrade & Btrfs Auto-Rollback
Pembaruan sistem operasi (*Over-The-Air*) sering membuat perangkat mati total (*bricked*) di OS konvensional. **AVOM OS (`release/avom_release/ota.py`)** memecahkannya dengan alur 6 gerbang fail-closed:
1. **Gerbang Otorisasi Manusia (`L3 Human`):** Agen AI dilarang memicu pembaruan OS tanpa konfirmasi L3 manusia (`ai_can_trigger_ota_without_l3_human = false`).
2. **Verifikasi Ed25519 + Hash SHA-256:** Manifest dan seluruh file payload wajib cocok kriptografis sebelum menyentuh subvolume `@`.
3. **Anti-Downgrade SemVer (`parse_semver`):** Menolak versi lebih rendah atau sama (`0.1.0 <= 0.2.0`) agar penyerang tidak bisa memaksa OS kembali ke versi rentan lama (*rollback attack*).
4. **Auto-Rollback Atomik Btrfs:** Sebelum mutasi `@`, updater wajib membuat snapshot Btrfs *read-only* pra-update. Bila *health check* pasca-update gagal, `BtrfsSnapshotEngine` langsung mengembalikan `@` secara **bit-exact** ke kondisi semula.

### 1.3 Lisensi Open-Core (Apache-2.0), Merek Dagang, & Model Bisnis
Merilis OS AI agar dipercaya dunia sekaligus berkelanjutan secara finansial membutuhkan pemisahan yang jernih:
- **Inti Keamanan Wajib Terbuka (`LICENSE` Apache-2.0):** `guard/`, `proxy/`, `core/`, `broker/`, `shell/`, `os/`, & engine `release/` gratis diaudit oleh siapa pun. Kepercayaan pengguna lahir dari kode keamanan yang transparan, bukan janji pemasaran.
- **Perlindungan Merek (`TRADEMARK.md`):** Kode boleh di-fork di bawah Apache-2.0, tetapi merek **AVOM OS** dan identitas **Continuum Gate × Astral Violet** khusus untuk rilis resmi terverifikasi.
- **Model Open-Core (`docs/OPEN_CORE_COMMERCIAL_STRATEGY.md`):** Gratis untuk **Community**, berbayar opsional di **AVOM Pro** (CDN delta OTA & preset teruji), **AVOM Enterprise Fleet** (kebijakan `avom.toml` terpusat, SIEM log SHA-256, custom MOK PKI), serta **OEM Hardware & AVOM Academy**.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 08
Setelah menuntaskan Modul 08 (modul penutup seluruh seri AVOM Academy), kamu membuktikan di terminal bahwa:
1. OpenSSL 3.0 menghasilkan kunci **Ed25519** + sertifikat **UEFI MOK RSA-4096**, meloloskan manifest sah, dan menolak manifest yang diubah 1 byte.
2. `audit_repo_key_hygiene` memastikan nol kunci privat bocor di repositori.
3. `AtomicOtaUpdater` meloloskan upgrade terverifikasi, memblokir downgrade & pemicu AI tanpa L3, serta otomatis *rollback* bit-exact ke versi sebelumnya ketika *health check* gagal.
4. `python3 -m avom_release check-readiness` memvalidasi kelengkapan `LICENSE` Apache-2.0, `TRADEMARK.md`, `SECURITY.md`, dan dokumen komersialisasi.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | `cargo test`, Git (`abdurrahimworkspace`), & ekspor akhir `.docx`. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** Lab 8.1–8.4 (`OpenSSL 3.0`, `avom_release`, dan `tests/sprint7_release_demo.sh`). |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 8.1)

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/release:$PWD/os"
openssl version
```

---

### Lab 8.1 — Praktik OpenSSL Ed25519 Code Signing, RSA-4096 MOK, & Key Hygiene

**Tujuan Praktikum:** Menguji tanda tangan Ed25519 nyata, membuktikan kegagalan saat manifest diubah 1 byte atau diverifikasi kunci lain, menghasilkan MOK `RSA-4096` DER, dan memeriksa kebersihan kunci repositori.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/release:$PWD/os"

python3 -m avom_release sign-demo
```

**Output yang Harus Muncul:**
- JSON menampilkan `"algorithm": "ED25519"`, `"valid_signature_verified": true`, `"tamper_rejected": true`, `"wrong_pubkey_rejected": true`, `"mok_rsa_bits": 4096`, `"mok_der_bytes" > 500`, dan `"repo_key_hygiene_clean": true`.

---

### Lab 8.2 — Simulasi OTA Atomic A/B Update, Anti-Downgrade, & Auto-Rollback Btrfs

**Tujuan Praktikum:** Mempraktikkan upgrade OTA sah (`0.1.0 → 0.2.0`), penolakan AI tanpa L3 & anti-downgrade, serta membuktikan OS otomatis kembali bit-exact ke `0.2.0` saat upgrade `0.3.0` gagal *health check*.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/release:$PWD/os"

python3 -m avom_release ota-demo
```

**Output yang Harus Muncul:**
- JSON menampilkan `"upgrade_committed": true`, `"ai_ota_without_l3_blocked": true`, `"downgrade_blocked": true`, `"failed_healthcheck_status": "ROLLED_BACK"`, `"auto_rollback_bit_exact": true`, dan `"restored_version": "0.2.0"`.

---

### Lab 8.3 — Audit Legalitas Open-Core, Apache-2.0, Trademark, & Kesiapan Rilis

**Tujuan Praktikum:** Memastikan seluruh dokumen legal, merek dagang, kebijakan keamanan, label lisensi OCI di `os/Containerfile`, kebijakan signing/OTA, dan pemindaian anti-leak kunci privat sinkron 100%.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/release:$PWD/os"

python3 -m avom_release check-readiness
```

**Output yang Harus Muncul:**
- JSON menampilkan `"license": "Apache-2.0"`, `"containerfile_license_match": true`, `"trademark_policy_ok": true`, `"security_policy_ok": true`, `"key_hygiene.passed": true`, dan `"passed": true`.

---

### Lab 8.4 — Uji Suite Release Penuh Sprint 7 (Fase 5)

**Tujuan Praktikum:** Menjalankan seluruh unit test di `release/tests` bersama demo `sign-demo`, `ota-demo`, dan `check-readiness` dalam satu alur otomatis seperti di CI.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
bash tests/sprint7_release_demo.sh
```

**Output yang Harus Muncul:**
- `Ran 5 tests ... OK`, `PASS [2]`–`PASS [4]`, dan baris penutup `ALL SPRINT 7 RELEASE, SIGNING, OTA & COMMERCIAL READINESS TESTS PASSED`.

---

### Capstone Checklist Kelulusan AVOM Academy (Modul 01–08 Lengkap)
- [ ] **Modul 01–02:** `avom-guard` (`cargo test` + `tests/redteam_suite.sh`) dan MCP Proxy (`proxy/test_mcp.py`) lulus 100%.
- [ ] **Modul 03:** `AVOM Core` (`tests/sprint2_core_demo.sh`) router privacy + *Anti-Lag auto-unload* terverifikasi.
- [ ] **Modul 04:** `Display & Input Broker` (`tests/sprint3_broker_demo.sh`) memblokir klik virtual pada konfirmasi L3.
- [ ] **Modul 05:** `AVOM Shell` (`tests/sprint4_shell_demo.sh`) menjalankan branding *Continuum Gate × Astral Violet* & warna kustom bebas + `.avomignore`.
- [ ] **Modul 06:** `AVOM OS System Foundation` (`tests/sprint5_os_demo.sh`) memvalidasi `bootc`, `systemd`, kernel profile, Btrfs + Guard isolation, dan UEFI ISO staging.
- [ ] **Modul 07:** `Compat, Drivers & Full Red-Team` (`tests/sprint6_compat_redteam_demo.sh`) menggagalkan 10/10 serangan lintas seluruh lapisan.
- [ ] **Modul 08:** `Release, OTA & Commercialization` (`tests/sprint7_release_demo.sh`) memverifikasi Ed25519 signing, RSA-4096 MOK, Btrfs OTA rollback, dan kesiapan rilis Apache-2.0.

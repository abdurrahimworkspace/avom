# AVOM OS

**Autonomous Intelligence, Governed by Open-Source Independent Security**  
*Terinspirasi dari kata Latin Kuno **aevom** (*aevum*): era baru, masa hidup, aliran waktu tanpa putus, dan daya hidup (*vital force*).*

Repositori resmi untuk merancang dan membangun **AVOM OS**: sistem operasi berbasis AI (*AI-native*) yang cepat, ringan, dapat dikustomisasi penuh (*AVOM Shell*), netral terhadap model AI lokal maupun cloud (*AVOM Core*), dan dijaga oleh otoritas keamanan deterministik *open-source* (*AVOM Guard*).

## Dokumen Utama
- [Cetak Biru Teknis AVOM v2.0](docs/AVOM_BLUEPRINT_v2.md)
- [Roadmap Libur 2 Bulan (4 Sprint)](docs/ROADMAP_2MONTHS.md) — Jira Board: `abdurrahimworkspace.atlassian.net` (`AVOM`)
- [Kurikulum AVOM Academy (30% Teori / 70% Praktik)](curriculum/README.md)
- [Aturan Rekayasa, Dokumen & Git](docs/ENGINEERING_RULES.md)

## Status Saat Ini: Fase 0 — `avom-guard` v0.1
`guard/` berisi prototipe kerja **AVOM Guard v0.1** (Rust murni, nol dependensi crate eksternal):
- **Deterministic Policy Engine (`L0`–`L4` + Taint State)**: memblokir `L4`, memblokir `L3` pada sesi `UNTRUSTED`, dan memblokir akses jaringan saat sesi bertanda `SECRET` atau `UNTRUSTED`.
- **Kernel Sandbox (Linux)**: Landlock LSM (`openat` allowlist ketat), isolasi jaringan unprivileged (`CLONE_NEWUSER | CLONE_NEWNET`), `PR_SET_NO_NEW_PRIVS=1`, dan *environment variable scrubbing*.
- **Content-Addressed Snapshot & Instant Rollback**: *auto-snapshot* sebelum aksi `L2`/`L3` dan pemulihan instan bit-exact.
- **Tamper-Evident Audit Log**: catatan `audit.jsonl` berantai hash SHA-256 (`audit verify`).

## Build & Uji Cepat

### 1. Uji Unit di Windows
```powershell
cd guard
cargo test
```

### 2. Compile Static Linux Binary (`x86_64-unknown-linux-musl`)
```powershell
rustup target add x86_64-unknown-linux-musl
cd guard
cargo build --release --target x86_64-unknown-linux-musl
```

### 3. Jalankan Suite Uji Serang (*Red-Team*) di WSL2 Ubuntu
```bash
cp /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
bash /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/tests/redteam_suite.sh /tmp/avom-guard
```

### 4. Jalankan di Ubuntu 25.04 VirtualBox VM
Salin satu file binary statis `guard/target/x86_64-unknown-linux-musl/release/avom-guard` dan folder `tests/` ke dalam VM Ubuntu 25.04 (melalui Shared Folder atau `scp`), lalu jalankan perintah yang sama—tidak perlu menginstal Rust atau library tambahan di dalam VM.

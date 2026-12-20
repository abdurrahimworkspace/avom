# Kurikulum AVOM Academy: Membangun OS dari 0 Hingga Siap Jual

Kurikulum ini dirancang paralel dengan pembangunan nyata **AVOM OS**. Setiap modul mengikuti aturan keras **30% teori inti (padat, langsung ke mekanisme sistem)** dan **70% praktik langsung** (menulis kode Rust/Linux, menguji ke kernel, dan melakukan serangan uji terhadap komponen yang baru dibangun).

## Mengapa Pendekatan Ini Dipilih
- **Nol basa-basi:** Tidak ada pengulangan definisi panjang tanpa eksekusi. Setiap konsep teori wajib langsung berpasangan dengan implementasi kode atau eksperimen terminal.
- **Output Nyata:** Lulus seluruh modul berarti kamu tidak hanya paham teori sistem operasi, tetapi memiliki satu OS lengkap yang berjalan, teruji keamanannya, dan siap dikemas menjadi produk.
- **Disusun Bertahap:** Modul ditulis satu per satu mengikuti fase pengembangan AVOM agar materi selalu sinkron dengan kode aktual. Modul 02 sampai 08 akan ditulis tepat saat proyek memasuki fasenya.

---

## Peta 8 Modul Bertahap

| Modul | Fase | Judul & Fokus Teknis | Output Nyata di Repo | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Modul 01** | Fase 0 | Syscall, Kernel Security Boundary, & Sandbox Rust | `avom-guard` v0.1 (Landlock, NetNS, CAS Rollback, Audit Hash) | **TERSEDIA** |
| **Modul 02** | Fase 1 | Policy Deklaratif (`avom.toml`), `rlimit`, & AI Tool Proxy (MCP) | Guard v0.2 + `proxy/avom_mcp.py` + `test_mcp.py` | **TERSEDIA** |
| **Modul 03** | Fase 1–2 | Manajemen Memori, Proses, `cgroups v2`, & Performa Anti-Ngelag | `core/avom_core/` (Router, Quarantine, Anti-Lag Daemon) | **TERSEDIA** |
| **Modul 04** | Fase 2 | Grafis Modern Linux: Wayland, PipeWire, `libei`, & GUI Broker | `broker/avom_broker/` (Display, Capture, Input, L3 Hardware Gate) | **TERSEDIA** |
| **Modul 05** | Fase 3 | AVOM Shell, Compositor Adaptif, & Mesin Tema AI Custom | `shell/avom_shell/` (Custom Hex, Floating/Tiling/AI Flow, Prompt-to-Theme) | **TERSEDIA** |
| **Modul 06** | Fase 4A | Boot Process, Kernel Tuning ala CachyOS, Btrfs, & Immutable Image | `os/` (`Containerfile` `bootc`, `systemd` hardened, kernel profile, Btrfs, ISO stage) | **TERSEDIA** |
| **Modul 07** | Fase 4B | Kompatibilitas Aplikasi, Gaming (Proton/Wine), Driver, & Red-Teaming | `os/compat/` + `os/drivers/` + 10-vektor `redteam-audit` lintas 5 lapisan | **TERSEDIA** |
| **Modul 08** | Fase 5 | OTA Atomic Update, Code Signing, Lisensi Open-Core, & Komersialisasi | `release/` (OpenSSL Ed25519, RSA-4096 MOK, OTA A/B Btrfs rollback, Apache-2.0) | **TERSEDIA** |

---

## Cara Belajar Setiap Modul
1. **Siapkan Dua Terminal Berdampingan:**
   - **Terminal 1 · PowerShell (Windows):** Khusus perintah Rust (`cargo test`, `cargo build`), Git (`commit`/`push`), dan ekspor dokumen `.docx` (`C:\Users\abdurrahim\.gemini\antigravity\scratch\avom`). Toolchain `cargo` terpasang di Windows, **bukan** di WSL2.
   - **Terminal 2 · WSL2 Ubuntu:** Khusus menjalankan binary Linux `avom-guard`, uji batas kernel (`Landlock`, `NetNS`, `rlimit`), MCP proxy, dan `avom_core` (`/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`).
2. **Baca Bagian Teori (30%):** Pahami arsitektur, batas keamanan, dan cara kerja kernel yang dipakai.
3. **Kerjakan Semua Lab (70%):** Setiap lab di Modul 01–08 mencantumkan **Tujuan Praktikum**, **Terminal & Folder Kerja**, **Langkah Kerja**, **Output yang Harus Muncul**, dan **Troubleshooting Cepat**. Jangan pindah langkah sebelum output yang kamu lihat cocok.
4. **Wajib Lolos Kriteria Kelulusan:** Jangan melompat ke modul berikutnya sebelum seluruh checklist di akhir modul terbukti berjalan di terminal.

## Dokumen Saat Ini
- [Modul 01: Syscall, Kernel Security Boundary, & Sandbox Rust](modul-01-syscall-dan-kernel-sandbox.md)
- [Modul 02: Kebijakan Deklaratif (`avom.toml`), Resource Limits (`rlimit`), & AI Tool Proxy (MCP)](modul-02-policy-dan-mcp-proxy.md)
- [Modul 03: Memori, `cgroups v2`, Scheduler, & Arsitektur Anti-Ngelag AI](modul-03-memori-cgroups-dan-anti-lag.md)
- [Modul 04: Grafis Modern Linux: Wayland, PipeWire, `libei`, & GUI Broker](modul-04-wayland-dan-gui-broker.md)
- [Modul 05: AVOM Shell, Compositor Adaptif, & Mesin Tema AI Custom](modul-05-avom-shell-dan-tema-ai.md)
- [Modul 06: Boot Process, Kernel Tuning, Btrfs, & Immutable OS Image](modul-06-boot-kernel-btrfs-dan-immutable-os.md)
- [Modul 07: Kompatibilitas Aplikasi/Gaming, Driver GPU, & Full Red-Teaming](modul-07-kompatibilitas-gaming-driver-dan-redteam.md)
- [Modul 08: OTA Atomic Update, Code Signing, Secure Boot, & Komersialisasi](modul-08-ota-signing-secureboot-dan-komersialisasi.md)

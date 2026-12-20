# Strategi Lisensi Open-Core & Komersialisasi AVOM OS

Dokumen ini merangkum posisi produk **AVOM OS** agar tetap **100% dapat diaudit (*open-source*)** pada batas keamanannya sekaligus memiliki model bisnis sehat dari produk 0 hingga siap jual.

---

## 1. Prinsip Dasar: Mengapa Open-Core (Apache-2.0 Inti Keamanan)
Sesuai [Cetak Biru Teknis AVOM v2.0](AVOM_BLUEPRINT_v2.md):
- **Nol Black-Box di Satpam Sistem:** Pengguna teknis, studio kreator, maupun perusahaan tidak akan pernah mempercayakan kendali penuh OS kepada AI bila penjaganya tertutup. Karena itu `guard/`, `proxy/`, `core/`, `broker/`, `shell/`, `os/`, dan engine OTA `release/` dirilis **Apache-2.0**.
- **Perlindungan Merek Jelas:** Kode boleh di-fork secara terbuka, sementara merek **AVOM OS** dan identitas resmi **Continuum Gate × Astral Violet** dijaga lewat [TRADEMARK.md](../TRADEMARK.md).

---

## 2. Arsitektur Lapisan Produk & Monetisasi

| Paket / Kanal | Target Pengguna | Isi & Nilai Jual | Model Monetisasi |
| :--- | :--- | :--- | :--- |
| **AVOM Community (OSS)** | Developer, researcher, power user Linux | Seluruh 4 pilar (`guard`, `core`, `broker`, `shell`), fondasi `os/` (`bootc`, Btrfs, ISO builder), & engine OTA lokal (**Apache-2.0**) | **Gratis selamanya** — adopsi komunitas & audit keamanan terbuka |
| **AVOM Pro (Creator & Solo)** | Content creator, gamer lokal, indie dev | CDN OTA delta cepat berkecepatan tinggi, image ISO rilis resmi bertanda tangan Ed25519 + profil driver GPU siap pakai, preset tema AI studio, & paketan model lokal ringan teruji | Langganan bulanan / tahunan opsional atau donasi rilis |
| **AVOM Enterprise Fleet** | Tim engineering, agensi AI, studio | Kebijakan `avom.toml` terpusat untuk ratusan perangkat, agregator **audit log SHA-256** terpusat (SIEM), server signing MOK UEFI khusus perusahaan, & SLA dukungan | Lisensi per-seat / dukungan enterprise tahunan |
| **Hardware OEM & Education** | Vendor mini-PC/laptop AI & kampus/bootcamp | Pre-install AVOM OS teroptimasi hardware + **AVOM Academy** (**Modul 01–08** kurasi + lab interaktif siap kelas/ebook) | Royalti OEM / lisensi pelatihan & kurikulum |

---

## 3. Daftar Periksa Kesiapan Rilis (`release/avom_release/compliance.py`)
1. `LICENSE` (**Apache-2.0** lengkap), `TRADEMARK.md`, dan `SECURITY.md` tersedia dan sinkron dengan `os/Containerfile`.
2. Kebijakan `release/signing-policy.toml` (`ED25519`, `RSA-4096 MOK`) dan `release/ota-channels.toml` lolos validasi *fail-closed*.
3. Pemindaian `audit_repo_key_hygiene` memastikan **0 file atau blok kunci privat** tersimpan di repositori publik.

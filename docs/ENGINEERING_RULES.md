# Aturan Rekayasa & Dokumentasi AVOM

Dokumen ini menjadi pedoman permanen dalam membangun **AVOM OS** beserta kurikulumnya pada repositori `https://github.com/abdurrahimworkspace/avom`.

## 1. Aturan Dokumen (`.docx`, `.pdf`, Word, dan sejenisnya)
- **Warna Teks:** Gunakan **100% font hitam (`#000000`)** untuk seluruh teks—termasuk heading, paragraf, daftar, header/isi tabel, blok kode, dan catatan kaki.
- **Latar Belakang & Sorotan:** **Dilarang memakai highlight atau background berwarna** di belakang teks, header tabel, maupun blok kode. Seluruh latar harus transparan/polos. Struktur cukup dibentuk lewat garis tepi hitam tipis (`#000000`) dan tipografi yang rapi.
- **Pengecualian:** Gambar, diagram visual, atau aset desain grafis boleh menggunakan warna sesuai kebutuhannya.

## 2. Aturan Kurikulum
- **Rasio 30% Teori / 70% Praktik:** Teori hanya memuat inti teknis yang langsung terpakai (*full daging*, terstruktur, jelas, nol basa-basi). Porsi 70% berupa lab langsung di terminal, bedah kode nyata AVOM, modifikasi, dan verifikasi.
- **Disusun Bertahap:** Modul ditulis bertahap mengikuti fase pembangunan nyata proyek AVOM (tidak dibuat sekaligus), sehingga setiap modul selalu sinkron dengan kode yang sedang berjalan.

## 3. Aturan Git & GitHub
- **Commit & Push Berkelanjutan:** Setiap penambahan, perubahan, perbaikan, atau penghapusan fitur/dokumen harus di-commit dengan pesan yang jelas lalu di-push ke `https://github.com/abdurrahimworkspace/avom`.
- **Selektif & Bersih:** Hanya commit dan push file sumber, dokumentasi, skrip, tes, serta bahan kurikulum yang dibutuhkan.
- **Dilarang Push:** `guard/target/`, binary hasil compile, file rahasia/kredensial (`.env`, `*.key`, `*.pem`, `*secret*`), state runtime lokal (`guard-state/`, `.avom-guard/`), dan file sementara (`*.tmp`, `*.log`).

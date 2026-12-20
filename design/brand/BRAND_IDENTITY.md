# AVOM OS — Fondasi Identitas Visual & Filosofi Merek

> *Simple, quiet, sovereign, auditable.*  
> Berakar dari **aevom** (Latin Kuno untuk *aevum*: era baru, waktu tanpa putus, dan daya hidup/*vital force*).

---

## 1. Filosofi Desain

Sebagian besar produk AI modern terjebak pada dua klise visual: gradient ungu-biru neon yang berisik atau ikon otak/robot murahan. **AVOM OS mengambil arah berlawanan:**

1. **Kemewahan Tenang (*Quiet Sovereign Luxury*):** Seperti jam tangan Swiss atau Leica—permukaan gelap tenang (`Obsidian Void`), garis tipis presisi (`1px` *titanium hairline*), dan ruang bernapas luas (*whitespace*).
2. **Keamanan yang Terlihat Tanpa Menakut-nakuti:** Hanya ada 2–3 bentuk geometris murni per lambang; batas keamanan (*Guard*) dan inti AI (*Core*) langsung terasa menyatu sekaligus terpisah.
3. **Terbaca di Semua Ukuran:** Setiap lambang dibuat di atas kanvas `512×512` tanpa detail tipis yang pecah saat diperkecil ke **icon taskbar `16×16`**.

---

## 2. Tiga Konsep Logo Utama

| Konsep | Bentuk Geometris | Makna Filosofis (*aevom*) | File Vektor SVG |
| :--- | :--- | :--- | :--- |
| **01. Aevom Apex** | Monolit huruf **A** terpancung presisi di puncak, merangkul **inti bulat** yang melayang bebas | Arsitektur Guard yang kokoh melindungi inti AI otonom yang hidup di dalamnya tanpa menyentuh dinding batas | [Dark](concept-01-aevom-apex-dark.svg) · [Mono](concept-01-aevom-apex-mono.svg) · [Lockup](concept-01-aevom-apex-lockup.svg) |
| **02. Continuum Gate** | Chevron **A** naik & **V** turun membentuk jam pasir *aevom*, terpisah oleh **gerbang horizontal Ring-0** | Aliran waktu & kecerdasan yang terus bergerak, selalu melewati gerbang keamanan deterministik sebelum menyentuh kernel | [Dark](concept-02-continuum-gate-dark.svg) · [Mono](concept-02-continuum-gate-mono.svg) · [Lockup](concept-02-continuum-gate-lockup.svg) |
| **03. Open Monolith** | Cincin terbuka diagonal **66°** di kanan atas + **percikan inti 4-sisi (*vital spark*)** | Prinsip *open-source & auditable*: perisai yang sengaja terbuka untuk diaudit publik, mengawal daya hidup AI di jantungnya | [Dark](concept-03-open-monolith-dark.svg) · [Mono](concept-03-open-monolith-mono.svg) · [Lockup](concept-03-open-monolith-lockup.svg) |

---

## 3. Sistem Warna (*Color Tokens*)

### Permukaan Dasar (90% Area Shell & UI)
- `Obsidian Void` — **`#090A0C`** *(Latar utama desktop/boot screen — hitam pekat matte, bukan hitam mati `#000` di UI)*
- `Graphite Glass` — **`#121418`** *(Panel kaca tipis, dock, dan jendela sistem)*
- `Titanium Hairline` — **`#242830`** *(Garis pembatas `1px` tajam, jauh lebih elegan dari bayangan tebal)*
- `Alabaster` — **`#F5F5F3`** *(Teks utama & ikon versi gelap)*
- `Platinum Gray` — **`#8E95A2`** *(Teks sekunder & metadata)*

### Pilihan Aksen Merek (*Signature Accent* — pilih 1)
- **Opsi A — `Champagne Titanium` (`#D4AF6A`):** Eksklusif, berwibawa, hangat di atas Obsidian.
- **Opsi B — `Pure Monolith` (`#F5F5F3`):** Ultra-minimalis monokrom murni (gaya Dieter Rams / Teenage Engineering / Nothing).
- **Opsi C — `Glacier Frost` (`#7DD3FC`):** Dingin, presisi tinggi, bernuansa teknologi Wayland bersih ala CachyOS/Hyprland modern.

### Token Semantik Keamanan (*AVOM Guard Only*)
Hanya muncul saat sistem berkomunikasi soal status keamanan (jangan dipakai sebagai hiasan):
- `Guard Safe (L0–L2 Clean)`: Emerald **`#34D399`**
- `Guard Attention (L3 Hardware-Only / Secret)`: Amber **`#F59E0B`**
- `Guard Deny / Taint Block (L4 / Injection)`: Crimson **`#EF4444`**

---

## 4. Tipografi & Aturan Pakai

- **Display & Wordmark:** `Space Grotesk` (atau fallback geometric sans), huruf kapital dengan *tracking* lebar (`letter-spacing: 0.35em` untuk **`A V O M`**).
- **UI Body (AVOM Shell):** `Inter` untuk keterbacaan bersih di monitor HiDPI maupun VirtualBox.
- **Terminal & Log Audit:** `JetBrains Mono` (tabular numerals).
- **Aturan Clear-Space & Ukuran Minimum:** Minimal `25%` ruang kosong di sekeliling mark; ukuran minimum ikon UI **`16×16 px`**.
- **Aturan Dokumen `.docx`:** Seluruh laporan & kurikulum wajib memakai varian `-mono.svg` (**`#000000` murni di atas latar transparan**).

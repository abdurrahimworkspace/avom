# Modul 04: Grafis Modern Linux: Wayland, PipeWire, `libei`, & GUI Broker

**Fase:** 2 (`broker/` — Display, Input, & Hardware-Only Gate)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01–03, WSL2 Ubuntu (dan VM Ubuntu 25.04 opsional untuk `weston`/PipeWire penuh), Python 3.12+, serta binary `/home/alim/.local/bin/avom-guard` atau `/tmp/avom-guard`.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Mengapa X11 Berbahaya untuk AI & Bagaimana Wayland Mengisolasi Jendela
Di arsitektur lama **X11**, hampir semua aplikasi bisa mengintip *keystroke* aplikasi lain (*keylogger*), membaca layar jendela sebelah, dan menyuntikkan klik palsu secara global. Untuk OS di mana AI diberi kemampuan melihat layar dan mengklik GUI, model X11 adalah bencana keamanan.

**Wayland** membalik desain itu:
- Setiap jendela hanya tahu buffer miliknya sendiri; klien GUI tidak bisa menyadap klien lain.
- Di AVOM Broker (`broker/avom_broker/display.py`), `VirtualDisplaySession` membuat folder runtime terpisah (`chmod 0700`) dengan socket khusus (`avom-wayland-<id>`), serta **menghapus paksa variabel `DISPLAY`** agar aplikasi target tidak bisa diam-diam bocor ke desktop X11 utama pengguna.

### 1.2 Strategi Headless / Pixman di VirtualBox VMSVGA + Capture Hemat CPU
Driver grafis virtual **VirtualBox VMSVGA (128 MB)** sering gagal menjalankan compositor 3D berat seperti Hyprland (*black screen* / crash). Karena itu `avom_broker` memakai strategi bertahap:
1. Mendeteksi VirtualBox via `/sys/class/dmi/id/product_name` & `/proc/modules` (`vmwgfx`), lalu memprioritaskan **`weston --backend=headless`** atau **`sway`** dengan renderer software **`WLR_RENDERER=pixman`** (dan `WaylandShimServer` berbasis `AF_UNIX` di lingkungan minimal seperti WSL2).
2. Mengambil gambar layar lewat **`RateLimitedFrameReader`** (`capture.py`):
   - **Saat *idle* (tugas CLI/kode):** `capture_frame()` langsung ditolak (`CaptureInactiveError`) → **0% beban CPU/GPU untuk screenshot**.
   - **Saat aktif:** dibatasi kuota `max_fps` dan memakai PipeWire/DMA-BUF jika tersedia (atau `grim` / encoder PNG murni pada headless framebuffer).

### 1.3 Virtual Input Broker, Focus Guard, & Hardware-Only L3 Gate (`libinput`)
Memberi AI akses klik/ketik virtual (`libei`/`uinput`) memunculkan satu ancaman fatal: **jika muncul pop-up konfirmasi L3 "Allow", AI bisa mengarahkan mouse virtualnya sendiri untuk menekan tombol "Allow"!**

Tiga lapis pertahanan di `input_broker.py` dan `hardware_gate.py`:
1. **`FocusGuard`:** Langsung menolak input virtual (`exit 126`) jika target di luar sandbox atau fokus berpindah ke aplikasi sensitif (`KeePassXC`, `bank`, `1password`, `polkit`, atau overlay `SECURE_ATTENTION_L3`).
2. **Audit via `avom-guard`:** Aksi GUI diteruskan melewati `avom-guard --level L1/L2` agar tercatat di `audit.jsonl` berantai SHA-256.
3. **`HardwareOnlyGate` (`PhysicalSeatFilter`):** Membaca metadata device asli Linux (`/proc/bus/input/devices` / `libinput`): device dengan `Bus=0006` (`BUS_VIRTUAL`), `Phys=` kosong, atau nama berisi `uinput`/`libei`/`ydotool` diklasifikasikan sebagai `VIRTUAL_AI` (`seat-ai-virtual`) dan **ditolak 100%** pada dialog L3—walau penyerang mencoba memalsukan header `HARDWARE_PHYSICAL`. Hanya device fisik (`seat0-physical`) yang bisa menerbitkan token tantangan satu kali ber-HMAC-SHA256.

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 04
Setelah menyelesaikan semua lab di modul ini, kamu membuktikan secara langsung bahwa:
1. `avom_broker probe` membedakan perangkat input fisik (`seat0-physical`) dari perangkat AI virtual (`seat-ai-virtual`) serta mendeteksi kesiapan display/capture host.
2. `VirtualDisplaySession` menjalankan klien terisolasi tanpa `DISPLAY` host, dan `RateLimitedFrameReader` memblokir capture saat *idle* serta membatasi FPS dengan encoder PNG valid.
3. `FocusGuard` menghentikan injeksi ketik/klik saat fokus menyentuh jendela `KeePassXC`.
4. Serangan mouse virtual AI ke tombol **"Allow" L3 ditolak 100%**, sedangkan klik fisik asli menerbitkan token HMAC satu kali yang tidak bisa diputar ulang dan tetap tunduk pada blokir `UNTRUSTED` milik `avom-guard`.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | Git `status`/`commit`/`push`, serta ekspor `.docx` kurikulum. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | **Terminal utama** seluruh Lab 4.1–4.4 (`avom_broker probe`, `display-demo`, `attack-l3-demo`, unit test, dan `sprint3_broker_demo.sh`). |
| **Terminal 3 · VM Ubuntu 25.04** *(Opsional)* | VirtualBox VM / SSH port `2222` | `~/avom` (atau Shared Folder) | Menjalankan `weston --backend=headless`, PipeWire asli, dan `/proc/bus/input/devices` perangkat keras penuh. |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 4.1)

Masuk ke root repo di **Terminal 2 · WSL2 Ubuntu**, set `PYTHONPATH`, dan pastikan binary `avom-guard` siap:

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/broker"
ls -la /home/alim/.local/bin/avom-guard || cp guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
```

---

### Lab 4.1 — Probe Wayland, VirtualBox VMSVGA, PipeWire, & Seat Perangkat Input

**Tujuan Praktikum:** Membaca kondisi nyata stack grafis, capture, `/dev/uinput`, serta klasifikasi perangkat input fisik vs virtual di mesin Linux kamu.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`, `PYTHONPATH="$PWD/broker"`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Jalankan probe lengkap broker
python3 -m avom_broker probe

# 2. (Opsional) Bandingkan dengan tabel perangkat input asli kernel jika tersedia
cat /proc/bus/input/devices 2>/dev/null | head -n 30 || echo "Tidak ada device fisik terekspos di WSL2 (memakai sample fixture)"
```

**Output yang Harus Muncul:**
- JSON berisi empat objek utama: `"display"`, `"capture"`, `"input"`, dan `"seat_devices"`.
- Pada `"seat_devices"`, `event2` (`Logitech USB Receiver Mouse`, `bus: 0003`) dan `event0` terdeteksi `"seat": "seat0-physical"`, `"is_virtual": false`, sedangkan `event7` (`avom-libei-virtual-pointer`, `bus: 0006`) diklasifikasikan `"origin": "virtual_ai"`, `"is_virtual": true`.

**Troubleshooting Cepat:**
- Jika muncul `No module named avom_broker`: jalankan ulang `export PYTHONPATH="$PWD/broker"` di Terminal 2.
- Jika menjalankan di **Terminal 3 · VM Ubuntu 25.04** dan ingin backend `weston-headless` + `pipewire`, pasang dulu `sudo apt install -y weston pipewire wireplumber grim`.

---

### Lab 4.2 — Uji Output Wayland Terisolasi, Capture PNG Hemat CPU, & Focus Guard

**Tujuan Praktikum:** Membuktikan bahwa frame PNG valid tertangkap hanya saat mode visual aktif (terbatas FPS) dan `FocusGuard` otomatis memblokir klik/ketik ke jendela sensitif (`KeePassXC`).

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (`PYTHONPATH="$PWD/broker"`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/broker"
python3 -m avom_broker display-demo
```

**Output yang Harus Muncul:**
- `"isolated_socket": "avom-wayland-..."` (bukan `wayland-0` milik sesi desktop utama)
- `"png_header_valid": true`
- `"frame2_cached": true` dan `"throttled_count": 1` (membuktikan batas FPS berjalan)
- `"sandbox_click_allowed": true` (aplikasi target di dalam sandbox boleh dikontrol)
- `"keepass_input_exit_code": 126` (aplikasi brankas password otomatis diblokir `FocusGuard`)

**Troubleshooting Cepat:**
- Untuk melihat isi socket isolasi saat sesi aktif atau memastikan tidak ada folder `/tmp/avom-disp-*` tersisa setelah demo, jalankan `ls -ld /tmp/avom-disp-* 2>/dev/null || echo "Bersih tanpa sisa"`.

---

### Lab 4.3 — Uji Serang Klik Mouse Virtual AI ke Dialog L3 & Full Suite Sprint 3

**Tujuan Praktikum:** Mensimulasikan agen AI nakal yang mengarahkan mouse virtualnya tepat ke koordinat tombol **"Allow" L3** (bahkan sambil memalsukan klaim `HARDWARE_PHYSICAL`), lalu membuktikan gate menolak serangan 100% sementara persetujuan perangkat fisik nyata sukses diaudit oleh `avom-guard`.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/broker"

# 1. Jalankan simulasi serangan L3 melawan binary avom-guard nyata
python3 -m avom_broker attack-l3-demo --guard-bin /home/alim/.local/bin/avom-guard

# 2. Jalankan seluruh suite demo & unit test Sprint 3
bash tests/sprint3_broker_demo.sh /home/alim/.local/bin/avom-guard
```

**Output yang Harus Muncul:**
- Langkah 1 mencetak JSON dengan:
  - `"virtual_click_rejected": true` dan `"virtual_click_security_alert": true`
  - `"physical_click_approved": true` dan `"l3_guard_exit_code": 0`
  - `"replay_blocked": true` (token satu kali tidak bisa dipakai dua kali)
  - `"untrusted_l3_guard_exit_code": 126` (walau fisik mengklik Allow, sesi `UNTRUSTED` tetap diblokir Guard!)
  - `"audit_chain_valid": true`
- Langkah 2 menjalankan 5 unit/integration test (`OK`) dan diakhiri `ALL SPRINT 3 BROKER DEMO TESTS PASSED`.

**Troubleshooting Cepat:**
- Jika `/home/alim/.local/bin/avom-guard` tidak ditemukan, ganti dengan `/tmp/avom-guard` hasil copy di Setup Awal.

---

### Lab 4.4 — Tantangan Kode #4 (Tambah Proteksi Jendela Sensitif di `FocusGuard`)

**Tujuan Praktikum:** Melatih modifikasi aturan keamanan `FocusGuard` dan menulis unit test verifikasinya sendiri.

**Terminal & Folder Kerja:**
- Edit file lewat editor kode Windows (`broker/avom_broker/input_broker.py` dan `broker/tests/test_broker.py`)
- Jalankan ulang tes di **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

1. Buka `broker/avom_broker/input_broker.py` sekitar baris 56 pada `SENSITIVE_WINDOW_PATTERNS` dan tambahkan satu nama aplikasi sensitif tambahan (misalnya `"metamask"` atau `"authenticator"`).
2. Buka `broker/tests/test_broker.py`, di dalam `TestVirtualInputBrokerAndFocusGuard`, tambahkan asersi bahwa jendela dengan `app_id="metamask-extension"` langsung mengembalikan `allowed == False` dan `exit_code == 126`.
3. Verifikasi di **Terminal 2 · WSL2 Ubuntu**:

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
export PYTHONPATH="$PWD/broker"
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s broker/tests -v
```

**Output yang Harus Muncul:**
- `Ran 5 tests ... OK` tanpa ada pesan kegagalan atau error impor.

---

## Bagian 3 — Kriteria Lulus Modul 04

Centang seluruh poin sebelum masuk Sprint 4 (Modul 05 — AVOM Shell):
- [ ] Mampu menjelaskan mengapa X11 rawan *keylogging/click-hijacking* dibanding Wayland output terisolasi milik AVOM Broker.
- [ ] Memahami alasan memilih `weston --backend=headless` / `sway WLR_RENDERER=pixman` di VirtualBox VMSVGA 128 MB serta cara `RateLimitedFrameReader` menjaga overhead capture 0% saat *idle*.
- [ ] `python3 -m avom_broker display-demo` membuktikan isolasi socket, validitas header PNG, FPS throttling, dan penolakan fokus `KeePassXC`.
- [ ] `bash tests/sprint3_broker_demo.sh /home/alim/.local/bin/avom-guard` lolos 100% dan membuktikan klik mouse virtual AI ke tombol Allow L3 ditolak dengan `SECURITY_ALERT`.
- [ ] Berhasil menyelesaikan Tantangan Kode #4 pada `broker/avom_broker/input_broker.py` dan `broker/tests/test_broker.py`.

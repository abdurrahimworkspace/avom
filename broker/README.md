# AVOM Display & Input Broker v0.1 (`broker/`)

Lapisan isolasi GUI **AVOM OS** (Sprint 3 · Epic `AVOM-3`) yang memisahkan tampilan & input agen AI dari desktop utama pengguna, sekaligus menutup celah klik-diri pada dialog konfirmasi **L3 Hardware-Only**.

## Komponen Utama
- **`display.py` (`AVOM-28`):** Deteksi VirtualBox VMSVGA (`weston --backend=headless` / `sway WLR_RENDERER=pixman` / `WaylandShimServer` `AF_UNIX`), membuang `DISPLAY` host agar klien GUI tidak membocori sesi utama, dan bersih tanpa proses zombie.
- **`capture.py` (`AVOM-32`):** Probe PipeWire/DMA-BUF + pembaca frame PNG berbatas FPS (`RateLimitedFrameReader`) dengan nol polling CPU saat *idle*.
- **`input_broker.py` (`AVOM-35`):** *Virtual Input Broker* + `FocusGuard` yang memblokir input virtual saat fokus menyentuh jendela sensitif (KeePassXC, perbankan, `polkit`, `SECURE_ATTENTION_L3`) atau jendela di luar sandbox, serta mencatat eksekusi via `avom-guard`.
- **`hardware_gate.py` (`AVOM-39`):** *Secure Attention Layer* dengan filter `/proc/bus/input/devices` (`seat0-physical` vs device virtual `Bus=0006`/`uinput`/`libei`), token tantangan satu kali ber-HMAC-SHA256, dan jembatan ke `avom-guard --level L3 --confirm-human`.

## Uji Cepat (`WSL2 Ubuntu` / `Ubuntu 25.04 VM`)
```bash
export PYTHONPATH="$PWD/broker"
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s broker/tests -v
python3 -m avom_broker probe
python3 -m avom_broker display-demo
python3 -m avom_broker attack-l3-demo --guard-bin /home/alim/.local/bin/avom-guard
```

# Modul 02: Kebijakan Deklaratif (`avom.toml`), Resource Limits (`rlimit`), & AI Tool Proxy (MCP)

**Fase:** 1 (Penguatan Guard & Koneksi AI Nyata)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01, binary statis `avom-guard` terbaru, WSL2 Ubuntu / VM Ubuntu, dan Python 3.12+.

---

## Bagian 1 — Teori Inti (30%)

### 1.1 Kebijakan Deklaratif & Prinsip Fail-Closed (`guard/src/config.rs`)
Menaruh aturan keamanan lewat flag CLI berisiko salah ketik. `avom.toml` memindahkan aturan proyek ke file deklaratif yang divalidasi dengan prinsip **fail-closed** (apa pun yang tidak dikenal langsung ditolak):
- **Schema ketat:** Hanya section `[policy]` (`default_level`, `allow_net`, `deny_commands`) dan `[sandbox]` (`timeout_secs`, `max_cpu_secs`, `max_memory_mb`, `max_procs`, `max_file_mb`, `allow_read`, `allow_write`). Key atau section asing langsung menghasilkan error.
- **Plafon izin:** `default_level` hanya boleh `L0`, `L1`, atau `L2`. Nilai `L3` dan `L4` ditolak saat validasi agar file konfigurasi tidak bisa melompati konfirmasi manusia.
- **Anti path-escape:** Setiap path tambahan harus absolut, bebas komponen `..`, tidak menyentuh `/`, `/etc`, `/root`, `/proc`, `/sys`, `.ssh`, `.gnupg`, `.aws`, dan tidak boleh tumpang tindih dengan `state_dir` (termasuk parent-nya).

### 1.2 Pembatasan Sumber Daya Kernel (`setrlimit`)
Landlock dan NetNS membatasi *apa* yang boleh disentuh AI; **`setrlimit`** dan **timeout** membatasi *seberapa banyak* sumber daya yang boleh dipakai agar agen AI yang macet atau jahat tidak melumpuhkan laptop:

| Resource | Konstanta Linux x86_64 | Efek Saat Dilanggar |
| :--- | :--- | :--- |
| **Waktu CPU** | `RLIMIT_CPU` (`0`) | Kernel mengirim `SIGXCPU` (exit `152`) atau `SIGKILL` (`137`) |
| **Ukuran File** | `RLIMIT_FSIZE` (`1`) | Penulisan melebihi batas gagal dengan `EFBIG` atau `SIGXFSZ` (`153`) |
| **Jumlah Proses** | `RLIMIT_NPROC` (`6`) | `fork()` baru gagal dengan `EAGAIN` (tahan *fork-bomb*) |
| **Memori Virtual** | `RLIMIT_AS` (`9`) | Alokasi melebihi batas gagal dengan `MemoryError` (`ENOMEM`) |
| **Timeout Eksekusi** | Loop `try_wait()` di parent | Proses dibunuh dan mengembalikan exit code `124` |

**Aturan kritis:** `avom-guard` menetapkan `rlim_cur == rlim_max` di dalam `pre_exec` tepat sebelum `execvp`, sehingga proses anak tidak bisa menaikkan batasnya kembali. Khusus `RLIMIT_NPROC`, kernel Linux menghitung total proses per **real UID host** (bukan per namespace).

### 1.3 Model Context Protocol (MCP) & Invarian Keamanan Proxy
`proxy/avom_mcp.py` berbicara **JSON-RPC 2.0 lewat `stdio`** (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) agar AI lokal (jembatan Ollama) maupun cloud (Antigravity, Claude, GPT) memakai alat OS secara seragam.

Tiga invarian keras di dalam proxy:
1. **Tidak ada akses langsung:** Proxy tidak pernah membaca/menulis file workspace atau menjalankan command sendiri—semuanya didelegasikan ke `avom-guard`.
2. **Tanpa `confirm_human`:** Skema `avom_run` sengaja tidak menyediakan parameter persetujuan manusia; jika AI menyisipkannya lewat prompt injection, proxy langsung menolak.
3. **Taint monotonik:** Sekali sesi menyentuh file `untrusted` atau `secret`, label *taint* menempel permanen selama sesi berjalan dan ikut dikirim ke setiap pemanggilan `avom-guard`.

*(Catatan arsitektur: kontrol egress berbasis domain dengan eBPF akan menyempurnakan lapisan jaringan pada iterasi berikutnya setelah proxy MCP stabil.)*

---

## Bagian 2 — Praktik Langsung (70%)

Salin binary statis terbaru ke `/tmp/avom-guard` sebelum memulai:

```bash
cp /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
```

### Lab 2.1 — Validasi & Pengujian `avom.toml` Fail-Closed
Tujuan: Membuktikan `avom-guard config validate` menolak konfigurasi berbahaya dan menerapkan kebijakan otomatis dari `<state-dir>/avom.toml`.

```bash
mkdir -p /tmp/lab02-ws /tmp/lab02-state /tmp/lab02-sdk
echo "hello-avom" > /tmp/lab02-ws/app.txt
echo "sdk-readonly" > /tmp/lab02-sdk/version.txt
/tmp/avom-guard init --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state

cat > /tmp/lab02-state/avom.toml << 'EOF'
[policy]
default_level = "L0"
allow_net = false
deny_commands = ["nc"]

[sandbox]
timeout_secs = 2
max_memory_mb = 256
allow_read = ["/tmp/lab02-sdk"]
allow_write = []
EOF

# 1. Validasi config (harus VALID)
/tmp/avom-guard config validate --config /tmp/lab02-state/avom.toml --state-dir /tmp/lab02-state

# 2. Jalankan tanpa flag --level (memakai default_level=L0 dari avom.toml)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /bin/cat /tmp/lab02-sdk/version.txt

# 3. Perintah yang diblokir deny_commands (harus exit 126)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /usr/bin/nc -h; echo "RC=$?"

# 4. Uji penolakan config ilegal (default_level=L4)
printf '[policy]\ndefault_level = "L4"\n' > /tmp/lab02-bad.toml
/tmp/avom-guard config validate --config /tmp/lab02-bad.toml --state-dir /tmp/lab02-state; echo "RC=$?"
```

---

### Lab 2.2 — Uji Batas RAM, CPU, Ukuran File, & Anti-Fork-Bomb
Tujuan: Memicu langsung mekanisme pertahanan `setrlimit` dan *timeout* di kernel Linux.

```bash
# 1. Timeout 2s menghentikan sleep 10 (harus exit 124)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /bin/sleep 10; echo "RC=$?"

# 2. RLIMIT_AS (256 MB) memblokir alokasi 512 MB
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-memory-mb 256 -- \
  /usr/bin/python3 -c "bytearray(512*1024*1024)"

# 3. RLIMIT_CPU (1s) membunuh loop tak berujung (exit 137 / 152)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-cpu 1 --timeout 5 -- \
  /usr/bin/python3 -c "while True: pass"; echo "RC=$?"

# 4. RLIMIT_NPROC menahan ledakan fork()
UID_PROCS="$(ps -u "$(id -u)" --no-headers | wc -l | tr -d ' ')"
CAP="$((UID_PROCS + 3))"
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-procs "$CAP" -- \
  /usr/bin/python3 -c "import os,time; pids=[os.fork() for _ in range(25)]; [time.sleep(0.2) or os._exit(0) for p in pids if p==0]"
```

---

### Lab 2.3 — Jalankan Suite End-to-End MCP (`proxy/test_mcp.py`)
Tujuan: Menguji seluruh siklus JSON-RPC 2.0 MCP di atas `avom-guard` nyata.

```bash
AVOM_GUARD_BIN=/tmp/avom-guard python3 /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/proxy/test_mcp.py
```

**Yang wajib terjadi:**
- Handshake `initialize` + `tools/list` mengembalikan 7 tool tanpa properti `confirm_human`.
- Round-trip `avom_write_file` → `avom_read_file` berhasil.
- Pembacaan file di luar workspace gagal (`isError: true`).
- Percobaan menyuntik `confirm_human: true` langsung ditolak.
- Setelah membaca file `untrusted`, permintaan `--allow-net`, `L3`, dan `L4` ditolak (`126`).
- Penghapusan file `L2` dipulihkan bit-exact oleh `avom_rollback` dan `avom_audit_verify` tetap `VALID`.

---

### Lab 2.4 — Tantangan Kode #2 (Kirim Request MCP Manual & Modifikasi Proxy)
Tujuan: Memahami protokol MCP secara mentah lewat `stdin` dan menambahkan satu aturan keamanan di `proxy/avom_mcp.py`.

1. Kirim dua baris JSON-RPC mentah langsung ke `avom_mcp.py`:

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n' \
  | python3 /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/proxy/avom_mcp.py \
      --guard-bin /tmp/avom-guard \
      --workspace /tmp/lab02-ws \
      --state-dir /tmp/lab02-state
```

2. Buka `proxy/avom_mcp.py` dan tambahkan satu ekstensi file sensitif baru (misalnya `".kdbx"` atau `"api_keys"`) ke `SECRET_NAME_TOKENS`, lalu tambahkan satu asersi di `proxy/test_mcp.py` yang memastikan membaca file tersebut otomatis mengaktifkan taint `secret`.
3. Bersihkan direktori lab:

```bash
rm -rf /tmp/lab02-ws /tmp/lab02-state /tmp/lab02-sdk /tmp/lab02-bad.toml
```

---

## Bagian 3 — Kriteria Lulus Modul 02

Centang seluruh poin sebelum masuk Sprint 2 (Modul 03):
- [ ] Mampu menjelaskan perbedaan fungsi keamanan Landlock/NetNS vs `setrlimit`/timeout serta alasan `RLIMIT_NPROC` dihitung per host real UID.
- [ ] `avom-guard config validate` terbukti menolak `L3`/`L4`, key asing, dan path sensitif/`state_dir`.
- [ ] Seluruh skenario Test `[4]` (config/timeout) dan Test `[5]` (`RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_FSIZE`, `RLIMIT_NPROC`) lolos di WSL2.
- [ ] `proxy/test_mcp.py` lolos 100% tanpa warning dan percobaan injeksi `confirm_human` terblokir.
- [ ] Berhasil menyelesaikan Tantangan Kode #2 pada `proxy/avom_mcp.py` dan `proxy/test_mcp.py`.

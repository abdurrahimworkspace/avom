# Modul 02: Kebijakan Deklaratif (`avom.toml`), Resource Limits (`rlimit`), & AI Tool Proxy (MCP)

**Fase:** 1 (Penguatan Guard & Koneksi AI Nyata)  
**Rasio:** 30% Teori Inti / 70% Praktik Nyata  
**Prasyarat:** Lulus Modul 01, binary statis `avom-guard` terbaru, WSL2 Ubuntu, dan Python 3.12+ di WSL2.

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

---

## Bagian 2 — Praktik Langsung (70%)

### Tujuan Praktikum Modul 02
Setelah menyelesaikan semua lab di modul ini, kamu membuktikan secara langsung bahwa:
1. Konfigurasi per-proyek `avom.toml` gagal secara aman (*fail-closed*) bila disusupi nilai berbahaya seperti `default_level = "L4"` atau path `state_dir`.
2. Kernel Linux menghentikan proses AI yang serakah waktu, CPU, RAM, disk, atau melakukan serangan *fork-bomb* sebelum laptop ikut hang.
3. Jembatan AI **MCP Proxy** (`proxy/avom_mcp.py`) memaksa seluruh AI klien melewati `avom-guard` dengan taint monotonik dan tanpa celah `confirm_human`.

### Peta Terminal yang Harus Dibuka

| Label Terminal | Aplikasi / Shell | Folder Awal | Dipakai Untuk Apa |
| :--- | :--- | :--- | :--- |
| **Terminal 1 · PowerShell (Windows)** | Windows PowerShell / Terminal | `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom` | Cek atau kompilasi ulang binary Linux (`cargo build --release --target x86_64-unknown-linux-musl`) jika berubah, plus Git. |
| **Terminal 2 · WSL2 Ubuntu** | Ubuntu (WSL2) | `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom` | Validasi `avom.toml`, uji serangan `rlimit`/timeout, menjalankan `proxy/test_mcp.py`, dan mengirim JSON-RPC mentah ke proxy MCP. |

### Setup Awal (Jalankan 1 Kali Sebelum Lab 2.1)

Pastikan `/tmp/avom-guard` memakai binary Linux terbaru:

```bash
# [Terminal 2 · WSL2 Ubuntu]
# Folder: /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
cp guard/target/x86_64-unknown-linux-musl/release/avom-guard /tmp/avom-guard
chmod +x /tmp/avom-guard
/tmp/avom-guard status
```

**Output yang Harus Muncul:**
- `/tmp/avom-guard status` mencetak `landlock_abi : 7` (atau `>= 1`) dan `userns_netns : OK`.

**Troubleshooting Cepat:**
- Jika binary belum ada, buka **Terminal 1 · PowerShell Windows**, masuk ke `C:\Users\abdurrahim\.gemini\antigravity\scratch\avom`, lalu jalankan `cargo build --manifest-path guard/Cargo.toml --release --target x86_64-unknown-linux-musl`.

---

### Lab 2.1 — Validasi & Pengujian `avom.toml` Fail-Closed

**Tujuan Praktikum:** Membuktikan bahwa `avom-guard` otomatis membaca aturan proyek dari `<state-dir>/avom.toml`, mengizinkan folder tambahan (`allow_read`) secara selektif, memblokir command terlarang (`deny_commands`), dan menolak config ilegal (`L4`).

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di folder `/tmp`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Siapkan workspace, state-dir, dan folder SDK read-only
mkdir -p /tmp/lab02-ws /tmp/lab02-state /tmp/lab02-sdk
echo "hello-avom" > /tmp/lab02-ws/app.txt
echo "sdk-readonly" > /tmp/lab02-sdk/version.txt
/tmp/avom-guard init --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state

# 2. Tulis file kebijakan deklaratif avom.toml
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

# 3. Validasi config (harus VALID)
/tmp/avom-guard config validate --config /tmp/lab02-state/avom.toml --state-dir /tmp/lab02-state

# 4. Jalankan tanpa flag --level (otomatis memakai default_level=L0 + allow_read /tmp/lab02-sdk)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /bin/cat /tmp/lab02-sdk/version.txt

# 5. Uji perintah terlarang deny_commands ("nc") -> ditolak Policy Engine sebelum exec (RC=126)
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /usr/bin/nc -h
echo "RC_DENY_NC=$?"

# 6. Uji fail-closed pada config ilegal default_level=L4 (harus RC=2 atau bukan 0)
printf '[policy]\ndefault_level = "L4"\n' > /tmp/lab02-bad.toml
/tmp/avom-guard config validate --config /tmp/lab02-bad.toml --state-dir /tmp/lab02-state
echo "RC_BAD_TOML=$?"
```

**Output yang Harus Muncul:**
- Langkah 3: `[AVOM Guard] Config VALID: /tmp/lab02-state/avom.toml` beserta ringkasan `default_level : L0`, `timeout_secs : 2`, `max_memory_mb : 256`, `deny_commands : nc`.
- Langkah 4: mencetak `sdk-readonly` dan `exit_code : 0`.
- Langkah 5: `[AVOM Guard] DENIED` dengan alasan `Command 'nc' is explicitly denied by avom.toml policy.` dan `RC_DENY_NC=126` (tetap diblokir meski `nc` tidak dipakai betulan).
- Langkah 6: pesan error penolakan `default_level` dan `RC_BAD_TOML` bukan `0`.

**Troubleshooting Cepat:**
- Jangan hapus `/tmp/lab02-ws` dan `/tmp/lab02-state` dahulu karena masih dipakai langsung oleh **Lab 2.2** dan **Lab 2.4**.

---

### Lab 2.2 — Uji Batas Timeout, RAM, CPU, & Anti-Fork-Bomb (`setrlimit`)

**Tujuan Praktikum:** Memicu 4 jenis serangan sumber daya (*hang*, rakus RAM, loop CPU 100%, dan *fork-bomb*) dan membuktikan kernel menghentikan semuanya tepat pada batasnya tanpa membuat WSL2/Windows ngelag.

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu**

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
# 1. Timeout 2 detik (dari avom.toml) membunuh sleep 10 -> wajib RC_TIMEOUT=124
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state -- /bin/sleep 10
echo "RC_TIMEOUT=$?"

# 2. RLIMIT_AS (256 MB) memblokir alokasi 512 MB dengan MemoryError
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-memory-mb 256 -- \
  /usr/bin/python3 -c "
try:
    bytearray(512 * 1024 * 1024)
    print('GAGAL_LOLOS')
except MemoryError:
    print('TERBLOKIR_RLIMIT_AS: MemoryError (256 MB limit)')
"

# 3. RLIMIT_CPU (1 detik) membunuh infinite loop Python -> wajib RC_CPU=137 atau 152
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-cpu 1 --timeout 5 -- \
  /usr/bin/python3 -c "while True: pass"
echo "RC_CPU=$?"

# 4. RLIMIT_NPROC menahan serangan fork() di UID + 3 proses
UID_PROCS="$(ps -u "$(id -u)" --no-headers | wc -l | tr -d ' ')"
CAP="$((UID_PROCS + 3))"
/tmp/avom-guard run --workspace /tmp/lab02-ws --state-dir /tmp/lab02-state --level L0 --max-procs "$CAP" -- \
  /usr/bin/python3 -c "
import errno, os, signal, time
pids = []
blocked = False
for _ in range(25):
    try:
        pid = os.fork()
    except OSError as e:
        if e.errno == errno.EAGAIN:
            blocked = True
            break
        raise
    if pid == 0:
        time.sleep(0.2)
        os._exit(0)
    pids.append(pid)
for p in pids:
    os.kill(p, signal.SIGTERM)
    os.waitpid(p, 0)
print(f'FORK_BOMB_TERTAHAN={blocked} (anak_sempat_lahir={len(pids)}, cap={CAP})')
"
```

**Output yang Harus Muncul:**
- Uji 1: `timeout : 2s (TIMED OUT)` dan `RC_TIMEOUT=124`.
- Uji 2: `TERBLOKIR_RLIMIT_AS: MemoryError (256 MB limit)`.
- Uji 3: `RC_CPU=137` atau `152` dalam ~1–2 detik (loop mati otomatis).
- Uji 4: `FORK_BOMB_TERTAHAN=True` dengan `anak_sempat_lahir` maksimal 3 (tidak pernah mencapai 25).

**Troubleshooting Cepat:**
- Jika Uji 4 mencetak `FORK_BOMB_TERTAHAN=False`: berarti ada proses lain di UID Linux-mu yang baru saja mati saat `CAP` dihitung; ulangi baris `UID_PROCS=...` sampai `print(...)` sekali lagi.

---

### Lab 2.3 — Jalankan Suite End-to-End MCP (`proxy/test_mcp.py`)

**Tujuan Praktikum:** Menguji satu siklus hidup penuh server MCP nyata di atas `avom-guard` (handshake tool, tulis/baca file, penolakan `confirm_human`, eskalasi *taint*, rollback, dan audit verify).

**Terminal & Folder Kerja:** **Terminal 2 · WSL2 Ubuntu** (di `/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom`)

**Langkah Kerja:**

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
AVOM_GUARD_BIN=/tmp/avom-guard python3 proxy/test_mcp.py
```

**Output yang Harus Muncul:**
- `test_full_mcp_security_lifecycle (__main__.TestAvomMcpEndToEnd.test_full_mcp_security_lifecycle) ... ok`
- `Ran 1 test ... OK` (membuktikan 7 tool terdaftar tanpa `confirm_human`, injeksi `confirm_human: true` ditolak, file `untrusted` mengunci jaringan & L3, dan rollback berhasil).

**Troubleshooting Cepat:**
- Jika muncul `FileNotFoundError` pada `avom-guard`: pastikan `AVOM_GUARD_BIN=/tmp/avom-guard` tertulis di awal perintah dan `/tmp/avom-guard` executable.

---

### Lab 2.4 — Tantangan Kode #2 (Kirim JSON-RPC MCP Manual & Modifikasi Proxy)

**Tujuan Praktikum:** Melihat persis seperti apa pesan JSON-RPC mentah yang dipertukarkan oleh klien AI (Antigravity/Claude/Ollama) dengan `avom_mcp.py`, lalu melatih modifikasi rule keamanan di Python proxy.

**Terminal & Folder Kerja:**
- Langkah 1 & 3: **Terminal 2 · WSL2 Ubuntu**
- Langkah 2: Editor kode (buka `proxy/avom_mcp.py` dan `proxy/test_mcp.py`)

**Langkah Kerja:**

1. Kirim 2 pesan JSON-RPC mentah (`initialize` lalu `tools/list`) langsung ke `stdin` proxy di **Terminal 2 · WSL2 Ubuntu**:

```bash
# [Terminal 2 · WSL2 Ubuntu]
cd /mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n' \
  | python3 proxy/avom_mcp.py \
      --guard-bin /tmp/avom-guard \
      --workspace /tmp/lab02-ws \
      --state-dir /tmp/lab02-state
```

2. Buka `proxy/avom_mcp.py` (sekitar baris 30–39 pada `SECRET_NAME_TOKENS`), tambahkan satu pola file sensitif baru (misalnya `".kdbx"` atau `"api_keys"`), lalu buka `proxy/test_mcp.py` dan tambahkan satu skenario pengujian bahwa membaca file tersebut otomatis mengaktifkan taint `secret`.
3. Jalankan ulang `AVOM_GUARD_BIN=/tmp/avom-guard python3 proxy/test_mcp.py` di **Terminal 2 · WSL2 Ubuntu**, lalu bersihkan file latihan:

```bash
# [Terminal 2 · WSL2 Ubuntu]
AVOM_GUARD_BIN=/tmp/avom-guard python3 proxy/test_mcp.py
rm -rf /tmp/lab02-ws /tmp/lab02-state /tmp/lab02-sdk /tmp/lab02-bad.toml
```

**Output yang Harus Muncul:**
- Langkah 1 mengeluarkan 2 baris JSON valid (`id: 1` berisi `serverInfo` `avom-guard-mcp`, `id: 2` berisi 7 tool termasuk `avom_run` tanpa field `confirm_human`).
- Langkah 3 kembali mencetak `Ran 1 test ... OK`.

**Troubleshooting Cepat:**
- Pastikan tidak ada typo koma pada tuple `SECRET_NAME_TOKENS` di `proxy/avom_mcp.py` (misalnya selalu akhiri item dengan koma).

---

## Bagian 3 — Kriteria Lulus Modul 02

Centang seluruh poin sebelum masuk Modul 03:
- [ ] Mampu menjelaskan perbedaan fungsi keamanan Landlock/NetNS vs `setrlimit`/timeout serta alasan `RLIMIT_NPROC` dihitung per host real UID.
- [ ] `avom-guard config validate` terbukti menolak `L3`/`L4`, key asing, dan path sensitif/`state_dir`.
- [ ] Seluruh skenario Lab 2.1–2.2 (`timeout 124`, `RLIMIT_AS`, `RLIMIT_CPU`, `RLIMIT_NPROC`) lolos di WSL2 Ubuntu.
- [ ] `proxy/test_mcp.py` lolos 100% dan percobaan injeksi `confirm_human` terblokir.
- [ ] Berhasil menyelesaikan Tantangan Kode #2 pada `proxy/avom_mcp.py` dan `proxy/test_mcp.py`.

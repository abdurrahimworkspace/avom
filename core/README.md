# AVOM Core v0.1 (`core/`)

Orkestrator AI netral-model untuk **AVOM OS** (Python stdlib murni, nol *dependency* eksternal):
- **Hybrid Model Router (`router.py`, `providers.py`):** Routing deterministik antara LLM lokal (`OllamaLocalProvider`) dan cloud (`CloudApiProvider`). Sesi `SECRET` dikunci wajib ke lokal; mode *offline* otomatis *fallback* ke lokal.
- **Monotonic Taint & Dual-LLM Quarantine (`taint.py`, `quarantine.py`):** Melacak `SECRET`/`UNTRUSTED` secara permanen per sesi, memproses data asing di model karantina tanpa hak tool (`tools_allowed=False`), dan mengeksekusi aksi melalui `avom-guard`.
- **Daemon Anti-Ngelag (`lifecycle.py`):** Memantau `/proc/meminfo`, PSI (`/proc/pressure/memory`), proses berat, dan `cgroups v2` (dengan *fallback* user-space `unload`/terminasi worker di WSL2) untuk melepaskan RAM model AI lokal dalam hitungan milidetik.

## Perintah CLI Cepat
```bash
PYTHONPATH=core python3 -m avom_core status
PYTHONPATH=core python3 -m avom_core route --complexity complex --taint secret
PYTHONPATH=core python3 -m avom_core watchdog-demo --alloc-mb 64
```

## Uji Unit & Integrasi
```bash
AVOM_GUARD_BIN=/home/alim/.local/bin/avom-guard python3 -m unittest discover -s core/tests -v
```

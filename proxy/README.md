# AVOM MCP / Tool Proxy (`avom_mcp.py`)

Jembatan **Model Context Protocol (MCP)** berbasis *stdio JSON-RPC 2.0* (Python stdlib murni, nol *dependency* eksternal) yang memaksa **LLM lokal (Ollama) maupun cloud (Claude, GPT, Antigravity)** mengeksekusi setiap aksi file dan terminal melalui **`avom-guard`**.

```text
[AI Client: Antigravity / Claude / GPT / Ollama]
                     |
           MCP stdio JSON-RPC 2.0
                     v
[avom_mcp.py: monotonic taint, no confirm_human]
                     |
            CLI subprocess call
                     v
[avom-guard: Policy L0-L4 + Landlock + NetNS + rlimit + CAS + Audit]
```

## Tools yang Diekspos
| Tool | Level Guard | Keterangan |
| :--- | :--- | :--- |
| `avom_status` | Read-only | Cek kapabilitas kernel, audit chain, dan *taint* sesi aktif |
| `avom_run` | `L0`–`L4` | Jalankan perintah di sandbox (tanpa `confirm_human`!) |
| `avom_read_file` | `L0` | Baca file lewat `/bin/cat` di dalam Landlock; otomatis *taint* bila file berlabel sensitif/`untrusted` |
| `avom_write_file` | `L2` | Tulis file lewat stdin + *auto-snapshot* CAS |
| `avom_rollback` | `L3` (Guard) | Pulihkan workspace ke snapshot terbaru atau ID tertentu |
| `avom_audit_verify` | Read-only | Verifikasi rantai hash SHA-256 `audit.jsonl` |
| `avom_mark_taint` | Monotonic | Tambah label `untrusted`/`secret` permanen pada sesi |

## Contoh Konfigurasi MCP Client (WSL2 / Linux)
```json
{
  "mcpServers": {
    "avom-guard": {
      "command": "python3",
      "args": [
        "/path/to/avom/proxy/avom_mcp.py",
        "--guard-bin", "/tmp/avom-guard",
        "--workspace", "/path/to/project",
        "--state-dir", "/path/to/guard-state"
      ]
    }
  }
}
```

## Uji End-to-End (WSL2 / Linux)
```bash
AVOM_GUARD_BIN=/tmp/avom-guard python3 proxy/test_mcp.py
```

## Setup Antigravity di Windows → WSL2 (`~/.gemini/config/mcp_config.json`)
Agar Antigravity di Windows langsung memakai `avom-guard` di kernel Linux WSL2:

```json
{
  "mcpServers": {
    "avom-guard": {
      "command": "wsl.exe",
      "args": [
        "-d", "Ubuntu", "--", "python3",
        "/mnt/c/Users/abdurrahim/.gemini/antigravity/scratch/avom/proxy/avom_mcp.py",
        "--guard-bin", "/home/alim/.local/bin/avom-guard",
        "--workspace", "/home/alim/avom-sandbox",
        "--state-dir", "/home/alim/.local/state/avom-guard"
      ]
    }
  }
}
```

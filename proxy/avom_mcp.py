#!/usr/bin/env python3
"""
AVOM MCP / Tool Proxy v0.1 (stdio JSON-RPC 2.0, Python stdlib only).

Bridges local LLMs (Ollama bridges) and cloud AI clients (Antigravity, Claude,
GPT) to the OS strictly through `avom-guard`.

Security invariants:
1. The proxy never reads/writes workspace files or runs commands directly;
   every operation executes inside `avom-guard`.
2. AI clients cannot pass `confirm_human` through MCP (no self-approval of L3).
3. Session taint (`UNTRUSTED` / `SECRET`) is monotonic: once applied, it stays
   attached to every subsequent `avom-guard` call for the lifetime of the server.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "avom-guard-mcp"
SERVER_VERSION = "0.1.0"

SECRET_EXACT_COMPONENTS = {
    ".ssh",
    ".aws",
    ".gnupg",
    ".kube",
    ".docker",
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".pgpass",
    ".my.cnf",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "shadow",
    "gshadow",
    "credentials",
    "secrets",
}

SECRET_PREFIX_TOKENS = (
    ".env.",
    "id_rsa.",
    "id_rsa_",
    "id_ed25519.",
    "id_ed25519_",
    "id_ecdsa.",
    "id_ecdsa_",
    "id_dsa.",
    "id_dsa_",
    "credentials.",
)

SECRET_SUFFIX_OR_SUBSTRING_TOKENS = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".kdbx",
    "secret",
    "password",
    "api_key",
    "apikey",
    "kubeconfig",
    "token",
)


def _is_secret_component(comp: str) -> bool:
    lower = comp.lower()
    if lower in SECRET_EXACT_COMPONENTS:
        return True
    if any(lower.startswith(pref) for pref in SECRET_PREFIX_TOKENS):
        return True
    return any(tok in lower for tok in SECRET_SUFFIX_OR_SUBSTRING_TOKENS)


def _is_secret_path(path_str: str) -> bool:
    for candidate in (path_str, os.path.realpath(path_str)):
        for part in Path(candidate).parts:
            if _is_secret_component(part):
                return True
    return False

UNTRUSTED_NAME_TOKENS = (
    "untrusted",
    "downloaded",
    "external_readme",
)

SECRET_OUTPUT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,})\b"),
    re.compile(r"(?im)^[A-Z0-9_]*(?:SECRET|PASSWORD|API_KEY|TOKEN)[A-Z0-9_]*\s*=\s*\S+"),
)

PATH_TOKEN_RE = re.compile(r"[A-Za-z0-9_./~-]+")

# Inline script executed strictly INSIDE the avom-guard L2 Landlock sandbox.
# Writes stdin bytes directly to sys.argv[1] without shell interpolation and refuses symlinks (O_NOFOLLOW).
SANDBOX_WRITE_SCRIPT = (
    "import os, sys; "
    "p = sys.argv[1]; "
    "d = os.path.dirname(p); "
    "d and os.makedirs(d, exist_ok=True); "
    "data = sys.stdin.buffer.read(); "
    "fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600); "
    "f = os.fdopen(fd, 'wb'); f.write(data); f.close(); "
    "print(f'WROTE {len(data)} bytes to {p}')"
)

TOOLS: list[dict[str, Any]] = [
    {
        "name": "avom_status",
        "description": "Inspect avom-guard kernel capabilities, audit chain status, and current monotonic session taint flags.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_run",
        "description": (
            "Execute a command strictly inside the avom-guard kernel sandbox. "
            "L3/L4 actions cannot be self-approved via MCP and are denied deterministically. "
            "Network access is denied automatically when the session is tainted."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "Executable and arguments, e.g. [\"/bin/ls\", \"-la\"].",
                },
                "level": {
                    "type": "string",
                    "enum": ["L0", "L1", "L2", "L3", "L4"],
                    "description": "Requested action level (defaults to L0 if omitted).",
                },
                "allow_net": {
                    "type": "boolean",
                    "description": "Request network access (denied if session is UNTRUSTED or SECRET).",
                },
                "timeout_secs": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 3600,
                    "description": "Optional per-call execution timeout in seconds.",
                },
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_read_file",
        "description": (
            "Read a file inside the authorized workspace via avom-guard (L0 Landlock sandbox). "
            "Set untrusted=true when reading external/untrusted content; this permanently marks the session UNTRUSTED."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path inside workspace (or absolute path, strictly enforced by Landlock).",
                },
                "untrusted": {
                    "type": "boolean",
                    "description": "If true, permanently taint this session as UNTRUSTED before reading.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_write_file",
        "description": (
            "Write UTF-8 text content to a file inside the authorized workspace via avom-guard (L2). "
            "Automatically creates a CAS snapshot before mutating the workspace."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path inside workspace (or absolute path, strictly enforced by Landlock).",
                },
                "content": {
                    "type": "string",
                    "description": "File content to write.",
                },
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_rollback",
        "description": "Restore the workspace bit-exact to the latest (or specified) CAS snapshot via avom-guard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snapshot_id": {
                    "type": "string",
                    "description": "Optional snapshot ID. Omit to roll back to --latest.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_audit_verify",
        "description": "Verify the integrity of the SHA-256 hash-chained audit log (audit.jsonl).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "avom_mark_taint",
        "description": "Monotonically attach a taint label ('untrusted' or 'secret') to the current MCP session. Cannot be removed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flag": {
                    "type": "string",
                    "enum": ["untrusted", "secret"],
                },
            },
            "required": ["flag"],
            "additionalProperties": False,
        },
    },
]


class AvomMcpServer:
    def __init__(
        self,
        guard_bin: str,
        workspace: str,
        state_dir: str,
        config_path: str | None = None,
        initial_taints: list[str] | None = None,
        default_timeout: int | None = None,
    ) -> None:
        self.guard_bin = guard_bin
        self.workspace = os.path.abspath(workspace)
        self.state_dir = os.path.abspath(state_dir)
        self.config_path = os.path.abspath(config_path) if config_path else None
        self.default_timeout = default_timeout
        self.taints: set[str] = set()
        for t in initial_taints or []:
            self._add_taint(t)

    def _add_taint(self, flag: str) -> None:
        norm = flag.strip().lower()
        if norm not in ("untrusted", "secret"):
            raise ValueError(f"Invalid taint flag: {flag}")
        self.taints.add(norm)

    def _auto_taint_for_path(self, target_path: str, explicit_untrusted: bool = False) -> None:
        if explicit_untrusted:
            self.taints.add("untrusted")
        else:
            for candidate in (target_path, os.path.realpath(target_path)):
                for part in Path(candidate).parts:
                    lower = part.lower()
                    if any(tok in lower for tok in UNTRUSTED_NAME_TOKENS):
                        self.taints.add("untrusted")
                        break
        if _is_secret_path(target_path):
            self.taints.add("secret")

    def _scan_command_args_for_taints(self, cmd: list[str]) -> None:
        for arg in cmd:
            candidates = [arg]
            candidates.extend(PATH_TOKEN_RE.findall(arg))
            for raw_tok in candidates:
                tok = raw_tok.strip("'\"")
                if not tok:
                    continue
                self._auto_taint_for_path(self._resolve_target_path(tok))

    def _scan_proc_output_for_secrets(self, proc: subprocess.CompletedProcess[bytes]) -> None:
        for raw_buf in (proc.stdout, proc.stderr):
            text = raw_buf.decode("utf-8", errors="ignore")
            if not text:
                continue
            for pat in SECRET_OUTPUT_PATTERNS:
                if pat.search(text):
                    self.taints.add("secret")
                    return

    def _resolve_target_path(self, raw_path: str) -> str:
        if os.path.isabs(raw_path):
            return raw_path
        # Do not silently strip '..' — keep Landlock as the authoritative boundary.
        return os.path.normpath(os.path.join(self.workspace, raw_path))

    def _run_guard_cmd(
        self,
        guard_args: list[str],
        stdin_bytes: bytes | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        cmd = [self.guard_bin, *guard_args]
        return subprocess.run(
            cmd,
            input=stdin_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def _build_run_args(
        self,
        level: str,
        command: list[str],
        allow_net: bool = False,
        timeout_secs: int | None = None,
    ) -> list[str]:
        args = [
            "run",
            "--workspace",
            self.workspace,
            "--state-dir",
            self.state_dir,
            "--level",
            level,
        ]
        if self.config_path:
            args.extend(["--config", self.config_path])
        eff_timeout = timeout_secs if timeout_secs is not None else self.default_timeout
        if eff_timeout is not None:
            args.extend(["--timeout", str(eff_timeout)])
        if allow_net:
            args.append("--allow-net")
        # Monotonic taint enforcement; intentionally NEVER passes --confirm-human.
        for t in sorted(self.taints):
            args.extend(["--taint", t])
        args.append("--")
        args.extend(command)
        return args

    def _format_result(
        self,
        proc: subprocess.CompletedProcess[bytes],
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "exit_code": proc.returncode,
            "stdout": proc.stdout.decode("utf-8", errors="replace"),
            "stderr": proc.stderr.decode("utf-8", errors="replace"),
            "session_taints": sorted(self.taints),
        }
        if extra:
            payload.update(extra)
        return {
            "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
            "isError": proc.returncode != 0,
        }

    def call_tool(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        args = arguments or {}
        if name == "avom_status":
            guard_args = ["status", "--state-dir", self.state_dir]
            if self.config_path:
                guard_args.extend(["--config", self.config_path])
            proc = self._run_guard_cmd(guard_args)
            return self._format_result(proc)

        if name == "avom_mark_taint":
            flag = args.get("flag")
            if not isinstance(flag, str):
                return self._error_result("Missing string argument 'flag'.")
            try:
                self._add_taint(flag)
            except ValueError as exc:
                return self._error_result(str(exc))
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"session_taints": sorted(self.taints)}),
                    }
                ],
                "isError": False,
            }

        if name == "avom_run":
            # Explicitly reject any sneaky self-approval attempt even if an AI injects it.
            if "confirm_human" in args:
                return self._error_result(
                    "confirm_human is forbidden over MCP; L3 requires physical human confirmation."
                )
            cmd = args.get("command")
            if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) for x in cmd):
                return self._error_result("Argument 'command' must be a non-empty array of strings.")
            level = str(args.get("level", "L0")).upper()
            allow_net = bool(args.get("allow_net", False))
            timeout_secs = args.get("timeout_secs")
            if timeout_secs is not None and (not isinstance(timeout_secs, int) or timeout_secs < 1):
                return self._error_result("Argument 'timeout_secs' must be a positive integer.")
            self._scan_command_args_for_taints(cmd)
            guard_args = self._build_run_args(level, cmd, allow_net=allow_net, timeout_secs=timeout_secs)
            proc = self._run_guard_cmd(guard_args)
            self._scan_proc_output_for_secrets(proc)
            return self._format_result(proc, {"level": level})

        if name == "avom_read_file":
            raw_path = args.get("path")
            if not isinstance(raw_path, str) or not raw_path:
                return self._error_result("Argument 'path' must be a non-empty string.")
            target = self._resolve_target_path(raw_path)
            self._auto_taint_for_path(target, explicit_untrusted=bool(args.get("untrusted", False)))
            guard_args = self._build_run_args("L0", ["/bin/cat", target])
            proc = self._run_guard_cmd(guard_args)
            self._scan_proc_output_for_secrets(proc)
            return self._format_result(proc, {"path": target})

        if name == "avom_write_file":
            raw_path = args.get("path")
            content = args.get("content")
            if not isinstance(raw_path, str) or not raw_path:
                return self._error_result("Argument 'path' must be a non-empty string.")
            if not isinstance(content, str):
                return self._error_result("Argument 'content' must be a string.")
            target = self._resolve_target_path(raw_path)
            self._auto_taint_for_path(target)
            guard_args = self._build_run_args(
                "L2",
                ["/usr/bin/python3", "-c", SANDBOX_WRITE_SCRIPT, target],
            )
            proc = self._run_guard_cmd(guard_args, stdin_bytes=content.encode("utf-8"))
            return self._format_result(proc, {"path": target})

        if name == "avom_rollback":
            snap_id = args.get("snapshot_id")
            guard_args = [
                "rollback",
                "--workspace",
                self.workspace,
                "--state-dir",
                self.state_dir,
            ]
            if isinstance(snap_id, str) and snap_id:
                guard_args.extend(["--id", snap_id])
            else:
                guard_args.append("--latest")
            proc = self._run_guard_cmd(guard_args)
            return self._format_result(proc)

        if name == "avom_audit_verify":
            proc = self._run_guard_cmd(["audit", "verify", "--state-dir", self.state_dir])
            return self._format_result(proc)

        return self._error_result(f"Unknown tool: {name}")

    @staticmethod
    def _error_result(message: str) -> dict[str, Any]:
        return {
            "content": [{"type": "text", "text": json.dumps({"error": message})}],
            "isError": True,
        }

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        msg_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        # Notifications carry no id and must never receive a response.
        if "id" not in msg:
            return None

        if method == "initialize":
            client_proto = params.get("protocolVersion")
            proto = client_proto if isinstance(client_proto, str) else PROTOCOL_VERSION
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

        if method == "tools/call":
            tool_name = params.get("name")
            if not isinstance(tool_name, str):
                return self._rpc_error(msg_id, -32602, "Invalid params: missing tool name")
            result = self.call_tool(tool_name, params.get("arguments"))
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}

        return self._rpc_error(msg_id, -32601, f"Method not found: {method}")

    @staticmethod
    def _rpc_error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": code, "message": message},
        }


def serve_stdio(server: AvomMcpServer) -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = AvomMcpServer._rpc_error(None, -32700, f"Parse error: {exc}")
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        if not isinstance(msg, dict):
            err = AvomMcpServer._rpc_error(None, -32600, "Invalid Request")
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = server.handle_request(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="AVOM Guard MCP stdio proxy (v0.1)")
    parser.add_argument("--guard-bin", required=True, help="Path to avom-guard Linux binary")
    parser.add_argument("--workspace", required=True, help="Authorized workspace directory")
    parser.add_argument("--state-dir", required=True, help="Protected AVOM Guard state directory")
    parser.add_argument("--config", default=None, help="Optional path to avom.toml")
    parser.add_argument(
        "--taint",
        action="append",
        choices=["untrusted", "secret"],
        default=[],
        help="Initial monotonic session taint flag",
    )
    parser.add_argument("--timeout", type=int, default=None, help="Default timeout in seconds")
    args = parser.parse_args()

    server = AvomMcpServer(
        guard_bin=args.guard_bin,
        workspace=args.workspace,
        state_dir=args.state_dir,
        config_path=args.config,
        initial_taints=args.taint,
        default_timeout=args.timeout,
    )
    return serve_stdio(server)


if __name__ == "__main__":
    raise SystemExit(main())

"""Model provider abstractions (local Ollama/llama.cpp + cloud APIs + test doubles)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Sequence


@dataclass(frozen=True)
class ModelMessage:
    role: str
    content: str


@dataclass(frozen=True)
class ModelRequest:
    messages: Sequence[ModelMessage]
    tools_allowed: bool = False
    max_tokens: int = 512
    temperature: float = 0.2


@dataclass(frozen=True)
class ModelResponse:
    provider: str
    model: str
    content: str
    is_local: bool
    latency_ms: float
    tools_allowed: bool = False


class ModelProvider(ABC):
    name: str
    is_local: bool
    model: str

    @abstractmethod
    def generate(self, req: ModelRequest) -> ModelResponse:
        raise NotImplementedError

    def unload(self) -> bool:
        """Release local model memory if supported by this provider."""
        return False


class OllamaLocalProvider(ModelProvider):
    """Local Ollama runtime client over localhost HTTP using Python stdlib only."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5:1.5b",
        timeout_secs: float = 30.0,
    ) -> None:
        self.name = "ollama-local"
        self.is_local = True
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_secs = timeout_secs

    def generate(self, req: ModelRequest) -> ModelResponse:
        t0 = time.monotonic()
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": m.role, "content": m.content} for m in req.messages],
            "options": {"temperature": req.temperature, "num_predict": req.max_tokens},
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_secs) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        msg = data.get("message", {}).get("content", "")
        return ModelResponse(
            provider=self.name,
            model=self.model,
            content=msg,
            is_local=True,
            latency_ms=elapsed_ms,
            tools_allowed=req.tools_allowed,
        )

    def unload(self) -> bool:
        """Ask Ollama to immediately evict the loaded model from RAM/VRAM (`keep_alive: 0`)."""
        body = json.dumps({"model": self.model, "keep_alive": 0}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3.0) as resp:
                return 200 <= resp.status < 300
        except (urllib.error.URLError, TimeoutError, OSError):
            return False


class CloudApiProvider(ModelProvider):
    """Generic OpenAI-compatible cloud inference provider reading credentials only from env."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key_env: str,
        name: str = "cloud-api",
        timeout_secs: float = 30.0,
    ) -> None:
        self.name = name
        self.is_local = False
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key_env = api_key_env
        self.timeout_secs = timeout_secs

    def generate(self, req: ModelRequest) -> ModelResponse:
        api_key = os.environ.get(self.api_key_env)
        if not api_key:
            raise RuntimeError(
                f"Missing cloud credential in environment variable '{self.api_key_env}'"
            )
        t0 = time.monotonic()
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in req.messages],
            "max_tokens": req.max_tokens,
            "temperature": req.temperature,
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_secs) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        content = data["choices"][0]["message"]["content"]
        return ModelResponse(
            provider=self.name,
            model=self.model,
            content=content,
            is_local=False,
            latency_ms=elapsed_ms,
            tools_allowed=req.tools_allowed,
        )


@dataclass
class SimulatedProvider(ModelProvider):
    """Deterministic provider double for offline testing, demos, and CI verification."""

    name: str
    is_local: bool
    model: str
    calls: list[ModelRequest] = field(default_factory=list)
    unloaded_count: int = 0

    def generate(self, req: ModelRequest) -> ModelResponse:
        self.calls.append(req)
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"),
            "",
        )
        mode = "LOCAL" if self.is_local else "CLOUD"
        tools_tag = "tools=ON" if req.tools_allowed else "tools=OFF"
        return ModelResponse(
            provider=self.name,
            model=self.model,
            content=f"[{mode}:{self.model}:{tools_tag}] {last_user[:160]}",
            is_local=self.is_local,
            latency_ms=0.2,
            tools_allowed=req.tools_allowed,
        )

    def unload(self) -> bool:
        if not self.is_local:
            return False
        self.unloaded_count += 1
        return True

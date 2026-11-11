"""LocalLLM: a minimal streaming chat client for a local model, standard library only.

backend="ollama"  native Ollama API (/api/chat): sets the context window (num_ctx) per request, which Ollama's
                  OpenAI-compatible endpoint cannot; Ollama's default window is far too small for the skill.
backend="openai"  any OpenAI-compatible server: LM Studio, llama.cpp server, vLLM, ... (host without /v1).
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from typing import Callable

_THINK = re.compile(r"<think>.*?</think>\s*", re.S)


def _print(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


class LocalLLM:
    def __init__(self, model: str = "qwen3.8:27b", host: str = "http://localhost:11434", *,
                 backend: str = "ollama", num_ctx: int = 40960, temperature: float = 0.6, top_p: float = 0.95,
                 think: bool | str | None = None, show_thinking: bool = False, keep_alive: str = "30m",
                 api_key: str | None = None, timeout: float = 3600):
        if backend not in ("ollama", "openai"):
            raise ValueError("backend must be 'ollama' or 'openai'")
        self.model, self.host, self.backend = model, host.rstrip("/"), backend
        self.num_ctx, self.temperature, self.top_p = num_ctx, temperature, top_p
        self.think = self._parse_think(think)
        self.show_thinking, self.keep_alive, self.api_key, self.timeout = show_thinking, keep_alive, api_key, timeout
        self.last_stats: dict = {}

    @staticmethod
    def _parse_think(v):
        if isinstance(v, str) and v.lower() in ("true", "false"):
            return v.lower() == "true"
        return v

    # ------------------------------------------------------------------ public
    def chat(self, messages: list[dict], on_text: Callable[[str], None] | None = _print) -> str:
        """Send the conversation, stream the answer through `on_text` (None = silent) and return the answer text
        without any <think> section."""
        if self.backend == "ollama":
            text = self._ollama(messages, on_text)
        else:
            text = self._openai(messages, on_text)
        return _THINK.sub("", text).strip()

    def ping(self) -> str:
        """Short round trip to check the server and the model."""
        return self.chat([{"role": "user", "content": "Reply with the single word: ready"}], on_text=None)

    # ------------------------------------------------------------------ backends
    def _post(self, url: str, body: dict):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            return urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"{url}: HTTP {exc.code} {exc.read().decode(errors='replace')[:300]}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"cannot reach {self.host} ({exc.reason}); is the model server running?") from exc

    def _ollama(self, messages, on_text) -> str:
        body = {"model": self.model, "messages": messages, "stream": True, "keep_alive": self.keep_alive,
                "options": {"num_ctx": self.num_ctx, "temperature": self.temperature, "top_p": self.top_p}}
        if self.think is not None:
            body["think"] = self.think
        out, thinking_shown = [], False
        with self._post(f"{self.host}/api/chat", body) as resp:
            for line in resp:
                if not line.strip():
                    continue
                msg = json.loads(line)
                if "error" in msg:
                    raise RuntimeError(f"ollama: {msg['error']}")
                m = msg.get("message", {})
                if m.get("thinking") and on_text and self.show_thinking:
                    if not thinking_shown:
                        on_text("[thinking] ")
                        thinking_shown = True
                    on_text(m["thinking"])
                if m.get("content"):
                    if thinking_shown:
                        on_text("\n[/thinking]\n")
                        thinking_shown = False
                    out.append(m["content"])
                    if on_text:
                        on_text(m["content"])
                if msg.get("done"):
                    self.last_stats = {k: msg.get(k) for k in ("prompt_eval_count", "eval_count", "done_reason")}
        self._warn_context()
        return "".join(out)

    def _openai(self, messages, on_text) -> str:
        body = {"model": self.model, "messages": messages, "stream": True,
                "temperature": self.temperature, "top_p": self.top_p}
        out = []
        with self._post(f"{self.host}/v1/chat/completions", body) as resp:
            for raw in resp:
                line = raw.decode().strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                delta = (chunk.get("choices") or [{}])[0].get("delta", {})
                if delta.get("reasoning_content") and on_text and self.show_thinking:
                    on_text(delta["reasoning_content"])
                if delta.get("content"):
                    out.append(delta["content"])
                    if on_text:
                        on_text(delta["content"])
                if chunk.get("usage"):
                    self.last_stats = chunk["usage"]
        return "".join(out)

    def _warn_context(self) -> None:
        used = (self.last_stats.get("prompt_eval_count") or 0) + (self.last_stats.get("eval_count") or 0)
        if used > 0.92 * self.num_ctx:
            print(f"\n[warning] {used} of {self.num_ctx} context tokens used: Ollama drops the oldest text when the "
                  "window is full. Raise num_ctx (e.g. 65536) if your GPU has the memory.")

    def __repr__(self):
        return f"LocalLLM(model={self.model!r}, host={self.host!r}, backend={self.backend!r}, num_ctx={self.num_ctx})"

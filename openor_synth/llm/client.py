from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from openor_synth.config import ModelServiceConfig
from openor_synth.hashing import sha256_json

Message = dict[str, str]
Transport = Callable[[str, dict, dict[str, str], float], dict]


@dataclass(frozen=True)
class Completion:
    content: str
    model: str
    prompt_hash: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    cached: bool
    raw_response: dict

    def to_dict(self) -> dict:
        return asdict(self)


class OpenAICompatibleClient:
    def __init__(self, config: ModelServiceConfig, cache_dir: str | Path, transport: Transport | None = None) -> None:
        self.config = config
        self.cache_dir = Path(cache_dir)
        self.transport = transport or _urllib_transport

    def complete(self, messages: list[Message], *, response_format: dict | None = None) -> Completion:
        payload: dict = {"model": self.config.model, "messages": messages, "temperature": self.config.temperature}
        if response_format is not None:
            payload["response_format"] = response_format
        prompt_hash = sha256_json({"base_url": self.config.base_url, "revision": self.config.revision, "payload": payload})
        cache_path = self.cache_dir / f"{prompt_hash}.json"
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            cached["cached"] = True
            return Completion(**cached)
        headers = {"Content-Type": "application/json"}
        if self.config.api_key_env:
            key = os.environ.get(self.config.api_key_env)
            if not key:
                raise RuntimeError(f"missing API key environment variable: {self.config.api_key_env}")
            headers["Authorization"] = f"Bearer {key}"
        started = time.monotonic()
        raw = self.transport(f"{self.config.base_url.rstrip('/')}/chat/completions", payload, headers, self.config.timeout_seconds)
        latency_ms = round((time.monotonic() - started) * 1000)
        try:
            content = raw["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise RuntimeError("OpenAI-compatible response has no choices[0].message.content") from error
        usage = raw.get("usage", {})
        completion = Completion(
            content=content,
            model=raw.get("model", self.config.model),
            prompt_hash=prompt_hash,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            latency_ms=latency_ms,
            cached=False,
            raw_response=raw,
        )
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(completion.to_dict(), ensure_ascii=False, sort_keys=True), encoding="utf-8")
        return completion


def _urllib_transport(url: str, payload: dict, headers: dict[str, str], timeout_seconds: float) -> dict:
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise RuntimeError(f"model service returned HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"model service is unreachable: {error.reason}") from error

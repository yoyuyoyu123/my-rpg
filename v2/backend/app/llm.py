"""Wuji 2.0 LLM client — pooled async httpx client with streaming & JSON helpers."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx

from app.config import settings


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    label: str
    base_url: str
    default_model: str
    chat_path: str = "/v1/chat/completions"
    requires_key: bool = True


PROVIDERS: dict[str, ProviderSpec] = {
    "deepseek": ProviderSpec(
        id="deepseek",
        label="DeepSeek",
        base_url="https://api.deepseek.com",
        default_model="deepseek-v4-flash",
    ),
    "siliconflow": ProviderSpec(
        id="siliconflow",
        label="硅基流动",
        base_url="https://api.siliconflow.cn",
        default_model="deepseek-ai/DeepSeek-V4.1-Flash",
    ),
    "ollama": ProviderSpec(
        id="ollama",
        label="本地 Ollama",
        base_url="http://127.0.0.1:11434",
        default_model="qwen2.5:14b",
        requires_key=False,
    ),
}


def get_api_key(provider_id: str) -> str:
    return {
        "deepseek": settings.deepseek_api_key,
        "siliconflow": settings.siliconflow_api_key,
        "zhipu": settings.zhipu_api_key,
        "openrouter": settings.openrouter_api_key,
        "ollama": "",
    }.get(provider_id, "")


def resolve_provider(provider_id: str | None = None, model: str | None = None) -> tuple[ProviderSpec, str, str]:
    pid = (provider_id or settings.default_provider or "deepseek").strip().lower()
    spec = PROVIDERS.get(pid) or PROVIDERS["deepseek"]
    key = get_api_key(spec.id)
    if spec.requires_key and not key:
        # Fallback to any configured provider
        for candidate in PROVIDERS.values():
            ck = get_api_key(candidate.id)
            if not candidate.requires_key or ck:
                spec, key = candidate, ck
                break
    return spec, key, (model or spec.default_model)


class LLMClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=15.0, read=180.0, write=30.0, pool=15.0)
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _headers(self, key: str) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if key:
            h["Authorization"] = f"Bearer {key}"
        return h

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        provider: str | None = None,
        model: str | None = None,
        temperature: float = 0.6,
        max_tokens: int = 1600,
    ) -> str:
        spec, key, chosen_model = resolve_provider(provider, model)
        url = spec.base_url.rstrip("/") + spec.chat_path
        payload: dict[str, Any] = {
            "model": chosen_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if spec.id == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        resp = await self._client.post(url, headers=self._headers(key), json=payload)
        resp.raise_for_status()
        data = resp.json()
        return str((data.get("choices") or [{}])[0].get("message", {}).get("content") or "")

    async def stream(
        self,
        messages: list[dict[str, str]],
        *,
        provider: str | None = None,
        model: str | None = None,
        temperature: float = 0.8,
        max_tokens: int = 2400,
    ) -> AsyncIterator[str]:
        spec, key, chosen_model = resolve_provider(provider, model)
        url = spec.base_url.rstrip("/") + spec.chat_path
        payload: dict[str, Any] = {
            "model": chosen_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if spec.id == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        async with self._client.stream("POST", url, headers=self._headers(key), json=payload) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except json.JSONDecodeError:
                    continue
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if delta:
                    yield str(delta)


llm_client = LLMClient()

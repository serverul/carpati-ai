"""
Provider Manager — LLM provider abstraction with failover.

Supports: DeepSeek, Ollama, OpenAI-compatible APIs.
"""

import os
import json
import asyncio
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    usage: Dict[str, int] = field(default_factory=dict)


class ProviderManager:
    """Manages multiple LLM providers with automatic failover."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.providers = {}
        self.default = self.config.get("default_provider", "deepseek")
        self._init_providers()

    def _init_providers(self):
        """Initialize configured providers."""
        if "DEEPSEEK_API_KEY" in os.environ:
            self.providers["deepseek"] = {
                "base_url": "https://api.deepseek.com/v1",
                "api_key": os.environ["DEEPSEEK_API_KEY"],
                "model": self.config.get("deepseek_model", "deepseek-chat"),
            }

        if "OPENAI_API_KEY" in os.environ:
            self.providers["openai"] = {
                "base_url": "https://api.openai.com/v1",
                "api_key": os.environ["OPENAI_API_KEY"],
                "model": self.config.get("openai_model", "gpt-3.5-turbo"),
            }

        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.providers["ollama"] = {
            "base_url": f"{ollama_host}/v1",
            "api_key": "",  # Ollama doesn't need API key
            "model": self.config.get("ollama_model", "gemma2:9b"),
        }

    async def chat(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        provider: Optional[str] = None,
    ) -> LLMResponse:
        """Send chat request to LLM with automatic failover."""
        provider_name = provider or self.default

        # Try primary provider first, then fallback
        for name in [provider_name] + [p for p in self.providers if p != provider_name]:
            if name not in self.providers:
                continue
            try:
                return await self._call_provider(name, messages, tools)
            except Exception as e:
                print(f"⚠️ Provider '{name}' failed: {e}")
                continue

        # Fallback: return echo response when no providers available
        last_msg = messages[-1]["content"] if messages else "salut"
        return LLMResponse(
            content=f"🏔️ Carpați AI (mod demo)\n\n"
                    f"Am primit mesajul: \"{last_msg[:100]}\"\n\n"
                    f"ℹ️ Niciun provider LLM nu e configurat.\n"
                    f"Setează DEEPSEEK_API_KEY sau pornește Ollama.\n"
                    f"Rulez cu {len(self.providers)} provideri disponibili.",
            model="carpati-demo",
            provider="fallback",
        )

        raise RuntimeError("All providers failed")

    async def _call_provider(
        self,
        name: str,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
    ) -> LLMResponse:
        """Call a specific provider's API."""
        provider = self.providers[name]
        url = f"{provider['base_url']}/chat/completions"
        headers = {
            "Content-Type": "application/json",
        }
        if provider["api_key"]:
            headers["Authorization"] = f"Bearer {provider['api_key']}"

        body = {
            "model": provider["model"],
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 2048,
        }

        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"

        # Use aiohttp if available, else requests in thread
        try:
            import aiohttp

            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=body, headers=headers, timeout=120) as resp:
                    data = await resp.json()
                    if "error" in data:
                        raise RuntimeError(data["error"].get("message", str(data["error"])))
                    return self._parse_response(data, name)
        except ImportError:
            # Fallback to sync requests in thread
            import requests
            from concurrent.futures import ThreadPoolExecutor

            def sync_call():
                r = requests.post(url, json=body, headers=headers, timeout=120)
                r.raise_for_status()
                return r.json()

            with ThreadPoolExecutor() as pool:
                data = await asyncio.get_event_loop().run_in_executor(pool, sync_call)
                return self._parse_response(data, name)

    def _parse_response(self, data: Dict, provider_name: str) -> LLMResponse:
        """Parse OpenAI-compatible response."""
        choice = data["choices"][0]
        message = choice["message"]

        return LLMResponse(
            content=message.get("content", ""),
            model=data.get("model", "unknown"),
            provider=provider_name,
            usage=data.get("usage", {}),
        )

    async def get_models(self, provider: str) -> List[str]:
        """List available models from a provider."""
        provider_data = self.providers.get(provider)
        if not provider_data:
            return []

        url = f"{provider_data['base_url']}/models"
        headers = {}
        if provider_data["api_key"]:
            headers["Authorization"] = f"Bearer {provider_data['api_key']}"

        try:
            import aiohttp

            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=10) as resp:
                    data = await resp.json()
                    return [m["id"] for m in data.get("data", [])]
        except Exception:
            return []


# Singleton
_provider_manager: Optional[ProviderManager] = None


def get_provider_manager(config: Dict = None) -> ProviderManager:
    global _provider_manager
    if _provider_manager is None:
        _provider_manager = ProviderManager(config)
    return _provider_manager

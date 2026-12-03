"""Provedores de IA atrás de uma interface única (docs/decisions.md #4).

- anthropic: API de Mensagens da Anthropic
- openai_compatible: qualquer API no formato /chat/completions (OpenAI, Groq, Ollama etc.)
- fake: IA simulada, sem rede e sem custo, para desenvolvimento, testes e demonstração
"""

import time
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings

# Modelo padrão quando LLM_MODEL não é informado. Para openai_compatible não há padrão:
# o nome do modelo depende do serviço escolhido.
DEFAULT_MODELS = {
    "anthropic": "claude-haiku-5-5",
    "fake": "fake-extractor-1",
}

# US$ por milhão de tokens (entrada, saída). Conferido em 2026-12-03 na página de preços
# da Anthropic; para prompts acima de 100 mil tokens o Haiku custa mais (não usamos prompts
# desse tamanho). Modelo fora da tabela: custo registrado como desconhecido.
PRICES_PER_MTOK: dict[str, tuple[Decimal, Decimal]] = {
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
    "claude-sonnet-5-5": (Decimal("2"), Decimal("10")),
    "claude-opus-5-5": (Decimal("4"), Decimal("20")),
    "fake-extractor-1": (Decimal("0"), Decimal("0")),
}


class ProviderError(Exception):
    """Falha do provedor (rede, limite, chave inválida). Mensagem segura para log."""


class NotConfiguredError(Exception):
    pass


@dataclass(frozen=True)
class Completion:
    text: str
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion: ...


def estimate_cost(model: str, tokens_in: int | None, tokens_out: int | None) -> Decimal | None:
    prices = PRICES_PER_MTOK.get(model)
    if prices is None or tokens_in is None or tokens_out is None:
        return None
    return (prices[0] * tokens_in + prices[1] * tokens_out) / Decimal(1_000_000)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        if not settings.llm_api_key:
            raise NotConfiguredError("LLM_API_KEY ausente")
        self.model = settings.llm_model or DEFAULT_MODELS[self.name]
        self._key = settings.llm_api_key.get_secret_value()
        self._url = (settings.llm_base_url or "https://api.anthropic.com").rstrip("/")
        self._http = http or httpx.Client(timeout=settings.llm_timeout_s)

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion:
        start = time.perf_counter()
        try:
            resp = self._http.post(
                f"{self._url}/v1/messages",
                headers={
                    "x-api-key": self._key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "system": system,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
        except httpx.HTTPError as exc:
            raise ProviderError(type(exc).__name__) from None
        if resp.status_code >= 400:
            raise ProviderError(f"http_{resp.status_code}")
        data = resp.json()
        text = "".join(
            b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"
        )
        usage = data.get("usage", {})
        return Completion(
            text=text,
            tokens_in=usage.get("input_tokens"),
            tokens_out=usage.get("output_tokens"),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(self, settings: Settings, http: httpx.Client | None = None) -> None:
        if not settings.llm_base_url or not settings.llm_model:
            raise NotConfiguredError("LLM_BASE_URL e LLM_MODEL são obrigatórios")
        self.model = settings.llm_model
        self._key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        self._url = settings.llm_base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=settings.llm_timeout_s)

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion:
        start = time.perf_counter()
        headers = {"content-type": "application/json"}
        if self._key:
            headers["authorization"] = f"Bearer {self._key}"
        try:
            resp = self._http.post(
                f"{self._url}/chat/completions",
                headers=headers,
                json={
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                },
            )
        except httpx.HTTPError as exc:
            raise ProviderError(type(exc).__name__) from None
        if resp.status_code >= 400:
            raise ProviderError(f"http_{resp.status_code}")
        data = resp.json()
        usage = data.get("usage", {})
        return Completion(
            text=data["choices"][0]["message"]["content"] or "",
            tokens_in=usage.get("prompt_tokens"),
            tokens_out=usage.get("completion_tokens"),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "anthropic":
        return AnthropicProvider(settings)
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(settings)
    if settings.llm_provider == "fake":
        from app.ai.fake import FakeProvider

        return FakeProvider()
    raise NotConfiguredError("LLM_PROVIDER não definido")


@lru_cache
def _cached_provider() -> LLMProvider:
    return build_provider(get_settings())


def get_llm_provider() -> LLMProvider:
    return _cached_provider()

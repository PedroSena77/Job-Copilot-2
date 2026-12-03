"""Configuração da aplicação, lida de variáveis de ambiente (ver .env.example)."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105 - só vale fora de produção


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Job Copilot API"
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    # URL pública do front (links nos e-mails de confirmação e de redefinição de senha)
    app_url: str = "http://localhost:3000"

    database_url: str = "postgresql+psycopg://jobcopilot:jobcopilot@localhost:5432/jobcopilot"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint_url: str | None = "http://localhost:7070"
    s3_region: str = "us-east-1"
    s3_bucket: str = "job-copilot"
    s3_access_key_id: SecretStr = SecretStr("")
    s3_secret_access_key: SecretStr = SecretStr("")

    health_check_timeout_s: float = 2.0

    # Versão vigente dos termos e da política de privacidade. Ao mudar, quem aceitou uma
    # versão anterior passa de novo pela tela de boas-vindas.
    privacy_policy_version: str = "2026-12-v1"

    # --- Autenticação ---
    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    email_token_hours: int = 24
    password_reset_minutes: int = 60
    # Cookies com flag Secure (HTTPS). Obrigatório em produção.
    cookie_secure: bool = False
    # Domínio dos cookies (ex.: ".seudominio.com" quando front e API usam subdomínios).
    cookie_domain: str | None = None
    login_max_attempts: int = 5
    login_window_minutes: int = 15

    # --- Login com Google e GitHub (provedor só aparece se client id e secret existirem) ---
    # URL pública da API: base do redirect_uri cadastrado nos provedores
    api_public_url: str = "http://localhost:8000"
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    oauth_state_minutes: int = 10

    # --- IA (provedor configurável; docs/decisions.md #4 e #39) ---
    # fake = IA simulada, sem custo e sem rede (desenvolvimento e demonstração)
    llm_provider: Literal["anthropic", "openai_compatible", "fake"] | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_timeout_s: float = 60.0

    @field_validator("llm_provider", "llm_model", "llm_api_key", "llm_base_url", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """`LLM_PROVIDER=` vazio no .env vale como "não configurado"."""
        return None if isinstance(value, str) and not value.strip() else value

    ai_monthly_budget_usd_default: float = 5.0
    # Upload de currículos
    resume_max_bytes: int = 5 * 1024 * 1024

    # --- E-mail (local: Mailpit) ---
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_use_tls: bool = False
    email_from: str = "Job Copilot <nao-responda@jobcopilot.local>"

    @model_validator(mode="after")
    def secure_defaults_in_production(self) -> Self:
        secret = self.jwt_secret.get_secret_value()
        if self.app_env == "production":
            if len(secret) < 32:
                raise ValueError("JWT_SECRET precisa ter pelo menos 32 caracteres em produção")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE precisa ser true em produção")
        elif not secret:
            self.jwt_secret = SecretStr(DEV_JWT_SECRET)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

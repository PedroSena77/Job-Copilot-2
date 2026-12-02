# Interface única de comandos do Job Copilot (ver CLAUDE.md).
# `make help` lista tudo.

SHELL := /bin/bash
COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
API := cd services/api &&
WEB := cd apps/web &&

.DEFAULT_GOAL := help
.PHONY: help install env dev up down logs ps clean \
        test test-api test-api-integration test-web test-e2e \
        typecheck lint format migrate migration types

help: ## Lista os comandos
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

## --- Ambiente ---
install: env ## Instala dependências da API (uv) e do front (pnpm) e cria o .env
	$(API) uv sync
	pnpm install

env: ## Cria .env a partir de .env.example (se ainda não existir)
	@test -f .env || (cp .env.example .env && echo "Criado .env a partir de .env.example — revise os valores.")

dev: env ## Sobe tudo (db, redis, storage S3, api, worker, beat, web) com hot reload
	$(COMPOSE) up --build

up: env ## Igual ao dev, em segundo plano
	$(COMPOSE) up --build -d

down: ## Para os containers (mantém os dados)
	$(COMPOSE) down

logs: ## Acompanha os logs (ex.: make logs s=api)
	$(COMPOSE) logs -f $(s)

ps: ## Lista os containers e o estado de saúde
	$(COMPOSE) ps

clean: ## Para tudo e APAGA os volumes (banco e arquivos locais)
	$(COMPOSE) down -v

## --- Qualidade ---
test: test-api test-web ## Roda todos os testes unitários

test-api: ## Testes da API (unitários; dependências mockadas)
	$(API) uv run pytest -m "not integration"

test-api-integration: ## Testes da API contra Postgres e Redis reais (rode `make up` antes)
	set -a && source .env && set +a && $(API) uv run pytest -m integration

test-web: ## Testes do front-end (Vitest + Testing Library)
	$(WEB) pnpm test

test-e2e: ## Testes ponta a ponta (Playwright) — entram na fase 9
	@echo "Ainda não há testes e2e: o fluxo ponta a ponta é criado na fase 9 (docs/kickoff-prompt.md)."

typecheck: ## mypy (API) + tsc (front e tipos compartilhados)
	$(API) uv run mypy app tests
	pnpm typecheck

lint: ## ruff (API) + eslint (front)
	$(API) uv run ruff check . && uv run ruff format --check .
	pnpm lint

format: ## Formata o código da API
	$(API) uv run ruff format . && uv run ruff check --fix .

## --- Banco ---
migrate: ## Aplica as migrações (com o ambiente no ar)
	$(COMPOSE) run --rm api alembic upgrade head

migration: ## Cria migração: make migration m="descricao"
	@test -n "$(m)" || (echo 'Use: make migration m="descricao"' && exit 1)
	$(COMPOSE) run --rm api alembic revision --autogenerate -m "$(m)"

## --- Tipos ---
types: ## Regera packages/shared-types a partir do OpenAPI da API
	$(API) PYTHONPATH=. uv run python scripts/export_openapi.py ../../packages/shared-types/openapi.json
	pnpm --filter @job-copilot/shared-types generate

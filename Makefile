# Racing Line Optimizer — comandos principais
# Uso: make <alvo>   (ex.: make dev)

PY = .venv/Scripts/python

.PHONY: help install db-up db-down seed run dev lan poles test test-db test-ui test-page clean

help: ## Lista os alvos disponíveis
	@echo Alvos disponiveis:
	@echo   make install   - cria o venv e instala as dependencias
	@echo   make db-up     - sobe o Postgres (Docker) e espera ficar saudavel
	@echo   make db-down   - derruba o Postgres
	@echo   make seed      - cria tabelas, aplica migracoes e popula dados iniciais
	@echo   make run       - inicia o servidor em http://localhost:8000, ou na PORT do .env
	@echo   make dev       - db-up + seed + run (setup completo para testar a interface)
	@echo   make lan       - igual ao make dev, mas abre para outros aparelhos da rede, como o celular
	@echo   make poles     - baixa as voltas da pole, para comparar com elas
	@echo   make test      - roda a suite de testes
	@echo   make test-db   - db-up + suite com os testes de banco
	@echo   make test-ui   - roda os testes dos calculos da tela (precisa do Node)
	@echo   make test-page - usa a pagina num navegador (instala o Playwright, precisa do Chrome ou do Edge)
	@echo   make clean     - remove o venv e caches

install: ## Cria o venv e instala dependências
	python -m venv .venv
	$(PY) -m pip install -e ".[dev]"

db-up: ## Sobe o Postgres via Docker Compose
	docker compose up -d --wait

db-down: ## Derruba o Postgres
	docker compose down

seed: ## Tabelas + migrações + dados iniciais (idempotente)
	$(PY) -m app.seed

run: ## Servidor FastAPI + UI em http://localhost:8000, ou na PORT do .env
	$(PY) -m app.server

dev: db-up seed run ## Sobe tudo para testar via interface

lan: db-up seed ## Sobe tudo para usar também no tablet e no celular; quem está na rede pode mudar os dados
	$(PY) -m app.lan

poles: ## Voltas reais da pole de 2025 (ficam fora do Git)
	$(PY) -m validation.poles

test: ## Suite de testes do engine
	$(PY) -m pytest -q

test-db: db-up ## Suite completa, com os testes que precisam do Postgres
	$(PY) -m pytest -q --postgres

test-ui: ## Testes dos cálculos da tela
	node --test "tests/ui/*.test.js"

test-page: ## A página num navegador de verdade
	$(PY) -m pip install -q -e ".[dev,page]"
	$(PY) -m pytest -q --page tests/test_page.py

# Alvo pensado para o cmd.exe (shell padrão do make no Windows).
clean: ## Remove venv e caches
	@if exist .venv rmdir /s /q .venv
	@if exist .pytest_cache rmdir /s /q .pytest_cache
	@for /d /r . %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d"

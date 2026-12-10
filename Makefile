.PHONY: help install setup dev run migrate seed backup test lint check tailwind css watch

help:
	@echo "setup     - cria venv, instala dependências e aplica migrações"
	@echo "dev       - setup + sobe o servidor (primeiro uso)"
	@echo "run       - aplica migrações e sobe o servidor"
	@echo "install   - cria venv e instala dependências"
	@echo "tailwind  - baixa o binário do Tailwind CSS (sem Node)"
	@echo "css       - compila o CSS minificado"
	@echo "watch     - compila o CSS em modo watch"
	@echo "migrate   - aplica migrações"
	@echo "seed      - cria a conta demo com dados"
	@echo "backup    - copia banco e mídia para backups/"
	@echo "test      - roda a suíte de testes"
	@echo "lint      - roda o ruff"

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -r requirements-dev.txt

setup: install migrate

dev: setup
	.venv/bin/python manage.py runserver

tailwind:
	mkdir -p bin
	curl -sSL -o bin/tailwindcss https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.5/tailwindcss-linux-x64
	chmod +x bin/tailwindcss

css:
	./bin/tailwindcss -i theme/input.css -o static/css/app.css --minify

watch:
	./bin/tailwindcss -i theme/input.css -o static/css/app.css --watch

run: migrate
	.venv/bin/python manage.py runserver

migrate:
	.venv/bin/python manage.py migrate

seed:
	.venv/bin/python manage.py seed_demo

backup:
	@mkdir -p backups
	@ts=$$(date +%Y%m%d-%H%M%S); \
	if [ -f db.sqlite3 ]; then cp db.sqlite3 backups/db-$$ts.sqlite3; fi; \
	if [ -d media ]; then cp -r media backups/media-$$ts; fi; \
	echo "Backup criado em backups/ ($$ts)"

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check .

check:
	.venv/bin/python manage.py check
	.venv/bin/ruff check .
	.venv/bin/pytest

#!/usr/bin/env bash
# Atalho para rodar localmente sem depender de make.
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    if command -v uv >/dev/null 2>&1; then
        uv venv .venv
        uv pip install --python .venv/bin/python -r requirements-dev.txt
    else
        python3 -m venv .venv
        .venv/bin/pip install --upgrade pip
        .venv/bin/pip install -r requirements-dev.txt
    fi
fi

.venv/bin/python manage.py migrate
exec .venv/bin/python manage.py runserver "$@"

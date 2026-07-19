PYTHON ?= python3
MANAGE := $(PYTHON) manage.py

.PHONY: install format lint typecheck test test-cov migrations-check permission-matrix-check security-check production-readiness-check

install:
	$(PYTHON) -m pip install -e ".[dev]"

format:
	$(PYTHON) -m ruff format .
	$(PYTHON) -m ruff check --fix .

lint:
	$(PYTHON) -m ruff format --check .
	$(PYTHON) -m ruff check .

typecheck:
	$(PYTHON) -m mypy .

test:
	$(PYTHON) -m pytest

test-cov:
	$(PYTHON) -m pytest --cov=apps --cov=config --cov-report=term-missing

migrations-check:
	DJANGO_SETTINGS_MODULE=config.settings.test $(MANAGE) makemigrations --check --dry-run

permission-matrix-check:
	DJANGO_SETTINGS_MODULE=config.settings.test $(MANAGE) verify_permission_matrix

security-check:
	DJANGO_SETTINGS_MODULE=config.settings.production \
	DJANGO_SECRET_KEY="$${DJANGO_SECRET_KEY:-$$($(PYTHON) -c 'import secrets; print(secrets.token_urlsafe(64))')}" \
	DJANGO_ALLOWED_HOSTS=$${DJANGO_ALLOWED_HOSTS:-localhost} \
	$(MANAGE) check --deploy

production-readiness-check: migrations-check permission-matrix-check security-check

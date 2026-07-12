# ITOps Desk

ITOps Desk is an internal IT Service and Asset Management platform.

This repository currently contains the Phase 0 foundation only: Django project wiring,
the initial custom user model, PostgreSQL/Redis/Celery configuration, Docker Compose,
pytest/Ruff/mypy/pre-commit tooling and CI checks.

Business modules for Service Desk, assets, software inventory, work management and reporting are
not implemented yet.

## Local development

Create and activate a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Create local environment configuration:

```bash
cp .env.example .env
```

Replace placeholder values in `.env` before running services.

Start the Docker Compose stack:

```bash
docker compose up --build
```

Health check:

```bash
curl http://localhost:8000/health/
```

Seed local demo reference data:

```bash
python manage.py seed_demo_data
```

## Checks

The Makefile is the stable command interface:

```bash
make format
make lint
make typecheck
make test
make test-cov
make migrations-check
make security-check
```

When using the repository-local virtual environment without activating it, pass:

```bash
PYTHON=.venv/bin/python make test
```

## Documentation

- `docs/plans/0001-bootstrap.md` records the Phase 0 implementation plan.
- `docs/architecture/` contains foundation architecture notes.
- `docs/operations/` contains initial deployment, backup and monitoring notes.

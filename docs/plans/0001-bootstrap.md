# Bootstrap foundation plan

## Context

The repository is at the foundation stage for ITOps Desk. The first change must establish a
tested modular Django monolith base without implementing business modules.

## Status

Implemented in Phase 0. The repository now has the Django foundation, custom user model,
PostgreSQL/Redis/Celery wiring, Docker Compose, checks, CI and documentation skeletons.

## Scope

- Create the Django project layout under `config/`.
- Add the first bounded app, `apps.accounts`, only to provide the required custom user model.
- Configure split settings for local, test and production environments.
- Configure PostgreSQL as the default database and Redis for cache/Celery.
- Add Celery application wiring.
- Add Docker Compose services for web, PostgreSQL, Redis, Celery worker and Celery beat.
- Add pytest, Ruff, mypy, coverage and pre-commit configuration.
- Add a minimal health endpoint and tests.
- Add CI checks.
- Create documentation skeletons for architecture and operations.

## Out of scope

- Service Desk, asset, software, work management or reporting domain models.
- Business role and permission workflows beyond the custom user foundation.
- Production deployment automation beyond documented Compose-ready defaults.
- Attachment handling, audit events and import/export workflows.

## Implementation steps

1. Add project metadata and developer tooling in `pyproject.toml`, `Makefile` and pre-commit config.
2. Create the Django project and split settings modules.
3. Create `apps.accounts` with the initial custom user model and migration.
4. Add the health endpoint and focused tests.
5. Add Docker, Compose and environment example files.
6. Add GitHub Actions CI for linting, type checking, tests and migration checks.
7. Add documentation skeletons for architecture, deployment, backup/restore and monitoring.
8. Run available checks and record any remaining risks.

## Validation

- `make format`
- `make lint`
- `make typecheck`
- `make test`
- `make migrations-check`
- `make security-check`

## Notes

- Production secrets must be supplied through environment variables; `.env` remains ignored.
- The development default may fall back only where explicitly documented for local setup.
- Future domain apps should follow the services/selectors/policies split described in `AGENTS.md`.

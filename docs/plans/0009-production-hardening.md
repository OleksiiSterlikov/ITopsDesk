# Production hardening and readiness plan

## Context

Phase 7 prepares the modular Django monolith for a controlled internal production launch. The
repository now contains the main MVP foundations, so the hardening work focuses on repeatable
checks, deployment runbooks, restore readiness, monitoring expectations and UAT evidence.

## Status

Implemented as the initial Phase 7 readiness foundation. Real environment drills and UAT sign-off
must still be completed before production launch.

## Scope

- Add a readiness endpoint that checks required runtime dependencies without exposing settings.
- Add a permission matrix verification command and CI gate.
- Document the Phase 6 confirmed import design before mass import processing is implemented.
- Document production readiness, security review, backup/restore and monitoring expectations.
- Document the initial performance baseline and measurement procedure.
- Add a UAT checklist for critical MVP workflows.
- Keep deployment on the approved Docker Compose modular monolith architecture.

## Out of scope

- External vulnerability scanning integration.
- Full load-test automation.
- Production secrets or environment-specific values.
- Real backup/restore execution on the target server.
- UAT sign-off by business stakeholders.
- New infrastructure services beyond PostgreSQL, Redis, Celery, Gunicorn and the approved reverse
  proxy/NAS dependencies.

## Implemented repository changes

1. Done: add `/health/ready/` readiness checks for database and cache.
2. Done: add `verify_permission_matrix` management command.
3. Done: add `make permission-matrix-check` and `make production-readiness-check`.
4. Done: include permission matrix verification in CI.
5. Done: harden report export policy by report type and field sensitivity.
6. Done: document confirmed import processing rules in `docs/operations/controlled-imports.md`.
7. Done: document production readiness, backup/restore, monitoring and performance baseline.
8. Done: update deployment, permissions, README and changelog.
9. Done: add tests for readiness, permission matrix verification and reporting export policy.

## Production readiness checklist

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make permission-matrix-check`
- `make security-check`
- `make production-readiness-check`
- Docker image build and smoke test
- Database backup and restore drill on target-like infrastructure
- OSLK/KeePassXC restore drill
- Permission matrix review with IT management
- Performance smoke measurements on target-like infrastructure
- UAT checklist execution

## Remaining operational gates

- Run a real PostgreSQL restore drill using production-like backup storage.
- Run a real OSLK `.kdbx` restore/open test with KeePassXC.
- Review TLS/reverse-proxy configuration on the target server.
- Review production environment variables and secret storage.
- Capture UAT evidence for Service Desk, assets, software assets, work management and reporting.
- Capture performance smoke measurements against representative data.
- Decide whether XLSX exchange and scheduled report delivery are required for MVP launch.

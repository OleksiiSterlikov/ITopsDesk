# MVP release candidate evidence

This document records repository-verifiable evidence for the MVP release candidate. It does not
replace target-environment sign-off for production reverse proxy/TLS, NAS/KeePassXC restore/open or
business UAT.

## Candidate scope

- Modular Django monolith with PostgreSQL, Redis, Celery and Docker Compose.
- Completed foundation slices through reporting, controlled exchange and production hardening.
- Controlled CSV/XLSX exports and CSV/XLSX import preview for assets, software installations and
  work logs.
- Confirmed imports remain create-only or already-matched skip and require an explicit reason.

## Repository-verifiable gates

| Gate | Result | Evidence |
| --- | --- | --- |
| CI-style PostgreSQL test run | Passed | `DJANGO_TEST_DATABASE=postgres ... make test`: 112 passed on PostgreSQL 16 and Redis 7 using temporary local test containers. |
| Formatting and linting | Passed | `PYTHON=.venv/bin/python make format` and `make lint`: Ruff format/check passed. |
| Type checking | Passed | `PYTHON=.venv/bin/python make typecheck`: mypy passed for 140 source files. |
| Coverage run | Passed | `PYTHON=.venv/bin/python make test-cov`: 112 passed, total coverage 83%. |
| Migration check | Passed | `PYTHON=.venv/bin/python make migrations-check`: no changes detected. |
| Permission matrix check | Passed | `PYTHON=.venv/bin/python make permission-matrix-check`: verification passed. |
| Security and production readiness checks | Passed | `make security-check` and `make production-readiness-check`: Django deploy check reported no issues. |
| Docker build | Passed | `docker compose build web` built the web image and installed production dependencies including `openpyxl`. |
| PostgreSQL backup/restore drill | Passed | `pg_dump -Fc` from the RC compose database restored into an isolated PostgreSQL container; restored database had 29 migration records and `manage.py migrate --check` exited successfully. |
| Local performance smoke | Passed | Five local requests each: `/health/` 200 in about 0.0012-0.0017s, `/health/ready/` 200 in about 0.0022-0.0029s and `/reports/` 302 in about 0.0015-0.0017s. |

## External gates

These gates require target infrastructure or approved people and must be recorded before production
launch:

| Gate | Required owner | MVP RC status |
| --- | --- | --- |
| OSLK/KeePassXC restore/open drill | `OSLK-admin` | Pending external evidence in `docs/operations/release-gate-signoff.md`. |
| Business UAT sign-off | Business owner and IT lead | Pending external evidence in `docs/operations/release-gate-signoff.md`. |
| Production reverse proxy/TLS verification | DevOps | Pending target-environment evidence in `docs/operations/release-gate-signoff.md`. |
| Staging or target dry-run | DevOps | Local target-like dry-run prepared; target evidence pending in `docs/operations/release-gate-signoff.md`. |

## Go/no-go note

The repository can be considered an MVP release candidate only after every repository-verifiable
gate above is green. It is not production-approved until the external gates are complete and
recorded by the responsible owners.

`v0.1.0` must not be tagged until every external gate in
`docs/operations/release-gate-signoff.md` is passed.

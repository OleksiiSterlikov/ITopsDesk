# ITOps Desk

ITOps Desk is an internal IT Service and Asset Management platform.

This repository contains the foundation for a modular Django monolith:
Django project wiring, the initial custom user model, PostgreSQL/Redis/Celery configuration,
Docker Compose, pytest/Ruff/mypy/pre-commit tooling and CI checks.

Phase 1 added organizations, roles, locations and audit primitives. Phase 2 adds the initial
Service Desk backend foundation: ticket reference data, queues, tickets, comments, attachments,
assignments, SLA events, ticket history, notifications, selectors and policy helpers.

The Service Desk module also has a first server-rendered workflow for ticket list, detail,
creation, assignment, comments, status changes and protected attachment downloads.

Phase 3 adds the initial Asset inventory foundation: categories, manufacturers, models, asset
cards, identifiers, assignment and movement history, lifecycle status history, protected
attachments, asset-to-ticket links, selectors and policy helpers.

Phase 4 adds the initial Software asset management foundation: vendors, products, editions,
versions, licenses, secret references, entitlements, allocations, installations, installation
history, software-to-ticket links, selectors, policy helpers and first server-rendered workflows.

Phase 5 adds the initial Work management foundation: work types, work orders, assignments,
completed work logs, free-text material usage, preventive maintenance plans and occurrences,
selectors, policy helpers and first server-rendered workflows.

Phase 6 adds the initial Reporting and controlled exchange foundation: permission-filtered
dashboard counters, report rows, controlled CSV export metadata, CSV import preview and
confirmation batches, scheduled report metadata, policy helpers and first server-rendered
reporting workflows. The MVP release candidate keeps exchange CSV-only; XLSX is deferred until a
separate dependency and parser-hardening decision.

Phase 7 adds the first production hardening foundation: dependency readiness checks, permission
matrix verification, production readiness documentation, backup/restore runbook updates and UAT
checklists.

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
curl http://localhost:8000/health/ready/
```

Service Desk:

```text
http://localhost:8000/service-desk/tickets/
http://localhost:8000/service-desk/tickets/new/
http://localhost:8000/service-desk/tickets/check/
```

Local development enables public internal-network ticket intake by default through
`SERVICE_DESK_PUBLIC_INTAKE_ENABLED=True`. Anonymous users can create one ticket and later check
that ticket only by number plus access code. Production settings default this flag to `False`, so
registered-user-only intake can be restored by disabling the flag.

Asset inventory:

```text
http://localhost:8000/assets/
```

Software asset management:

```text
http://localhost:8000/software/
```

Work management:

```text
http://localhost:8000/work/
```

Reporting and controlled exchange:

```text
http://localhost:8000/reports/
```

Seed local demo reference data:

```bash
python manage.py seed_demo_data
python manage.py seed_service_desk_reference_data
python manage.py seed_asset_reference_data
python manage.py seed_software_reference_data
python manage.py seed_work_management_reference_data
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
make permission-matrix-check
make security-check
make production-readiness-check
```

When using the repository-local virtual environment without activating it, pass:

```bash
PYTHON=.venv/bin/python make test
```

## Documentation

- `docs/plans/0001-bootstrap.md` records the Phase 0 implementation plan.
- `docs/plans/0003-service-desk.md` records the Phase 2 Service Desk foundation plan.
- `docs/plans/0004-service-desk-ui.md` records the Service Desk UI slice plan.
- `docs/plans/0005-assets.md` records the Phase 3 asset inventory plan.
- `docs/plans/0006-software-assets.md` records the Phase 4 software asset management plan.
- `docs/plans/0007-work-management.md` records the Phase 5 work management plan.
- `docs/plans/0008-reporting-controlled-exchange.md` records the Phase 6 reporting and
  controlled exchange plan.
- `docs/plans/0009-production-hardening.md` records the Phase 7 production hardening plan.
- `docs/plans/0010-mvp-gap-closure.md` records the MVP release-candidate gap closure plan.
- `docs/plans/0011-post-mvp-backlog.md` records the post-MVP backlog.
- `docs/plans/0012-public-service-desk-intake.md` records the public internal-network ticket
  intake plan.
- `docs/architecture/` contains foundation architecture notes.
- `docs/operations/` contains deployment, staging dry-run, release gate, backup and monitoring
  notes.

# Architecture overview

ITOps Desk is a modular Django monolith. The web interface is server-rendered Django with
internal APIs added only where they support documented workflows.

## Current foundation

- `config/` contains project settings, URL routing, ASGI/WSGI entry points and Celery wiring.
- `apps.accounts` contains the custom user model required from the first migration.
- `apps.organizations` contains organization units, positions, teams, user profiles and explicit
  business role assignments.
- `apps.locations` contains the structured site/building/floor/room/rack hierarchy.
- `apps.audit` contains append-only audit event primitives.
- `apps.service_desk` contains the initial ticket, queue, SLA and ticket-history backend.
- `apps.notifications` contains retry-safe in-app/email notification records and Celery delivery
  hooks.
- `apps.assets` contains the initial asset inventory backend, history workflows, policies and
  protected attachment handling.
- `apps.software_assets` contains the initial software catalog, license, entitlement, allocation,
  installation, secret-reference and software-to-ticket link backend.
- `apps.work_management` contains the initial work order, assignment, work log, material usage and
  preventive maintenance foundation.
- `apps.reports` contains the dashboard, controlled report export, CSV/XLSX import preview and
  scheduled report delivery foundation.
- `/api/v1/` exposes the internal API foundation for authenticated core Service Desk, asset,
  software, work and reporting workflows.
- `templates/service_desk/` contains the first server-rendered Service Desk workflow screens.
- `templates/assets/` contains the first server-rendered asset inventory workflow screens.
- `templates/software_assets/` contains the first server-rendered software catalog, license and
  installation workflow screens.
- `templates/work_management/` contains the first server-rendered work order workflow screens.
- `templates/reports/` contains the first server-rendered reporting and import preview workflow
  screens.
- `static/css/app.css` contains the local UI styling without external CDN dependencies.
- PostgreSQL is the default database for local Docker and production environments.
- Redis is configured for cache and Celery broker/result backend usage.

## Module boundaries

Future bounded apps should keep business use cases in services, complex reads in selectors,
authorization in policies or permissions, and request orchestration in views/API views.

Phase 1 business authorization helpers start in `apps.organizations.policies`; role mutation
use cases start in `apps.organizations.services` and record audit events through
`apps.audit.services`.

Request correlation IDs are handled by `apps.audit.middleware.CorrelationIdMiddleware` and are
included in audit events when service calls run during a request.

Tree-shaped reads for organization units and locations live in selectors, and the local
`seed_demo_data` management command creates a small idempotent dataset for early manual testing.

Service Desk workflow changes live in `apps.service_desk.services`. Ticket status changes,
assignment changes, comments and attachments should go through that service layer so ticket
history, audit events, SLA events and notifications stay consistent.

Permission-filtered Service Desk reads start in `apps.service_desk.selectors`, and authorization
helpers start in `apps.service_desk.policies`. The local `seed_service_desk_reference_data`
management command creates idempotent ticket statuses, priorities and starter categories.

Service Desk views are routed under `/service-desk/tickets/`. They orchestrate forms, selectors,
policies and service calls; they must not contain domain workflow rules that belong in services.

Asset inventory workflow changes live in `apps.assets.services`. Asset creation, assignment,
movement, lifecycle status changes, attachment uploads and ticket links should go through that
service layer so movement/status history and audit events stay consistent.

Permission-filtered asset reads start in `apps.assets.selectors`, and authorization helpers start
in `apps.assets.policies`. The local `seed_asset_reference_data` management command creates
idempotent asset categories, manufacturers and starter models.

Asset views are routed under `/assets/`. They orchestrate forms, selectors, policies and service
calls; protected attachment downloads perform object-level checks before serving media.

Software asset workflow changes live in `apps.software_assets.services`. Product creation,
license creation, entitlement creation, allocation, installation registration, installation
verification, removal and Service Desk links should go through that service layer so audit events
and installation history stay consistent.

Permission-filtered software reads start in `apps.software_assets.selectors`, and authorization
helpers start in `apps.software_assets.policies`. The local `seed_software_reference_data`
management command creates idempotent starter vendors and products.

Software asset views are routed under `/software/`. They orchestrate forms, selectors, policies
and service calls. License keys are not stored in ITOps Desk; the UI records only protected
external references to the approved KeePassXC/NAS workflow.

Work management workflow changes live in `apps.work_management.services`. Work order creation,
assignment, completed work logs, work order completion, maintenance plans and maintenance
occurrence work-order creation should go through that service layer so audit events and work
history stay consistent.

Permission-filtered work reads start in `apps.work_management.selectors`, and authorization helpers
start in `apps.work_management.policies`. The local `seed_work_management_reference_data`
management command creates idempotent starter work types.

Work management views are routed under `/work/`. They orchestrate forms, selectors, policies and
service calls for work order list, detail, creation, assignment, work logging and completion.

Reporting and controlled exchange reads live in `apps.reports.selectors`. Report selectors compose
permission-filtered source selectors from Service Desk, assets, software assets and work
management; report views must not bypass those source-domain boundaries.

Controlled export, import-preview and import-confirmation workflows live in
`apps.reports.services`. CSV exports are restricted by report type and field sensitivity, then
create `ReportExport` metadata and audit events. CSV import previews create `ImportBatch` and
`ImportPreviewRow` records with row-level validation errors. CSV import confirmation applies only
clean completed preview batches through domain services and records row-level result metadata.

Reporting views are routed under `/reports/`. They orchestrate dashboard, report list/detail,
CSV export, CSV import preview and CSV import confirmation screens through forms, selectors,
policies and service calls.

Production readiness checks start with `/health/` for liveness, `/health/ready/` for database and
cache readiness, and `verify_permission_matrix` for role/report export policy verification.

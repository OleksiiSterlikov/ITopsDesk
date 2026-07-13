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
- `templates/service_desk/` contains the first server-rendered Service Desk workflow screens.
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

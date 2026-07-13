# Service Desk usable UI slice plan

## Context

Phase 2 added the Service Desk backend foundation: tickets, queues, comments, attachments,
assignments, status workflow, SLA events, history, notifications, selectors and policy helpers.

Before Phase 3 starts, the foundation needs a small server-rendered workflow so the domain model
is exercised through realistic daily operations.

## Status

Implemented as a first usable Service Desk slice. Advanced dashboards, API endpoints and HTMX
interactions remain future work.

## Scope

- Add server-rendered Service Desk ticket list, detail and create screens.
- Add POST workflows for assignment, comments, status changes and attachment upload.
- Add protected attachment download views with server-side authorization.
- Align permission selectors with policy behavior for global and descendant organization scopes.
- Add focused view, permission and protected download tests.
- Update documentation for the new usable Service Desk surface.

## Out of scope

- Public API endpoints.
- HTMX partial updates.
- SLA escalation jobs and dashboards.
- Asset, software and work-order links.
- Full authentication UX beyond existing Django authentication integration.

## Validation

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Notes

- Views must call `apps.service_desk.policies` or `apps.service_desk.selectors`.
- Status and assignment changes must still go through `apps.service_desk.services`.
- Attachments must not be exposed through direct media URLs.

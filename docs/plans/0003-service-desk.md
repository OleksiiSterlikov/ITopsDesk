# Service Desk foundation plan

## Context

Phase 1 established organizations, roles, locations, audit primitives, correlation IDs and a
starting permission matrix. Phase 2 introduces the Service Desk domain foundation.

## Status

Implemented as an initial backend foundation. This slice adds models, migrations, services,
selectors, policy helpers, notifications, admin registration, seed data and focused tests.

Full server-rendered Service Desk screens, internal API endpoints, protected attachment download
views and SLA escalation jobs remain future work.

## Scope

- Add bounded apps for Service Desk and notifications.
- Model ticket categories, priorities, statuses, queues, tickets, comments, attachments,
  assignments, SLA policies/events, ticket relations and ticket history.
- Implement service-layer workflows for ticket creation, assignment, comments, attachments and
  controlled status transitions.
- Record audit events for status and assignment changes.
- Add in-app/email notification primitives and asynchronous delivery hooks.
- Add policy helpers and selectors for permission-filtered ticket reads.
- Add admin registrations and focused model/service/policy tests.

## Out of scope

- Asset, software and work order links beyond placeholder-ready boundaries.
- Public external APIs.
- Full UI screens and HTMX interactions.
- Native email templates beyond minimal backend delivery support.
- SLA escalation jobs and dashboards.

## Implementation steps

1. Create `apps.service_desk` and `apps.notifications`.
2. Add Service Desk and notification models with constraints and safe attachment validation.
3. Add reference-data commands for initial ticket statuses and priorities.
4. Add services for ticket create/assign/comment/attachment/status workflows.
5. Add notification service/task hooks and audit recording.
6. Add policy helpers and selectors.
7. Add tests for status workflow, permissions, SLA, notifications, attachments and audit.
8. Update architecture, domain model and permission documentation.

## Validation

- `make format`
- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Notes

- Status changes must go through `apps.service_desk.services`.
- Tickets must not be deleted after work has started.
- Attachments are stored but not publicly served; download views must enforce authorization when
  UI work starts.

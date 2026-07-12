# Organizations, roles and locations plan

## Context

Phase 0 established the Django foundation and custom user model. Phase 1 should introduce the
minimum domain foundation needed before Service Desk, asset and software workflows are built.

## Status

Implemented. The first implementation slice added organization, role assignment, location and
audit primitives with focused tests.

Pre-Phase 2 preparation added role revoke/expire services, audited organization/location updates,
correlation identifiers, tree selectors, local demo data and a permission matrix.

## Scope

- Add bounded apps for organizations, locations and audit foundations.
- Model organizational hierarchy with units and positions.
- Add explicit business role assignments without relying on Django groups as the only role model.
- Add a policy layer for server-side authorization decisions.
- Model location hierarchy for sites, buildings, floors, rooms and racks.
- Add append-only audit event primitives for future critical actions.
- Cover models, constraints, services and policies with focused tests.

## Out of scope

- Service Desk tickets, queues and SLA workflows.
- Asset inventory and movement workflows.
- Software catalog, licenses and installations.
- Full reporting, imports, exports and notifications.

## Implementation steps

1. Create `apps.organizations`, `apps.locations` and `apps.audit` with clear module boundaries.
2. Implement organization units, positions and role assignments with database constraints.
3. Implement minimal policy functions for role, scope and object ownership checks.
4. Implement location hierarchy entities and stable identifiers.
5. Add audit event model and service helpers for append-only event creation.
6. Add admin registrations only for safe reference-data maintenance.
7. Add model, service, permission and migration tests.
8. Update architecture and permission documentation.

## Validation

- `make format`
- `make lint`
- `make typecheck`
- `make test`
- `make migrations-check`
- `make security-check`

## Notes

- Keep UI minimal unless needed to validate the data model.
- Do not implement business modules from later phases until role scope and audit primitives are
  tested.
- Any permission shortcut added in this phase must be documented as temporary or removed before
  Service Desk work starts.

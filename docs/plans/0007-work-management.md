# Work management plan

## Context

Phase 5 introduces work orders, assignments, completed work logs and the first preventive
maintenance foundation after Service Desk, asset inventory and software asset management are in
place.

The implementation must preserve the modular monolith boundaries:

- domain rules in `apps.work_management.services`;
- complex reads in `apps.work_management.selectors`;
- authorization in `apps.work_management.policies`;
- request orchestration in forms and views;
- critical changes recorded through `apps.audit`;
- links to Service Desk tickets, assets and locations through explicit model relationships.

## Status

Implemented as the initial Phase 5 foundation.

## Scope

- Add the `apps.work_management` bounded Django app.
- Model work types, work orders, work order assignments and work logs.
- Model free-text material usage attached to work logs without introducing inventory stock logic.
- Add the first preventive maintenance plan and occurrence foundation.
- Link work orders and work logs to Service Desk tickets, assets, users, organization units and
  structured locations.
- Add service workflows for creating work orders, assigning work, recording work logs, completing
  work orders and creating maintenance occurrences.
- Add permission-filtered selectors and policy helpers.
- Add initial server-rendered list/detail/create workflows.
- Add focused model, service, policy, selector and view tests.

## Out of scope

- Full inventory and spare-parts stock management.
- Automatic maintenance scheduling through Celery beat.
- Procurement or accounting integration.
- Time-sheet approval and payroll workflows.
- Advanced technician capacity planning.
- CSV/XLSX import and export for work logs.
- Native mobile technician workflows.

## Proposed entities

Reference entities:

- `WorkType`.

Operational entities:

- `WorkOrder`.
- `WorkOrderAssignment`.
- `WorkLog`.
- `MaterialUsage`.

Maintenance entities:

- `MaintenancePlan`.
- `MaintenanceOccurrence`.

## Initial workflow states

Work order statuses:

```text
DRAFT
OPEN
ASSIGNED
IN_PROGRESS
COMPLETED
CANCELLED
```

Maintenance occurrence statuses:

```text
PLANNED
WORK_ORDER_CREATED
COMPLETED
SKIPPED
```

## Required rules

- A work order may be linked to a ticket or created independently.
- A work order must have a stable number and a non-secret public identifier.
- Assignment must preserve history; new active assignments must not overwrite previous records.
- Recording a work log must not silently close the work order unless an explicit completion service
  is called.
- A work log must record author, date, duration, performed action, result and optional related
  assets/location/materials.
- A work log must link to a work order or ticket, and may link to both.
- Completed work logs must remain auditable; corrections are represented by amendment records
  rather than mutating original logs.
- Completing a work order must set completion metadata and record an audit event.
- Maintenance occurrences may create work orders, but automatic scheduling is deferred.

## Policy checkpoints

- `TECHNICIAN` and `ENGINEER` can record work for assigned work orders or tickets they can work.
- `TEAM_LEAD` and `SERVICE_DESK_MANAGER` can assign and manage work within approved scope.
- `ASSET_MANAGER` can view work linked to assets in approved scope.
- `SOFTWARE_MANAGER` can view work linked to software-related tickets and future work-order links.
- `AUDITOR` can read approved completed work datasets without mutation.
- `SYSTEM_ADMIN` can configure the system but does not automatically bypass business audit rules.

## Implementation steps

1. Create `apps.work_management` and add it to settings. Done.
2. Implement work type, work order, assignment, work log, material usage and maintenance models.
   Done.
3. Register admin classes with read-only operational records and editable reference data. Done.
4. Add service workflows for work order creation, assignment, work logging, completion and
   maintenance occurrence work-order creation. Done.
5. Add policies and permission-filtered selectors. Done.
6. Add initial server-rendered work order list/detail/create screens. Done.
7. Add focused tests for models, constraints, services, permissions, selectors and views. Done.
8. Update architecture, domain model, permissions, README and changelog. Done.

## Validation

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Open risks

- Material usage starts as free-text operational evidence; stock decrement rules must wait for an
  approved inventory module.
- Time accounting may need additional approval or reporting workflows after real technician usage.
- Maintenance scheduling requires a follow-up design before enabling automated recurring jobs.
- Field-level permissions may be needed before broad reporting/export of labor time.

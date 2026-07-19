# Reporting and controlled exchange plan

## Context

Phase 6 connects the operational modules into dashboards, reports and controlled import/export
workflows. Reports must use permission-filtered querysets and exports must avoid sensitive fields
by default.

The implementation must preserve the modular monolith boundaries:

- report reads in `apps.reports.selectors`;
- controlled exchange use cases in `apps.reports.services`;
- authorization in `apps.reports.policies`;
- request orchestration in forms and views;
- export/import preview audit records through `apps.audit`;
- no mass update from imports until preview/confirmation/idempotency rules are tested.

## Status

Implemented as the initial Phase 6 foundation.

## Scope

- Add the `apps.reports` bounded Django app.
- Add dashboard summary selectors across Service Desk, assets, software assets and work management.
- Add initial report rows for:
  - tickets by status;
  - assets by lifecycle status;
  - software license compliance;
  - work orders by status;
  - technician workload.
- Add controlled CSV export service with an export audit record.
- Add import preview models and CSV preview service with row-level validation errors.
- Add scheduled report metadata model without automatic scheduling in this slice.
- Add server-rendered dashboard, report list, report detail/export and import preview screens.
- Add tests for permissions, selectors, CSV export, import preview and views.

## Out of scope

- XLSX parsing or writing in the first implementation slice; adding `openpyxl` needs a separate
  dependency decision.
- Confirmed import processing and mass update workflows.
- Scheduled report delivery through Celery beat.
- Advanced charts or external BI tools.
- Elasticsearch/OpenSearch.
- Exporting license secrets, unmasked secret references, authorization headers or raw attachment
  data.

## Proposed entities

- `ReportExport` records controlled report export attempts and metadata.
- `ImportBatch` records uploaded/import-preview workflow metadata.
- `ImportPreviewRow` records row-level parsed data and validation errors.
- `ScheduledReport` stores future schedule metadata without sending jobs yet.

## Initial report types

```text
DASHBOARD_SUMMARY
TICKETS_BY_STATUS
ASSETS_BY_STATUS
SOFTWARE_LICENSE_COMPLIANCE
WORK_ORDERS_BY_STATUS
TECHNICIAN_WORKLOAD
```

## Required rules

- Every report must use permission-filtered selectors from the source domain.
- Exports must record actor, report type, row count, field names and completion status.
- Exports must not include license keys, unmasked secret references, passwords, tokens, session
  identifiers, authorization headers or raw attachment contents.
- Import preview must record row-level errors and never mutate operational records.
- Import preview must reject unknown import types and unsupported formats.
- Duplicate rows must be detected within the uploaded preview payload where practical.
- Import confirmation is deferred until idempotent update rules are implemented and tested.

## Policy checkpoints

- Managers and auditors may view dashboards and reports.
- Export is restricted to managers, auditors and system administrators.
- Import preview is restricted to system administrators and relevant domain manager roles.
- Report UI button visibility is not authorization; server views must enforce policies.

## Implementation steps

1. Done: create `apps.reports` and add it to settings.
2. Done: implement report/export/import/schedule models.
3. Done: add dashboard and report selectors using permission-filtered source selectors.
4. Done: add controlled CSV export service and audit event.
5. Done: add CSV import preview service with row-level errors and duplicate checks.
6. Done: add report policies.
7. Done: add initial server-rendered dashboard/report/import screens.
8. Done: add tests for models, services, selectors, policies and views.
9. Done: update architecture, domain model, permissions, README and changelog.

## Validation

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Open risks

- XLSX support will require a dependency decision and file parsing hardening.
- Confirmed imports must be designed per-domain to avoid matching by non-unique names.
- Scheduled reports must avoid leaking sensitive data in email or notification channels.
- Field-level permission hardening is still required before broad exports of cost, contract and
  labor-time details.

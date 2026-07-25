# 0013 Production Gap Closure

## Context

The MVP release candidate has server-rendered workflows for Service Desk, assets, software assets,
work management and reporting. Production readiness still needs four gaps closed:

- internal `/api/v1/` endpoints for core domain workflows;
- controlled XLSX import/export support;
- scheduled report delivery execution;
- requester confirmation and reopen workflows after ticket resolution.

## Scope

- Add explicit DRF serializers and API views. Do not expose model fields automatically.
- Keep API querysets permission-filtered through existing selectors and policy helpers.
- Add XLSX generation and preview parsing through `openpyxl`.
- Keep imports preview-first and confirmation-based for CSV and XLSX.
- Add scheduled report delivery services and a Celery task.
- Add requester confirm/reopen actions for authenticated requesters and public ticket holders.

## Implementation Notes

- Internal API endpoints are explicit APIView classes under `/api/v1/`.
- XLSX support uses `openpyxl`; import preview rejects formulas and keeps confirmation create-only.
- Scheduled reports are delivered through `apps.reports.tasks.deliver_due_scheduled_reports_task`.
- Requester close/reopen is available for authenticated requesters and public ticket holders with
  ticket number plus access code.

## Acceptance Criteria

- `/api/v1/` exposes authenticated endpoints for tickets, assets, software, work and reports.
- API endpoints use server-side policy checks and service-layer mutations.
- CSV and XLSX report exports record `ReportExport` metadata and audit events.
- CSV and XLSX import previews create `ImportBatch` and `ImportPreviewRow` records without applying
  operational changes.
- Scheduled reports can be delivered by service and task, creating export metadata and
  notifications.
- Requesters can confirm resolved tickets as closed or reopen resolved/closed tickets.
- Public ticket holders can confirm/reopen only after providing ticket number plus access code.
- Tests cover API permissions, XLSX exchange, scheduled delivery and requester flows.

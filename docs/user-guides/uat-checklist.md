# UAT checklist

Use this checklist before an MVP production launch. Record tester, date, environment and result for
each item.

## Sign-off record

| Field | Value |
| --- | --- |
| Candidate commit |  |
| Environment |  |
| Tester |  |
| Business approver |  |
| IT approver |  |
| Test date |  |
| Result | Pending |
| Blocking defects |  |

## Access

- Requester can sign in and see only their own tickets.
- Technician can see assigned work and allowed queues.
- Manager can see scoped team work.
- Auditor can read approved datasets without mutation actions.
- Unauthorized user receives a server-side denial for protected pages.

## Service Desk

- Requester creates a ticket.
- Dispatcher assigns a ticket.
- Technician adds a comment and changes status through the approved workflow.
- Attachment download is available only to an authorized user.
- Ticket history and audit records are created.

## Assets

- Asset manager creates an asset card.
- Asset assignment creates assignment history.
- Asset movement creates movement history.
- QR payload uses a stable non-secret identifier.
- Unauthorized user cannot open a protected asset attachment.

## Software Assets

- Software manager creates vendor/product/version records.
- Software manager creates a license and entitlement.
- License allocation cannot exceed entitlement without an approved override.
- Installation verification/removal preserves installation history.
- License secret reference shows reference metadata only and no actual key value.

## Work Management

- Manager creates a work order.
- Manager assigns a worker.
- Technician records a work log.
- Work order completion is allowed only through approved permissions.
- Completed work remains visible for audit review.

## Reporting And Controlled Exchange

- Manager or auditor opens `/reports/`.
- Report rows are filtered by the user permissions.
- CSV export succeeds for an allowed report type.
- CSV export is denied for a report type outside the user role.
- CSV import preview records valid, invalid and duplicate rows.
- Import preview does not mutate operational records.
- Clean CSV import confirmation requires a reason and creates the expected asset, software
  installation or work log.
- CSV import confirmation is denied for invalid or duplicate preview batches.
- XLSX upload is rejected for the MVP release candidate.

## Operations

- `/health/` returns liveness.
- `/health/ready/` returns readiness.
- Database backup file is created.
- Database restore drill is completed.
- OSLK/KeePassXC restore/open drill is completed.
- Production rollback procedure is understood by the deployment operator.

## Final decision

Record the final UAT result in `docs/operations/release-gate-signoff.md`. A release cannot be
tagged while this checklist has blocking defects.

# Domain model

The foundation phase created the custom user model in `apps.accounts`.

## Phase 1 foundations

Implemented organization entities:

- `OrganizationUnit` with parent-child hierarchy.
- `Position`.
- `Team`.
- `UserProfile`.
- `RoleAssignment` with explicit business role and scope.

Implemented location entities:

- `Site`.
- `Building`.
- `Floor`.
- `Room`.
- `Rack`.

Implemented audit entity:

- `AuditEvent` for append-only audit records.

Read selectors provide immutable tree nodes for organization units and structured locations.

## Phase 2 Service Desk foundation

Implemented Service Desk entities:

- `TicketCategory`.
- `TicketPriority`.
- `TicketStatus`.
- `TicketQueue`.
- `Ticket`.
- `TicketAssignment`.
- `TicketComment`.
- `TicketAttachment`.
- `TicketRelation`.
- `TicketHistory`.
- `SlaPolicy`.
- `SlaEvent`.

Implemented notification entity:

- `Notification` for in-app and email delivery records.

Ticket status changes are controlled by `apps.service_desk.services.change_ticket_status`.
Ticket creation, assignment, comments and attachments are also service-layer workflows so audit
events, ticket history, SLA events and notifications are created consistently.

The first server-rendered Service Desk UI uses these services and policy-filtered selectors for
ticket list, detail, create, assignment, comments, status changes and protected attachment
downloads.

The initial ticket workflow is:

```text
NEW -> TRIAGED -> ASSIGNED -> IN_PROGRESS -> WAITING_FOR_USER | WAITING_FOR_VENDOR
-> RESOLVED -> CLOSED
```

Exceptional states are `CANCELLED` and `REOPENED`.

## Phase 3 Asset inventory foundation

Implemented asset inventory entities:

- `AssetCategory`.
- `Manufacturer`.
- `AssetModel`.
- `Asset`.
- `AssetIdentifier`.
- `AssetAssignment`.
- `AssetMovement`.
- `AssetStatusHistory`.
- `AssetAttachment`.
- `AssetRelation`.
- `AssetTicketLink`.

Asset creation, assignment, movement, lifecycle status changes, attachment upload and ticket
linking are service-layer workflows. These services preserve assignment, movement and status
history and record audit events for critical changes.

Inventory numbers are unique when present. Serial numbers and other identifiers are normalized for
duplicate checks. QR payloads use the asset `public_id`, which is a stable non-secret UUID and does
not expose asset details directly.

The first server-rendered asset UI uses policy-filtered selectors for list/detail screens and
protected attachment download checks.

## Phase 4 Software asset management foundation

Implemented software catalog entities:

- `SoftwareVendor`.
- `SoftwareProduct`.
- `SoftwareEdition`.
- `SoftwareVersion`.

Implemented license entities:

- `SoftwareLicense`.
- `LicenseSecretReference`.
- `LicenseEntitlement`.
- `LicenseAllocation`.

Implemented installation and relation entities:

- `SoftwareInstallation`.
- `SoftwareInstallationHistory`.
- `SoftwareRelation`.
- `SoftwareTicketLink`.

Software product, license, entitlement, allocation, installation verification/removal and ticket
linking workflows are service-layer operations. These services record audit events for critical
changes and preserve installation history when software is verified or removed.

License secret values are not stored in ITOps Desk. `LicenseSecretReference` stores provider,
provider name, external identifier, masked display value and verification metadata for the approved
NAS/KeePassXC secret-reference workflow.

Active duplicate installations are rejected by product, version, target and active lifecycle
state. License allocation rejects entitlement over-allocation unless an authorized override reason
is recorded. Compliance selectors expose entitled, allocated and active installation counts through
permission-filtered querysets.

The first server-rendered software UI uses policy-filtered selectors for catalog list/detail
screens and service-layer forms for license, entitlement, secret-reference, installation and
ticket-link workflows.

## Phase 5 Work management foundation

Implemented work management entities:

- `WorkType`.
- `WorkOrder`.
- `WorkOrderAssignment`.
- `WorkLog`.
- `MaterialUsage`.
- `MaintenancePlan`.
- `MaintenanceOccurrence`.

Work order creation, assignment, work logging, completion and maintenance occurrence work-order
creation are service-layer workflows. These services record audit events for critical changes and
keep completed work logs as auditable records.

A work order may link to a Service Desk ticket, related assets, an organization unit and structured
room/rack location. Work logs may link to a work order, a ticket or both, and may include related
assets, location and free-text material usage.

Corrections to completed work are represented through amendment work logs rather than mutating the
original record. Material usage intentionally does not decrement stock; full inventory integration
is deferred until an approved inventory module exists.

The first server-rendered work management UI uses policy-filtered selectors for list/detail screens
and service-layer forms for work order creation, assignment, work log recording and completion.

## Phase 6 Reporting and controlled exchange foundation

Implemented reporting and exchange entities:

- `ReportExport`.
- `ImportBatch`.
- `ImportPreviewRow`.
- `ScheduledReport`.

Dashboard and report selectors compose permission-filtered source querysets from Service Desk,
assets, software assets and work management. The initial report types cover dashboard summary,
tickets by status, assets by lifecycle status, software license compliance, work orders by status
and technician workload.

Controlled CSV/XLSX exports preserve audit-friendly metadata: actor, report type, export format, row
count, stable field names, field sensitivity metadata, generated file name and completion status.
Export payloads intentionally exclude license keys, unmasked secret values, raw attachments and
authentication data.

CSV/XLSX import preview records uploaded file metadata and parsed row-level validation results
without changing operational records. Import confirmation adds the actor, timestamp, reason,
applied/skipped counts and per-row target/result metadata. The MVP flow is create-only or
already-matched skip, and applies rows through domain services for assets, software installations
and work logs.

`ScheduledReport` stores schedule metadata, recipients and last delivery state. Celery beat runs
the due-report delivery task on a configurable interval and each generated export is audited.

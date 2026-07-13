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

Future phases will add the remaining business domains in the approved order:

1. Software asset management.
2. Work management.
3. Reporting and controlled exchange.

Software, work management and reporting models are not implemented yet.

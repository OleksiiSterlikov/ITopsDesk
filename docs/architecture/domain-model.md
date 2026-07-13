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

Future phases will add the remaining business domains in the approved order:

1. Asset inventory.
2. Software asset management.
3. Work management.
4. Reporting and controlled exchange.

Asset, software, work management and reporting models are not implemented yet.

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

Future phases will add the business domains in the approved order:

1. Organizations, roles and locations.
2. Service Desk.
3. Asset inventory.
4. Software asset management.
5. Work management.
6. Reporting and controlled exchange.

No Service Desk, asset, software, work management or reporting models are implemented yet.

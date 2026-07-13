# Permission matrix

This matrix is the Phase 2 starting point for server-side policies. It must be refined as each
business module is implemented.

| Role | Organization data | Location data | Audit data | Phase 2 Service Desk intent |
| --- | --- | --- | --- | --- |
| `REQUESTER` | Read own profile only | Read active locations for request context | No direct access | Create and view own tickets |
| `TECHNICIAN` | Read scoped teams and units | Read scoped active locations | No direct access | Work assigned queues and tickets |
| `ENGINEER` | Read scoped teams and units | Read scoped active locations | No direct access | Handle escalated work and linked assets |
| `TEAM_LEAD` | Manage scoped units and team assignments | Manage scoped operational locations | Read scoped operational history when approved | Manage team queue and assignments |
| `ASSET_MANAGER` | Read scoped units | Read and maintain asset-related locations | Read asset-related history when approved | Link assets to tickets |
| `SOFTWARE_MANAGER` | Read scoped units | Read software-relevant locations | Read software-related history when approved | Link software/license work to tickets |
| `SERVICE_DESK_MANAGER` | Read service desk scope | Read active service desk locations | Read service desk history when approved | Manage queues, categories, SLA and assignments |
| `AUDITOR` | Read approved datasets | Read approved datasets | Read audit events; no mutation | Review tickets and operational history |
| `SYSTEM_ADMIN` | Manage configuration and role assignments | Manage reference locations | No audit mutation through ordinary admin | Configure system-level settings |

## Enforcement rules

- Every permission decision must happen on the server.
- Role assignments are explicit `RoleAssignment` records with `GLOBAL`, `ORGANIZATION_UNIT` or
  `TEAM` scope.
- Organization-unit scope applies to descendant units.
- Team scope applies only to that team unless a broader organization-unit assignment exists.
- Audit events are append-only and unavailable for ordinary admin mutation.
- System administration does not automatically grant sensitive business-field access.

## Phase 2 policy checkpoints

- Ticket creation allows authenticated users through the Service Desk policy helper.
- Ticket assignment is restricted to service desk manager or queue/team/unit scope.
- Ticket visibility combines requester/affected user, direct assignment, queue/team scope and
  manager scope.
- Ticket creation, assignment and status changes record audit events with correlation IDs when a
  request context is active.
- Ticket comments, attachments, SLA events and notifications are created through service-layer
  workflows.

## Remaining permission work

- Protected attachment downloads exist for the first Service Desk UI slice; any future media
  surface must keep object-level checks.
- Future ticket API views must call `apps.service_desk.policies` and
  `apps.service_desk.selectors`.
- Field-level permissions for sensitive data are still planned for later phases.

# Permission matrix

This matrix is the Phase 6 starting point for server-side policies. It must be refined as each
business module is implemented.

| Role | Organization data | Location data | Audit data | Service Desk intent | Asset intent | Software intent | Work intent | Reporting intent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `REQUESTER` | Read own profile only | Read active locations for request context | No direct access | Create and view own tickets | View assigned or responsible assets | View own user-targeted installations | View work through visible tickets only | No direct report access |
| `TECHNICIAN` | Read scoped teams and units | Read scoped active locations | No direct access | Work assigned queues and tickets | View assigned or responsible assets | View software context for assigned or visible assets | Record work for assigned work orders and workable tickets | No direct report access |
| `ENGINEER` | Read scoped teams and units | Read scoped active locations | No direct access | Handle escalated work and linked assets | View assigned or responsible assets | View software context for escalated or visible assets | Record escalated work for assigned work orders and workable tickets | No direct report access |
| `TEAM_LEAD` | Manage scoped units and team assignments | Manage scoped operational locations | Read scoped operational history when approved | Manage team queue and assignments | View assigned or responsible assets | View scoped software context without secret access by default | Assign and complete scoped work orders | View/export operational and workload reports |
| `ASSET_MANAGER` | Read scoped units | Read and maintain asset-related locations | Read asset-related history when approved | Link assets to tickets | Create, assign, move and maintain scoped assets | View software linked to scoped assets without secret access by default | View work linked to scoped assets and create maintenance plans | View/export asset reports and preview asset CSV imports |
| `SOFTWARE_MANAGER` | Read scoped units | Read software-relevant locations | Read software-related history when approved | Link software/license work to tickets | View assigned or responsible assets | Maintain catalog, licenses, entitlements, allocations, installations and secret references in scope | View software-related work and future work-order links | View/export software compliance reports and preview software-installation CSV imports |
| `SERVICE_DESK_MANAGER` | Read service desk scope | Read active service desk locations | Read service desk history when approved | Manage queues, categories, SLA and assignments | View assigned or responsible assets | View software context needed for tickets | Create, assign and complete scoped work orders | View/export ticket and work reports and preview work-log CSV imports |
| `AUDITOR` | Read approved datasets | Read approved datasets | Read audit events; no mutation | Review tickets and operational history | Read approved scoped asset datasets | Read approved software and compliance datasets without secret reveal | Read approved completed work datasets | View/export approved reports without import mutation |
| `SYSTEM_ADMIN` | Manage configuration and role assignments | Manage reference locations | No audit mutation through ordinary admin | Configure system-level settings | Create and maintain assets through approved workflows | Configure and maintain software records through approved workflows; no automatic business-secret reveal outside policy | Configure and maintain work records through approved workflows; no audit bypass | Configure reporting metadata and preview imports without business-secret bypass |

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

## Phase 3 policy checkpoints

- Asset creation is restricted to asset managers or system administrators.
- Asset visibility combines direct assignment, responsible person and asset manager/auditor
  organization-unit scope.
- Asset mutation is restricted to system administrators or scoped asset managers.
- Asset creation, assignment, movement, status changes, attachment uploads and ticket links record
  audit events.
- Asset attachment downloads require object-level visibility and are not exposed as predictable
  public media URLs.

## Phase 4 policy checkpoints

- Software catalog visibility is available to authenticated users for active products.
- Software catalog mutation is restricted to software managers and system administrators.
- License, entitlement, allocation and installation mutation is restricted to scoped software
  managers or system administrators.
- License secret references store only external references and require license-management
  permission to open or verify.
- Installation visibility combines target user, linked asset visibility, software-manager scope
  and auditor scope.
- Software product, license, entitlement, allocation, installation, removal, verification and
  ticket-link workflows record audit events or installation history as appropriate.

## Phase 5 policy checkpoints

- Work order creation is available to scoped work, asset, software and service desk roles.
- Work order assignment is restricted to scoped team leads, service desk managers or system
  administrators.
- Work log recording is available to assigned technicians/engineers or users who can work the
  linked ticket.
- Work order completion requires an assigned worker or scoped work manager.
- Work order and work log visibility combines creator, assignment, linked ticket visibility, linked
  asset visibility, organization-unit scope and auditor scope.
- Work order creation, assignment, work logging, completion, maintenance plan creation and
  maintenance occurrence work-order creation record audit events.

## Phase 6 policy checkpoints

- Dashboard and report visibility is restricted to manager, auditor and system administrator roles.
- Report rows use permission-filtered source selectors from Service Desk, assets, software assets
  and work management.
- Controlled CSV exports are restricted by report type and field sensitivity, then recorded in
  audit events.
- CSV import preview is restricted by import domain: assets, software installations or work logs.
- Import preview batch detail requires current permission for the batch import type.
- CSV import confirmation requires the same domain permission, a clean completed preview and an
  explicit reason before applying create-only rows through domain services.
- `make permission-matrix-check` verifies role coverage, report export role mappings and report
  field sensitivity mappings.

## Remaining permission work

- Protected attachment downloads exist for Service Desk and Asset UI slices; any future media
  surface must keep object-level checks.
- Future ticket API views must call `apps.service_desk.policies` and
  `apps.service_desk.selectors`.
- Future asset API views must call `apps.assets.policies` and `apps.assets.selectors`.
- Future software API views must call `apps.software_assets.policies` and
  `apps.software_assets.selectors`.
- Future work management API views must call `apps.work_management.policies` and
  `apps.work_management.selectors`.
- Future reporting API views must call `apps.reports.policies`, `apps.reports.selectors` and
  `apps.reports.services`.
- New sensitive report fields must be registered with sensitivity metadata before export.

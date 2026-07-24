# Permissions

The foundation phase established Django authentication with a custom user model.

## Phase 1 policy foundation

Business role assignments are explicit records in `apps.organizations.RoleAssignment`.
Django groups may still support framework permissions later, but they are not the only
representation of business roles.

Initial role scopes:

- `GLOBAL`.
- `ORGANIZATION_UNIT`.
- `TEAM`.

Policy helpers in `apps.organizations.policies` enforce active role checks and organization
ancestor scope checks. New business views must call server-side policies before exposing protected
workflows.

See `docs/architecture/permission-matrix.md` for the current role matrix.

## Phase 2 Service Desk policy foundation

Service Desk policy helpers in `apps.service_desk.policies` enforce the first ticket access rules:

- authenticated users may create requester tickets;
- requesters and affected users may view their own tickets;
- assigned technicians may view and work their tickets;
- technicians, engineers and team leads may work tickets in scoped queues;
- service desk managers may assign and view tickets within approved scope.

Permission-filtered ticket list/detail querysets start in `apps.service_desk.selectors`.
Server-rendered Service Desk views call these policies or selectors on the server. APIs added
later must follow the same boundary.

When `SERVICE_DESK_PUBLIC_INTAKE_ENABLED=True`, anonymous internal-network users may create a
limited public ticket and check only that ticket by ticket number plus access code. Public access
does not expose ticket lists, protected attachments, internal comments or staff workflow actions.
Production settings default this capability to disabled so the deployment can return to
registered-user-only intake without changing the Service Desk module.

Django admin keeps operational ticket records read-only so administrators cannot silently bypass
service-layer history, audit and notification workflows. Reference data such as categories,
priorities, queues and SLA policies remains editable through admin.

## Phase 3 Asset inventory policy foundation

Asset inventory policy helpers in `apps.assets.policies` enforce the first asset access rules:

- asset managers and system administrators may create asset records;
- assigned users and responsible persons may view their own assets;
- asset managers may view and manage assets in their approved organization-unit scope;
- auditors may view approved asset datasets but cannot mutate asset records through the UI;
- protected attachment downloads require object-level asset visibility.

Permission-filtered asset list/detail querysets start in `apps.assets.selectors`. Server-rendered
asset views call these policies or selectors on the server. APIs added later must follow the same
boundary.

Django admin keeps operational asset records read-only so administrators cannot silently bypass
service-layer assignment, movement, status history and audit workflows. Reference data such as
categories, manufacturers and models remains editable through admin.

## Phase 4 Software asset policy foundation

Software asset policy helpers in `apps.software_assets.policies` enforce the first software access
rules:

- authenticated users may view active software catalog metadata;
- software managers and system administrators may maintain the software catalog;
- software managers may maintain licenses, entitlements, allocations and installations in approved
  organization-unit scope;
- auditors may view approved license and installation datasets without mutation;
- license secret references require software-license management permission and never expose actual
  license keys from ITOps Desk;
- installation visibility combines target user, linked asset visibility, organization-unit scope
  and auditor scope.

Permission-filtered software product, license, installation and compliance querysets start in
`apps.software_assets.selectors`. Server-rendered software views call these policies or selectors on
the server. APIs added later must follow the same boundary.

Django admin keeps operational software license, allocation, installation and history records
read-only so administrators cannot silently bypass service-layer audit and history workflows.
Reference data such as vendors, products, editions and versions remains editable through admin.

## Phase 5 Work management policy foundation

Work management policy helpers in `apps.work_management.policies` enforce the first work access
rules:

- technicians and engineers may record work for assigned work orders or tickets they can work;
- team leads and service desk managers may assign and manage work within approved scope;
- asset managers may view work linked to assets in approved scope;
- auditors may view approved completed work datasets without mutation;
- work order completion requires an assigned worker or a scoped work manager;
- maintenance plan management starts with team lead, asset manager, service desk manager and system
  administrator roles.

Permission-filtered work order and work log querysets start in
`apps.work_management.selectors`. Server-rendered work views call these policies or selectors on
the server. APIs added later must follow the same boundary.

Django admin keeps operational work orders, assignments, logs, material usage and maintenance
records read-only so administrators cannot silently bypass service-layer audit workflows. Reference
data such as work types remains editable through admin.

## Phase 6 Reporting and controlled exchange policy foundation

Reporting policy helpers in `apps.reports.policies` enforce the first reporting access rules:

- team leads, asset managers, software managers, service desk managers, auditors and system
  administrators may view dashboard and report screens;
- controlled CSV export is restricted to report-view manager, auditor and system administrator
  roles and further narrowed by report type;
- export fields have sensitivity metadata and must pass field-level policy before appearing in CSV;
- CSV asset import preview is restricted to asset managers and system administrators;
- CSV software-installation import preview is restricted to software managers and system
  administrators;
- CSV work-log import preview is restricted to service desk managers and system administrators;
- import preview batch details and confirmation require current permission for that import type.

Dashboard and report rows are built from permission-filtered source-domain selectors. CSV export
records the exported field list and field sensitivity metadata in audit events. CSV import preview
creates row-level validation records without applying operational changes. CSV confirmation then
requires a clean completed preview, an explicit reason and domain permission before applying
create-only rows through asset, software-installation or work-log services.

Django admin keeps report exports, import batches and import preview rows read-only so
administrators cannot silently alter controlled exchange history. Scheduled report metadata is
editable through admin until a service-layer scheduling workflow is added.

## Current limitations

- The first Service Desk UI slice enforces object-level permissions, but internal API endpoints
  are not implemented yet.
- The first Asset UI slice enforces object-level permissions, but internal API endpoints are not
  implemented yet.
- The first Software UI slice enforces object-level permissions, but internal API endpoints are not
  implemented yet.
- The first Work Management UI slice enforces object-level permissions, but internal API endpoints
  are not implemented yet.
- The first Reporting UI slice enforces report and import-preview permissions, but internal API
  endpoints are not implemented yet.
- UI button visibility must not be treated as authorization.
- Additional sensitive report fields must be registered with field sensitivity before export.
- XLSX exchange and scheduled report delivery are not implemented yet.

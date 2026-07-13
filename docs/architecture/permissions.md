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

## Current limitations

- The first Service Desk UI slice enforces object-level permissions, but internal API endpoints
  are not implemented yet.
- The first Asset UI slice enforces object-level permissions, but internal API endpoints are not
  implemented yet.
- Object-level permissions for software and work orders are not implemented yet.
- UI button visibility must not be treated as authorization.
- Sensitive field-level permissions are planned for later domain phases.

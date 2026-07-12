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

See `docs/architecture/permission-matrix.md` for the starting role matrix used before Phase 2.

## Current limitations

- Object-level permissions for tickets, assets, software and work orders are not implemented yet.
- UI button visibility must not be treated as authorization.
- Sensitive field-level permissions are planned for later domain phases.

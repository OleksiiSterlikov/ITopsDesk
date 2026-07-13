# Asset inventory plan

## Context

Phase 3 will introduce equipment and asset inventory after the Service Desk backend and minimal
usable UI slice are in place.

## Status

Implemented as the first asset inventory foundation:

- `apps.assets` bounded Django app with models, admin, services, selectors, policies and views.
- Initial server-rendered asset list, detail, create, assignment, movement, status, attachment and
  ticket-link workflows.
- Protected asset attachment downloads with object-level authorization.
- Idempotent `seed_asset_reference_data` command for local reference data.
- Focused model, service, policy, selector and view tests.

## Scope

- Add the `apps.assets` bounded app.
- Model asset categories, manufacturers, models, assets, identifiers, assignments, movements,
  status history, attachments and relations.
- Preserve movement and assignment history through service-layer workflows.
- Add asset selectors, policies, admin registration and focused tests.
- Add initial asset list/detail/create screens only after service behavior is covered.
- Prepare future links from assets to Service Desk tickets.

## Out of scope

- Automatic discovery, SNMP, remote management and vulnerability scanning.
- Procurement/accounting integration.
- Software installation inventory, which belongs to Phase 4.
- QR label printing beyond storing stable non-secret identifiers.

## Implementation steps

1. Create `apps.assets` and add the initial asset plan/status documentation. Done.
2. Implement reference models: `AssetCategory`, `Manufacturer`, `AssetModel`. Done.
3. Implement `Asset`, `AssetIdentifier`, `AssetAssignment`, `AssetMovement`,
   `AssetStatusHistory`, `AssetAttachment` and `AssetRelation`. Done.
4. Add service functions for create, assign, move and status-change workflows. Done.
5. Add policy helpers for asset managers, responsible users and scoped read access. Done.
6. Add selectors for asset list/detail screens with search-ready fields. Done.
7. Add model, service, permission and history tests. Done.
8. Update architecture, domain model, permissions and changelog. Done.

## Validation

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Notes

- Asset movement must create a movement record; do not silently update location or assignee.
- Inventory numbers must be unique when present.
- Serial numbers should be normalized and checked for likely duplicates.
- Purchase cost and other sensitive fields require explicit field-level permission decisions.
- Phase 3 stores QR payloads as non-secret stable UUID values; printable labels can build on this
  later.
- Phase 3 does not yet implement import/export, advanced saved filters or field-level masking for
  purchase cost.

# Asset inventory plan

## Context

Phase 3 will introduce equipment and asset inventory after the Service Desk backend and minimal
usable UI slice are in place.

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

1. Create `apps.assets` and add the initial asset plan/status documentation.
2. Implement reference models: `AssetCategory`, `Manufacturer`, `AssetModel`.
3. Implement `Asset`, `AssetIdentifier`, `AssetAssignment`, `AssetMovement`,
   `AssetStatusHistory`, `AssetAttachment` and `AssetRelation`.
4. Add service functions for create, assign, move and status-change workflows.
5. Add policy helpers for asset managers, responsible users and scoped read access.
6. Add selectors for asset list/detail screens with search-ready fields.
7. Add model, service, permission and history tests.
8. Update architecture, domain model, permissions and changelog.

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

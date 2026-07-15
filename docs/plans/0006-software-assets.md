# Software asset management plan

## Context

Phase 4 introduces software asset and license management after the organization, location, Service
Desk and asset inventory foundations are in place.

The implementation must preserve the modular monolith boundaries:

- domain rules in `apps.software_assets.services`;
- complex reads in `apps.software_assets.selectors`;
- authorization in `apps.software_assets.policies`;
- request orchestration in forms and views;
- critical changes recorded through `apps.audit`;
- links to assets and Service Desk tickets through explicit relationship models.

## Status

Implemented as the initial Phase 4 foundation. License key/secret storage approach is approved in
`docs/decisions/0002-license-secret-references.md`. Operational NAS/KeePassXC setup is documented
in `docs/operations/license-secret-references.md`.

## Scope

- Add the `apps.software_assets` bounded Django app.
- Model software vendors, products, editions and versions.
- Model software licenses, entitlements and allocations.
- Model software installations for asset-, user-, organization-unit- and location-based usage.
- Preserve installation and removal history through service-layer workflows.
- Link software records to assets and Service Desk tickets.
- Add license compliance and expiry selectors for the first reporting slice.
- Add protected handling for license keys and secret references.
- Add duplicate-detection rules for active installations.
- Add initial server-rendered list/detail/create workflows after service behavior is covered.
- Add focused model, service, policy, selector and view tests.

## Out of scope

- Automatic software discovery.
- Software deployment, removal or patch automation.
- Vulnerability scanning.
- Procurement/accounting integration.
- Public external API access.
- Full work-order links until `apps.work_management` exists.
- Import/export implementation beyond a documented duplicate-detection and preview plan.

## Proposed entities

Reference/catalog entities:

- `SoftwareVendor`.
- `SoftwareProduct`.
- `SoftwareEdition`.
- `SoftwareVersion`.

License entities:

- `SoftwareLicense`.
- `LicenseEntitlement`.
- `LicenseAllocation`.
- `LicenseSecretReference`.

Installation entities:

- `SoftwareInstallation`.
- `SoftwareInstallationHistory`.
- `SoftwareRelation`.
- `SoftwareTicketLink`.

## Initial service workflows

1. Create and update software vendor/product/edition/version reference data.
2. Create license and entitlement records.
3. Allocate license entitlement to a user, asset, organization unit or location.
4. Register software installation for an asset, user, organization unit or location.
5. Verify an installation.
6. Remove an installation while preserving history.
7. Link software records to tickets and assets.
8. Record license secret reference creation, update, verification and removal events through audit.

## Required rules

- Product, edition and version must remain distinct entities.
- License allocations must not exceed entitlements unless an authorized override is recorded.
- OEM licenses must remain associated with the original device unless policy explicitly allows
  otherwise.
- Active duplicate installations must be detected by product, version, target and active period.
- Removal closes an active installation record instead of deleting it.
- Manual records must preserve source and confidence so future discovery data can coexist.
- Actual license keys and secrets must not be stored in the ITOps Desk database for the MVP.
- License secret references must never include the unmasked secret in ordinary lists, exports, logs,
  audit diffs, URLs or QR codes.
- Opening the external secret location or verifying a reference requires an explicit permission
  check and audit event.

## Policy checkpoints

- `SOFTWARE_MANAGER` can maintain catalog, license, entitlement, allocation and installation
  records inside approved scope.
- `ASSET_MANAGER` can view software linked to assets inside approved asset scope but cannot reveal
  license secrets by default.
- `TECHNICIAN` and `ENGINEER` can view software context required for assigned tickets or assets.
- `AUDITOR` can read approved datasets, including compliance summaries, without mutating records or
  revealing secrets.
- `SYSTEM_ADMIN` can configure the system but does not automatically receive access to unmasked
  license secrets unless policy grants it.

## License key and secret storage decision

Approved approach: store only an external secret reference.

Rejected alternatives:

- Store encrypted license secret ciphertext in PostgreSQL with application-managed encryption.
- Store encrypted license secret ciphertext in PostgreSQL with envelope encryption and an external
   KMS/Vault.
- Store no secret-related location metadata in the MVP.

Preferred MVP direction:

- Use `LicenseSecretReference` with fields for provider, external identifier, masked display value,
  last verified timestamp and responsible unit.
- Use `provider = PASSWORD_MANAGER` and `provider_name = KeePassXC` for the initial NAS-hosted
  KeePassXC database workflow.
- Keep the domain model ready for encrypted storage later, but do not implement reversible storage
  until operational key management, backup/restore and break-glass procedures are documented.

## Implementation steps

1. Approve the license secret storage approach and document the decision. Done.
2. Create `apps.software_assets` and add it to settings. Done.
3. Implement catalog models and admin registration. Done.
4. Implement license, entitlement and allocation models. Done.
5. Implement installation and installation history models. Done.
6. Implement software-to-asset and software-to-ticket link models. Done.
7. Add service workflows for catalog, licenses, allocations, installations and removals. Done.
8. Add policies and permission-filtered selectors. Done.
9. Add duplicate-detection and compliance selectors. Done.
10. Add initial server-rendered catalog/license/installation screens. Done.
11. Add tests for models, constraints, services, permissions, selectors and views. Done.
12. Update architecture, domain model, permissions, README and changelog. Done.

## Validation

- `make lint`
- `make typecheck`
- `make test`
- `make test-cov`
- `make migrations-check`
- `make security-check`

## Open risks

- External secret reference drift can occur if the referenced secret is moved or removed outside
  ITOps Desk.
- Field-level permissions must be implemented before showing cost, contract or secret-related
  fields broadly.
- Compliance reports must use permission-filtered querysets.
- Import/export must exclude license secrets unless a separate privileged workflow is approved.
- Work-order links may need a follow-up migration after Phase 5 introduces `apps.work_management`.

# 0002: Store license secrets as external references

## Status

Accepted

## Context

Phase 4 introduces software licenses and installations. License records may need to point to
license keys, activation credentials, contract portal credentials or other secrets.

ITOps Desk is an internal system, but these values are still high-risk data. Storing reversible
secrets in the application database would require operational key management, rotation,
backup/restore, break-glass procedures, reveal auditing and incident-response playbooks.

The MVP must support license governance without making ITOps Desk the primary secret vault.

## Decision

For the MVP, ITOps Desk will not store actual license keys or secret values.

Actual secrets will be stored in a KeePass/KeePassXC `.kdbx` database on a protected NAS share
available only to a limited administrator group. Authorized administrators open this database with
KeePassXC from their workstations. ITOps Desk does not mount the NAS share and does not receive NAS
or KeePass credentials.

Software license records will store `LicenseSecretReference` metadata only:

- secret provider or storage location type;
- external secret identifier or path;
- masked display value;
- responsible organizational unit;
- owner/contact information when needed;
- last verified timestamp;
- verification status and notes.

The application must never store the unmasked license secret in source code, ordinary settings,
database fields, URLs, QR codes, logs, audit diffs, notifications, imports or exports.

Operational setup is documented in `docs/operations/license-secret-references.md`.

## Consequences

- The initial implementation has a smaller security blast radius.
- Existing organizational secret stores, password managers or vaults remain the source of truth for
  actual license secrets.
- ITOps Desk can track ownership, compliance, expiry and reference validity without exposing the
  secret value.
- Users may need to open the external secret system to retrieve the actual value.
- Reference drift is possible when an external secret is moved or removed outside ITOps Desk.
- Future reversible storage requires a separate architecture decision and security review.

## Required controls

- Creating, updating, verifying or removing a secret reference must create an audit event.
- Opening or copying an external secret reference must require an explicit permission check and
  audit event.
- Ordinary list/detail/report/export screens must show only masked values and metadata.
- Import/export workflows must exclude actual secrets.
- Field-level permissions must protect contract, cost and secret-reference metadata where required.

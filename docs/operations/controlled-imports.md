# Controlled imports

Controlled imports are privileged workflows. The current implementation supports CSV preview only;
confirmed imports are designed here and must be implemented per domain before mass updates are
enabled.

## Current implemented state

- CSV files can be uploaded for preview.
- Preview rows are parsed into `ImportPreviewRow` with normalized data, matching keys and
  row-level errors.
- Duplicate rows are detected within the uploaded payload where practical.
- Preview creates audit event `reports.import_preview.created`.
- Preview does not create, update or delete operational records.

## Confirmed import design

Confirmed import processing must be a separate service-layer workflow after preview. A future
confirmation service must:

- require a completed `ImportBatch`;
- reject batches with invalid or duplicate rows unless an approved override workflow exists;
- require an explicit confirmation reason;
- process rows inside domain-specific service functions rather than direct model writes;
- use stable matching keys and never match by non-unique display names only;
- preserve idempotency through a batch identifier plus row number or approved external identifier;
- create per-row result metadata without deleting the original preview row;
- record audit events for preview confirmation, row application, rejected rows and rollback actions;
- avoid storing license keys, passwords, tokens or raw attachment contents in import payloads;
- run inside explicit transactions with clear partial-failure behavior.

## Domain matching rules

Asset imports must match in this order:

1. internal `public_id`;
2. `inventory_number`;
3. approved external identifier;
4. normalized `serial_number` with manual conflict review.

Software installation imports must match in this order:

1. installation UUID or approved external identifier;
2. target asset UUID plus normalized product, edition and version;
3. target user or location plus normalized product and active period;
4. manual conflict review.

Work log imports must match in this order:

1. approved work-log UUID or external identifier;
2. work order number plus work date plus author plus performed action hash;
3. ticket number plus work date plus author plus performed action hash;
4. manual conflict review.

## Rejected data

Confirmed import processing must reject:

- license keys or secrets;
- authorization headers, API tokens and session identifiers;
- raw HTML attachments;
- user-controlled file paths;
- rows that identify target records only by non-unique names;
- rows that would bypass service-layer audit or history workflows.

## Operational controls

- Imports are performed by system administrators or the relevant domain manager role.
- A second-person approval is required before enabling destructive or overwrite-capable imports.
- A database backup must exist before bulk import confirmation in production.
- A rollback note must be attached to the import batch before confirmation.
- Result reports must be retained with the import batch for audit review.

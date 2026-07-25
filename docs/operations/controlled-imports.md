# Controlled imports

Controlled imports are privileged workflows. The MVP release candidate supports CSV/XLSX preview
and safe confirmation for create-only or already-matched rows. XLSX support uses `openpyxl` and
keeps the same preview-first, confirmation-based controls as CSV.

## Current implemented state

- CSV and XLSX files can be uploaded for preview.
- XLSX preview rejects formulas; malformed workbook and macro/embedded-object hardening should be
  expanded before accepting large external files.
- Preview rows are parsed into `ImportPreviewRow` with normalized data, matching keys and
  row-level errors.
- Duplicate rows are detected within the uploaded payload where practical.
- Preview creates audit event `reports.import_preview.created`.
- Preview does not create, update or delete operational records.
- Confirmation requires a completed preview batch, an explicit reason and current permission for
  the import domain.
- Confirmation rejects batches that contain invalid or duplicate preview rows.
- Confirmation applies rows through domain services and creates audit event
  `reports.import_batch.confirmed`.
- Confirmation is idempotent at the batch level: an already confirmed batch is not applied again.
- Row-level result metadata is retained on the original `ImportPreviewRow`.

## Confirmation behavior

Asset import confirmation:

- matches existing assets by `public_id`, `inventory_number` or normalized `serial_number`;
- skips already matched assets without changing them;
- creates new assets through `apps.assets.services.create_asset`;
- requires `category_code` and `manufacturer_code` for new assets;
- supports optional `responsible_unit_code`, `hostname`, `mac_address`, `ip_address` and `notes`;
- does not create external identifiers yet because that requires a dedicated identifier service.

Software installation import confirmation:

- matches `SoftwareProduct` by normalized `product_name`, optionally narrowed by `vendor_code`;
- optionally matches `SoftwareVersion` by normalized `version`;
- requires `target_asset_public_id` or `target_user`;
- creates installations through `apps.software_assets.services.register_installation`;
- marks the source as `IMPORT`;
- rejects location-only rows until structured location matching is implemented.

Work log import confirmation:

- requires `work_order_number` or `ticket_number`;
- requires ISO `work_date`, positive integer `duration_minutes`, `performed_action` and `result`;
- creates logs through `apps.work_management.services.record_work_log`.

The MVP confirmation flow is intentionally create-only. Broad update, overwrite, destructive or
second-person override imports remain post-MVP work.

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

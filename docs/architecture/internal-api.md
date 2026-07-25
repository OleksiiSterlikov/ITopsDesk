# Internal API foundation

ITOps Desk exposes authenticated internal endpoints under `/api/v1/`. The server-rendered UI
remains the primary interface; the API is for controlled internal integrations and automation.

## Rules

- Endpoints require an authenticated Django session.
- Querysets are filtered through domain selectors.
- Mutations call service-layer functions so audit, history and notifications remain consistent.
- Serializers explicitly allowlist fields. Do not expose model fields automatically.
- Ordinary report/export APIs never include license keys, unmasked secret values or attachments.

## Endpoint map

Service Desk:

- `GET/POST /api/v1/service-desk/tickets/`
- `GET /api/v1/service-desk/tickets/<ticket_id>/`
- `POST /api/v1/service-desk/tickets/<ticket_id>/assign/`
- `POST /api/v1/service-desk/tickets/<ticket_id>/status/`
- `POST /api/v1/service-desk/tickets/<ticket_id>/comments/`

Assets:

- `GET/POST /api/v1/assets/`
- `GET /api/v1/assets/<asset_id>/`
- `POST /api/v1/assets/<asset_id>/assign/`
- `POST /api/v1/assets/<asset_id>/move/`
- `POST /api/v1/assets/<asset_id>/status/`

Software assets:

- `GET/POST /api/v1/software/products/`
- `GET /api/v1/software/products/<product_id>/`
- `GET/POST /api/v1/software/installations/`
- `POST /api/v1/software/installations/<installation_id>/verify/`
- `POST /api/v1/software/installations/<installation_id>/remove/`

Work management:

- `GET/POST /api/v1/work/orders/`
- `GET /api/v1/work/orders/<work_order_id>/`
- `POST /api/v1/work/orders/<work_order_id>/assign/`
- `POST /api/v1/work/orders/<work_order_id>/logs/`
- `POST /api/v1/work/orders/<work_order_id>/complete/`

Reports and controlled exchange:

- `GET /api/v1/reports/dashboard/`
- `GET /api/v1/reports/<report_type>/rows/`
- `POST /api/v1/reports/<report_type>/export/`
- `POST /api/v1/reports/imports/preview/`

## Current gaps

- API schema publishing and token-based service authentication are still future hardening work.
- Import update/overwrite remains intentionally out of scope until second-person approval exists.

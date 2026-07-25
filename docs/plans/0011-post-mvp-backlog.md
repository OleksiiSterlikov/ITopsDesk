# Post-MVP backlog

## Context

The MVP release candidate is intentionally conservative: safe create-only import confirmation,
server-rendered workflows and repository-verifiable production gates. This backlog
captures follow-up work that should not block `v0.1.0` unless UAT or DevOps identifies it as a
launch blocker.

## Status

Backlog prepared. No implementation is started in this plan.

## Priority backlog

### 1. XLSX dependency decision

Status: initial decision made for `openpyxl` and implemented for controlled import preview/export.
Remaining goal: expand parser hardening before accepting large external workbooks.

Acceptance notes:

- compare `openpyxl` and alternatives;
- document file size limits, formula handling, merged-cell behavior and memory profile;
- reject macros and embedded objects;
- add tests for malformed XLSX files;
- keep license keys and secrets excluded from ordinary import/export.

### 2. Scheduled report delivery

Status: initial Celery beat delivery is implemented. Remaining goal: add deeper monitoring and
recipient-specific policy reviews before broad rollout.

Acceptance notes:

- service-layer schedule execution;
- per-recipient permission filtering at send time;
- audit event for every scheduled export;
- retry-safe notification delivery;
- clear failure visibility in monitoring.

### 3. Import update/overwrite workflow with second-person approval

Goal: allow controlled updates only after an explicit approval workflow exists.

Acceptance notes:

- preview must show before/after values;
- updates require a confirmation reason and second-person approval;
- destructive changes require a backup reference;
- partial failure behavior must be explicit;
- every changed row must be auditable and reversible where practical.

### 4. Deeper UI/API permission tests

Goal: expand authorization regression coverage for server-rendered UI and future internal APIs.

Acceptance notes:

- object-level denial tests for all detail/download/action views;
- report field sensitivity tests for newly added fields;
- API permission tests before exposing `/api/v1/` workflows;
- tests for stale role assignments and inactive organizational scope.

### 5. Production monitoring and alerts

Goal: move from health checks to operational visibility.

Acceptance notes:

- request latency and error-rate metrics;
- Celery queue depth and failed task alerts;
- PostgreSQL backup age and restore-drill age alerts;
- controlled export/import volume anomaly alerts;
- documented escalation path and dashboard ownership.

## Release policy

Items in this backlog are post-MVP by default. Promote an item to pre-release only if UAT, security
review or DevOps marks it as a blocker in `docs/operations/release-gate-signoff.md`.

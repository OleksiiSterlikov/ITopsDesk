# MVP gap closure plan

## Context

The foundation phases are implemented and CI is green. This plan closes the remaining MVP gaps
before preparing a release candidate. The goal is to stabilize and verify the existing modular
Django monolith, not to start a new business domain.

## Status

Repository-verifiable implementation and gate execution complete. External production-launch gates
remain pending with the responsible owners.

## Scope

- Implement confirmed controlled CSV imports for the preview workflows that already exist.
- Keep XLSX exchange out of the first MVP release candidate.
- Run repository-verifiable Phase 7 gates locally.
- Prepare MVP release candidate documentation and release checklist.
- Keep production deployment on Docker Compose with PostgreSQL, Redis, Celery and protected media.

## XLSX decision

MVP release candidate is CSV-only.

Reasons:

- CSV import preview and export are already implemented and tested.
- XLSX requires a new production dependency and additional file parsing hardening.
- CSV is simpler to validate, diff, audit and support for the first internal rollout.
- XLSX can be added after MVP once real import/export usage is known.

## Controlled import acceptance criteria

- Import confirmation requires a completed preview batch.
- Confirmation rejects invalid or duplicate preview rows.
- Confirmation requires a reason.
- Confirmation processes rows through domain services rather than direct model writes.
- Confirmation is idempotent and does not apply the same batch twice.
- Confirmation records audit events and row-level result metadata.
- Confirmed imports never accept license keys, passwords, tokens or raw attachment data.

## Phase 7 gate execution

Repository-verifiable gates:

- CI-style PostgreSQL test run.
- Production readiness check.
- Docker build and smoke test.
- Local PostgreSQL backup/restore drill using Docker.
- Local performance smoke using readiness/report endpoints.

External gates that require the target environment or people:

- OSLK/KeePassXC restore/open drill.
- Business UAT sign-off.
- Production reverse proxy/TLS verification.

These external gates must be recorded before production launch, but they cannot be honestly marked
complete from the repository alone.

## Implementation steps

1. Done: create this plan.
2. Done: extend reporting import models with confirmation metadata.
3. Done: implement confirmed CSV import services for assets, software installations and work logs.
4. Done: add view/form/template support for import confirmation.
5. Done: add tests for confirmation permissions, idempotency and rejected rows.
6. Done: document the CSV-only MVP decision.
7. Done: add release-candidate checklist and gate evidence.
8. Done: execute all repository-verifiable checks.
9. Done: commit and push the completed work in `0892cdc`.

## Remaining risks

- Confirmed imports are intentionally conservative; broad update/overwrite behavior should remain
  post-MVP.
- UAT and OSLK/KeePassXC restore evidence must be collected outside the repository.
- Performance smoke results from local Docker do not replace target-infrastructure measurements.

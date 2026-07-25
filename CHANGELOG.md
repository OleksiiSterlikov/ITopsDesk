# Changelog

All notable user-visible changes will be documented in this file.

## Unreleased

- Added internal `/api/v1/` endpoints for core Service Desk, asset, software, work and reporting
  workflows, plus controlled XLSX exchange, scheduled report delivery and requester
  confirm/reopen flows.
- Added feature-flagged public internal-network Service Desk intake with ticket-number plus access
  code lookup.
- Added MVP release gate sign-off, staging dry-run documentation, staging environment template and
  post-MVP backlog planning.
- Added MVP gap-closure work with confirmed controlled CSV imports for assets, software
  installations and work logs, CSV-only exchange documentation and release-candidate gate evidence.
- Added the Phase 6 closing and Phase 7 production hardening foundation with report-type and
  field-level export policies, confirmed import design documentation, readiness checks, permission
  matrix verification, CI coverage and UAT/restore readiness documentation.
- Added the Phase 6 reporting and controlled exchange foundation with permission-filtered
  dashboard counters, report rows, controlled CSV exports, CSV import preview rows, scheduled
  report metadata and server-rendered reporting workflows.
- Added the Phase 5 work management foundation with work orders, assignments, completed work logs,
  free-text material usage, maintenance foundation and server-rendered work workflows.
- Added the Phase 4 software asset management foundation with catalog, license, entitlement,
  allocation, installation, secret-reference, compliance selector and server-rendered software
  workflows.
- Added the Phase 3 asset inventory foundation with asset cards, identifiers, assignment and
  movement history, status history, protected attachments, ticket links and server-rendered asset
  workflows.
- Added the first server-rendered Service Desk screens and protected attachment downloads.
- Added the Phase 3 asset inventory implementation plan.
- Added the Phase 2 Service Desk backend foundation with tickets, queues, comments, attachments,
  assignments, SLA events, ticket history and notification primitives.
- Added Phase 1 hardening helpers, selectors, correlation IDs, demo seed data and a permission matrix.
- Started Phase 1 with organization, location and audit foundation models.
- Added the initial Django repository foundation.

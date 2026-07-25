# Production readiness

This checklist is the Phase 7 launch gate for an internal ITOps Desk deployment.

## Repository gates

Run before every production candidate:

```bash
make lint
make typecheck
make test
make test-cov
make migrations-check
make permission-matrix-check
make security-check
make production-readiness-check
```

## Runtime health

- `/health/` is the liveness endpoint and must not disclose dependency or environment details.
- `/health/ready/` is the readiness endpoint and checks database and cache availability.
- Reverse proxy health checks should use `/health/ready/` for traffic routing decisions.
- Public monitoring dashboards must not show settings, secrets, database URLs or Redis URLs.

## Threat review summary

Review these threats before launch:

- unauthorized access through missing server-side permission checks;
- overbroad CSV/XLSX exports of cost, contract, labor-time or secret-reference metadata;
- direct object access to protected attachments or import batches;
- unsafe confirmed imports that bypass service-layer audit/history workflows;
- production `DEBUG=True` or missing TLS/cookie security settings;
- stale database or NAS/KeePassXC backups;
- leaked `.env`, database dumps, media files or production attachments;
- unreviewed dependency or container vulnerabilities.

## Required evidence before launch

- CI run for the release commit.
- Docker image build and smoke test output.
- Controlled CSV/XLSX import preview and confirmation evidence for assets, software installations
  and work logs.
- Staging or target dry-run evidence from `docs/operations/staging-dry-run.md`.
- Migration plan and rollback note.
- PostgreSQL backup and restore drill result.
- OSLK/KeePassXC restore/open drill result.
- Permission matrix review result.
- Performance smoke result for the expected MVP dataset.
- UAT checklist result.
- Deployment operator and approver names.

Repository-verifiable release-candidate evidence is tracked in
`docs/operations/mvp-release-candidate.md`.
External gate sign-off is tracked in `docs/operations/release-gate-signoff.md`.

## Go/no-go criteria

Do not launch when:

- any repository gate fails;
- production settings are incomplete or use placeholder secrets;
- backup or restore has not been tested on target-like infrastructure;
- UAT critical workflows have blocking defects;
- field-level export permissions or attachment permissions are knowingly bypassed;
- the OSLK emergency access procedure is unknown to the approved administrators.
- `docs/operations/release-gate-signoff.md` still contains pending external gates.

# Deployment

Initial deployment target: an internal server or virtual machine using Docker Compose.

## Local Compose startup

1. Create `.env` from `.env.example` and replace placeholder values.
2. Run `docker compose up --build`.
3. Open `http://localhost:8000/health/` to verify the application process.
4. Open `http://localhost:8000/health/ready/` to verify database, cache and media storage
   readiness.

Docker Compose runs the `volume-permissions` one-shot service before `web` so the `media_data` and
`static_data` named volumes are writable by the non-root application user.

## Production notes

- Use `config.settings.production`.
- Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and database/Redis settings through the
  runtime environment or a secret store.
- Set `DJANGO_DEFAULT_FROM_EMAIL` before enabling email notification delivery.
- Run migrations as a controlled deployment step.
- Serve static and media files through protected infrastructure appropriate for internal data.
- Keep `DEBUG=False` in production.
- Configure the NAS/KeePassXC license secret reference workflow before enabling Phase 4 license
  secret references. See `docs/operations/license-secret-references.md`.
- Run `make production-readiness-check` before deploying a release candidate.
- Use `/health/ready/` for reverse proxy or orchestrator readiness checks.
- Complete the launch checklist in `docs/operations/production-readiness.md`.
- Complete the staging or target dry-run in `docs/operations/staging-dry-run.md`.
- Do not tag `v0.1.0` until `docs/operations/release-gate-signoff.md` records passed external
  gates.

## External operational dependencies

Phase 4 software license secret references require the protected NAS share `OSLK` with
`ITOpsDesk-Licenses.kdbx`, access restricted to `OSLK-admin`, and KeePassXC on authorized
administrator workstations.

The application server does not need NAS credentials and must not mount or parse the `.kdbx` file.
ITOps Desk stores only reference metadata.

## Deployment checklist

1. Confirm the target commit passed CI.
2. Build the Docker image from the target commit.
3. Create a PostgreSQL backup before applying migrations.
4. Apply migrations as a controlled step.
5. Start web, Celery worker and Celery beat.
6. Check `/health/ready/`.
7. Verify static files, login, Service Desk, assets, software, work and reports pages.
8. Keep rollback notes with the deployment record.
9. Record external gate evidence before tagging the release.

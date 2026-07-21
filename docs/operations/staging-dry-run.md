# Staging dry-run

This runbook prepares a target-like staging or isolated dry-run before tagging an MVP production
release. It must be executed from the exact release candidate commit.

## Preconditions

- The target commit passed GitHub Actions CI.
- `docs/operations/mvp-release-candidate.md` repository gates are green.
- A staging or isolated dry-run host has Docker Compose, outbound image access if needed, and
  persistent volumes available.
- A real staging `.env` exists outside git. Start from `.env.staging.example` and replace every
  placeholder with values from the approved secret store.
- For an isolated HTTP-only dry-run, set `DJANGO_SECURE_SSL_REDIRECT=False`. For staging behind
  HTTPS reverse proxy, keep the secure defaults.

## Dry-run steps

1. Confirm the working tree is clean and on the target commit.
2. Build the release candidate image:

   ```bash
   docker compose --env-file .env.staging build web celery-worker celery-beat
   ```

3. Start dependencies:

   ```bash
   docker compose --env-file .env.staging up -d db redis
   ```

4. Create a pre-migration PostgreSQL backup when running against an existing staging database.
5. Apply migrations:

   ```bash
   docker compose --env-file .env.staging run --rm web python manage.py migrate
   ```

6. Start application services:

   ```bash
   docker compose --env-file .env.staging up -d web celery-worker celery-beat
   ```

7. Verify runtime health:

   ```bash
   curl -fsS https://staging-itopsdesk.example.internal/health/
   curl -fsS https://staging-itopsdesk.example.internal/health/ready/
   ```

8. Verify the primary screens with approved test accounts:

   - `/service-desk/tickets/`
   - `/assets/`
   - `/software/`
   - `/work/`
   - `/reports/`

9. Run a restore drill into an isolated database, then run:

   ```bash
   python manage.py migrate --check
   ```

10. Record the result in `docs/operations/release-gate-signoff.md`.

## Rollback drill

- Keep the pre-migration backup identifier with the dry-run evidence.
- Verify that `docker compose down` stops application containers without deleting volumes unless
  the environment is intentionally disposable.
- For staging rollback, restore the pre-migration PostgreSQL backup into an isolated database first
  and only then plan target rollback.

## Local target-like dry-run evidence

On 2026-07-21, a local Docker Compose target-like dry-run was prepared from this runbook pattern
against commit `0892cdc`:

- CI was already green for `0892cdc`.
- Docker Compose built the web image.
- `/health/` returned 200.
- `/health/ready/` returned 200.
- `/reports/` returned 302 for anonymous access.
- A PostgreSQL `pg_dump -Fc` backup restored into an isolated PostgreSQL container.
- The restored database had 29 migration records and `manage.py migrate --check` passed.

This local evidence is not a substitute for the target staging or production reverse-proxy/TLS
gate.

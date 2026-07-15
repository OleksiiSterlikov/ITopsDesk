# Deployment

Initial deployment target: an internal server or virtual machine using Docker Compose.

## Local Compose startup

1. Create `.env` from `.env.example` and replace placeholder values.
2. Run `docker compose up --build`.
3. Open `http://localhost:8000/health/` to verify the application process.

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

## External operational dependencies

Phase 4 software license secret references require the protected NAS share `OSLK` with
`ITOpsDesk-Licenses.kdbx`, access restricted to `OSLK-admin`, and KeePassXC on authorized
administrator workstations.

The application server does not need NAS credentials and must not mount or parse the `.kdbx` file.
ITOps Desk stores only reference metadata.

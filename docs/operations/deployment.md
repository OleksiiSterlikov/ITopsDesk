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

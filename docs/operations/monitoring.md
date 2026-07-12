# Monitoring

Monitoring will be expanded during hardening and production readiness.

## Initial signals

- Django health endpoint at `/health/`.
- Application process logs from Gunicorn and Django.
- Celery worker and beat logs.
- PostgreSQL and Redis container health checks in Docker Compose.

## Future signals

- Request latency and error rate.
- Celery queue depth and failed task count.
- Backup age and restore status.
- Domain metrics for tickets, SLA, assets, licenses and imports.

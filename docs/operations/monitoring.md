# Monitoring

Monitoring starts with simple health checks and must be expanded before production launch.

## Initial signals

- Django liveness endpoint at `/health/`.
- Django readiness endpoint at `/health/ready/` for database and cache dependency checks.
- Application process logs from Gunicorn and Django.
- Celery worker and beat logs.
- Scheduled report delivery state on `ScheduledReport.last_delivery_status` and
  `last_error_message`.
- PostgreSQL and Redis container health checks in Docker Compose.
- CI permission matrix verification through `make permission-matrix-check`.

## Future signals

- Request latency and error rate.
- Celery queue depth and failed task count.
- Backup age and restore status.
- Domain metrics for tickets, SLA, assets, licenses and imports.
- Scheduled report delivery latency and failed-delivery count.

## Alert candidates

- `/health/ready/` returns non-200 for more than one check interval.
- PostgreSQL backup age exceeds the approved retention policy.
- Last restore drill is older than the approved cadence.
- Celery failed task count increases.
- Import preview failure count increases.
- Controlled export volume spikes outside working hours.
- Scheduled report delivery fails or remains overdue past its cadence window.
- Permission matrix verification fails in CI.

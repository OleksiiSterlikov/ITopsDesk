# Backup and restore

Backup and restore procedures will be finalized before production readiness.

## Foundation requirements

- PostgreSQL data must be backed up on a schedule.
- Redis is used for cache and short-lived task coordination; durable business data must remain
  in PostgreSQL.
- Restore tests must be documented before production launch.

## Pending details

- Backup frequency and retention.
- Storage location and encryption.
- Restore test cadence and responsible roles.

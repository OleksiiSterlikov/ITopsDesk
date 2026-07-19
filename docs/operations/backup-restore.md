# Backup and restore

Backup and restore procedures must be verified before production launch. This repository does not
store production backup files; the runbook below defines the required operational evidence.

## Foundation requirements

- PostgreSQL data must be backed up on a schedule.
- Redis is used for cache and short-lived task coordination; durable business data must remain
  in PostgreSQL.
- The NAS-hosted `OSLK/ITOpsDesk-Licenses.kdbx` file must be backed up separately from the
  application stack. See `docs/operations/license-secret-references.md`.
- Restore tests must be documented before production launch.
- `OSLK/ITOpsDesk-Licenses.kdbx` must use hourly/daily/weekly/monthly snapshots and encrypted
  backups as documented in `docs/operations/license-secret-references.md`.

## PostgreSQL backup baseline

- Use `pg_dump` custom format for scheduled logical backups.
- Store backups outside the application container and outside the primary database volume.
- Encrypt backups at rest or store them only on encrypted infrastructure.
- Retain at least daily backups for 30 days, weekly backups for 12 weeks and monthly backups for
  12 months unless an approved local policy supersedes this baseline.
- Record backup completion time and make backup age visible to monitoring.

Example backup command:

```bash
pg_dump --format=custom --file=itopsdesk-$(date +%Y%m%d-%H%M%S).dump "$DATABASE_URL"
```

## Restore drill

Run before production launch and at least quarterly:

1. Restore the latest PostgreSQL backup into an isolated database.
2. Run migrations against the restored database using the release candidate image.
3. Start the application against the restored database.
4. Check `/health/ready/`.
5. Verify critical records exist: users, roles, tickets, assets, software licenses, work orders and
   report export/import metadata.
6. Record the restore duration, operator, source backup identifier and result.
7. Destroy the isolated restored environment after evidence is collected.

## OSLK/KeePassXC restore drill

The NAS-hosted `OSLK/ITOpsDesk-Licenses.kdbx` file is restored separately from the application
database:

1. Restore a copy of `OSLK/ITOpsDesk-Licenses.kdbx` into an isolated protected folder.
2. Open the restored copy with KeePassXC as an approved `OSLK-admin`.
3. Verify several non-production or test entries can be found by the references stored in ITOps
   Desk.
4. Do not export the KeePass database to plaintext.
5. Record the restore/open result and destroy the restored copy when no longer needed.

## Bulk change safety

Before confirmed imports or risky migrations in production:

- create a fresh PostgreSQL backup;
- verify the backup file is readable;
- document rollback steps;
- confirm that license secrets remain only in OSLK/KeePassXC and are not included in application
  exports or backups.

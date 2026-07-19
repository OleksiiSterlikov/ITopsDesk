# Performance baseline

Phase 7 performance work starts with repeatable smoke measurements rather than a new load-testing
dependency.

## MVP targets

Measure on target-like internal infrastructure:

- `/health/ready/` responds in less than 500 ms under normal load.
- Ticket, asset, software, work order and report list pages respond in less than 2 seconds for the
  expected MVP dataset.
- CSV report exports complete in less than 10 seconds for expected MVP report sizes.
- Celery notification tasks do not remain queued for more than 5 minutes during normal work hours.
- PostgreSQL CPU, memory and disk latency stay below the internal operations threshold.

## Manual smoke procedure

1. Seed or restore a representative dataset.
2. Start the production-like Docker Compose stack.
3. Check `/health/ready/`.
4. Time the primary list/detail/report pages with browser devtools or the reverse proxy logs.
5. Export each initial CSV report type.
6. Record response time, row count, operator, date and commit.

## Follow-up automation

Automated performance tests should be added only after representative dataset size and acceptable
thresholds are approved. Preferred first automation:

- query-count tests for high-traffic list/detail views;
- a small management command that emits key row counts and slow report timings;
- load testing from an internal runner against a staging environment.

# Architecture overview

ITOps Desk is a modular Django monolith. The web interface is server-rendered Django with
internal APIs added only where they support documented workflows.

## Current foundation

- `config/` contains project settings, URL routing, ASGI/WSGI entry points and Celery wiring.
- `apps.accounts` contains the custom user model required from the first migration.
- PostgreSQL is the default database for local Docker and production environments.
- Redis is configured for cache and Celery broker/result backend usage.

## Module boundaries

Future bounded apps should keep business use cases in services, complex reads in selectors,
authorization in policies or permissions, and request orchestration in views/API views.

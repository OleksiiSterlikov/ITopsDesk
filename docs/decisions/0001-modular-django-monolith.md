# 0001: Use a modular Django monolith

## Status

Accepted

## Context

ITOps Desk needs an internal information system covering Service Desk, assets, software,
work management, reporting, audit and notifications. The first release should avoid unnecessary
distributed-system complexity.

## Decision

Use a modular Django monolith with bounded Django applications under `apps/`.

## Consequences

- Shared infrastructure lives in `config/` and future small shared primitives may live in
  `apps.common`.
- Business domains remain separated by app boundaries.
- Microservices are out of scope unless a later architecture decision approves them.

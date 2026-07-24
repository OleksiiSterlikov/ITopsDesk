# 0012 Public Service Desk Intake

## Context

ITOps Desk is currently used inside a local internal network. During this stage, users
without accounts must be able to create a Service Desk ticket and later check its status.

The MVP must still be able to move back to registered-user-only intake without rewriting
Service Desk workflows.

## Approach

- Add `SERVICE_DESK_PUBLIC_INTAKE_ENABLED` as an environment-controlled feature flag.
- Keep the default enabled for local development and disabled by default in production settings.
- Keep authenticated Service Desk behavior unchanged.
- Add a separate public ticket form with a small field surface: requester name, contact, title,
  description, category, priority and optional image.
- Store public ticket lookup credentials as a hashed access code, never as plain text.
- Let public users check only a single ticket by ticket number plus access code.
- Do not expose ticket lists, attachments, internal comments or staff workflows to anonymous users.

## Acceptance Criteria

- Anonymous users can create a ticket when public intake is enabled.
- Anonymous users receive a ticket number and one-time-visible access code.
- Anonymous users can check ticket status only with the correct number and access code.
- Anonymous ticket intake and lookup redirect to login when the feature flag is disabled.
- Existing authenticated ticket workflows continue to pass.
- Tests cover the enabled and disabled public-intake paths.

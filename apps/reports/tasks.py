"""Celery tasks for reporting workflows."""

from __future__ import annotations

from celery import shared_task

from apps.reports.services import deliver_due_scheduled_reports


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def deliver_due_scheduled_reports_task(self: object) -> int:
    """Deliver active scheduled reports whose next run is due."""
    return deliver_due_scheduled_reports()

"""Admin registration for notifications."""

from __future__ import annotations

from django.contrib import admin

from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = (
        "created_at",
        "recipient",
        "channel",
        "notification_type",
        "status",
        "subject",
    )
    list_filter = ("channel", "notification_type", "status")
    readonly_fields = (
        "id",
        "recipient",
        "channel",
        "notification_type",
        "subject",
        "body",
        "object_type",
        "object_id",
        "status",
        "error_message",
        "created_at",
        "sent_at",
        "read_at",
    )
    search_fields = ("recipient__username", "subject", "object_type", "object_id")

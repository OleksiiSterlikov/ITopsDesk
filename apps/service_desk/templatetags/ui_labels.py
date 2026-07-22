"""Template filters for localized UI labels."""

from __future__ import annotations

from django import template

from apps.ui_labels import display_label

register = template.Library()


@register.filter(name="ui_label")
def ui_label(value: object) -> str:
    """Render a known stable display value as a Ukrainian UI label."""
    return display_label(value)

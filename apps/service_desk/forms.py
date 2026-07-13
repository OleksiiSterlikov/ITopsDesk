"""Forms for server-rendered Service Desk workflows."""

from __future__ import annotations

from typing import Any, cast

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.locations.models import Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import (
    Ticket,
    TicketCategory,
    TicketPriority,
    TicketQueue,
)
from apps.service_desk.services import ALLOWED_STATUS_TRANSITIONS


class TicketCreateForm(forms.Form):
    """Validate ticket creation input before delegating to services."""

    title = forms.CharField(label=_("Тема"), max_length=255)
    description = forms.CharField(label=_("Опис"), widget=forms.Textarea)
    affected_user = forms.ModelChoiceField(
        label=_("Користувач, якого стосується"),
        queryset=User.objects.none(),
        required=False,
    )
    category = forms.ModelChoiceField(
        label=_("Категорія"),
        queryset=TicketCategory.objects.none(),
    )
    priority = forms.ModelChoiceField(
        label=_("Пріоритет"),
        queryset=TicketPriority.objects.none(),
    )
    queue = forms.ModelChoiceField(
        label=_("Черга"),
        queryset=TicketQueue.objects.none(),
        required=False,
    )
    organization_unit = forms.ModelChoiceField(
        label=_("Підрозділ"),
        queryset=OrganizationUnit.objects.none(),
        required=False,
    )
    location_room = forms.ModelChoiceField(
        label=_("Кімната"),
        queryset=Room.objects.none(),
        required=False,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["affected_user"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["category"]
        ).queryset = TicketCategory.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["priority"]
        ).queryset = TicketPriority.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["queue"]
        ).queryset = TicketQueue.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["organization_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["location_room"]
        ).queryset = Room.objects.filter(is_active=True)


class TicketAssignmentForm(forms.Form):
    """Validate ticket assignment input."""

    assigned_to = forms.ModelChoiceField(
        label=_("Виконавець"),
        queryset=User.objects.none(),
        required=False,
    )
    assigned_team = forms.ModelChoiceField(
        label=_("Команда"),
        queryset=Team.objects.none(),
        required=False,
    )
    queue = forms.ModelChoiceField(
        label=_("Черга"),
        queryset=TicketQueue.objects.none(),
        required=False,
    )
    reason = forms.CharField(
        label=_("Причина"),
        widget=forms.Textarea,
        required=False,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["assigned_to"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["assigned_team"]
        ).queryset = Team.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["queue"]
        ).queryset = TicketQueue.objects.filter(is_active=True)

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if not (
            cleaned_data.get("assigned_to")
            or cleaned_data.get("assigned_team")
            or cleaned_data.get("queue")
        ):
            raise forms.ValidationError(_("Оберіть виконавця, команду або чергу."))
        return cleaned_data


class TicketCommentForm(forms.Form):
    """Validate ticket comment input."""

    body = forms.CharField(label=_("Коментар"), widget=forms.Textarea)
    is_internal = forms.BooleanField(label=_("Внутрішній коментар"), required=False)

    def __init__(
        self,
        *args: Any,
        allow_internal: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        if not allow_internal:
            self.fields["is_internal"].widget = forms.HiddenInput()
            self.fields["is_internal"].initial = False

    def clean_is_internal(self) -> bool:
        value = bool(self.cleaned_data["is_internal"])
        if isinstance(self.fields["is_internal"].widget, forms.HiddenInput):
            return False
        return value


class TicketStatusChangeForm(forms.Form):
    """Validate a service-layer ticket status transition request."""

    new_status_code = forms.ChoiceField(label=_("Новий статус"), choices=[])
    reason = forms.CharField(label=_("Причина"), widget=forms.Textarea)

    def __init__(self, *args: Any, ticket: Ticket, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        allowed_codes = sorted(
            ALLOWED_STATUS_TRANSITIONS.get(ticket.status.code, set())
        )
        cast(forms.ChoiceField, self.fields["new_status_code"]).choices = [
            (code, code.replace("_", " ")) for code in allowed_codes
        ]


class TicketAttachmentForm(forms.Form):
    """Validate protected attachment upload input."""

    file = forms.FileField(label=_("Файл"))

    @property
    def uploaded_file(self) -> UploadedFile:
        return cast(UploadedFile, self.cleaned_data["file"])

"""Forms for server-rendered Service Desk workflows."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.locations.models import Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import (
    MAX_ATTACHMENT_SIZE_BYTES,
    Ticket,
    TicketCategory,
    TicketPriority,
    TicketQueue,
)
from apps.service_desk.services import ALLOWED_STATUS_TRANSITIONS
from apps.ui_labels import display_label

DESCRIPTION_IMAGE_EXTENSIONS = ["jpeg", "jpg", "png"]
DESCRIPTION_IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png"}


def validate_description_image(
    uploaded_file: UploadedFile | None,
) -> UploadedFile | None:
    """Validate an optional image that supports the ticket description."""
    if uploaded_file is None:
        return None
    file_name = uploaded_file.name or ""
    extension = Path(file_name).suffix.lower().lstrip(".")
    if extension not in DESCRIPTION_IMAGE_EXTENSIONS:
        raise ValidationError(_("Підтримуються лише PNG або JPG зображення."))
    content_type = getattr(uploaded_file, "content_type", "")
    if content_type and content_type not in DESCRIPTION_IMAGE_CONTENT_TYPES:
        raise ValidationError(_("Файл має бути PNG або JPG зображенням."))
    file_size = uploaded_file.size or 0
    if file_size > MAX_ATTACHMENT_SIZE_BYTES:
        raise ValidationError(_("Зображення перевищує ліміт 10 МБ."))
    return uploaded_file


class TicketCreateForm(forms.Form):
    """Validate ticket creation input before delegating to services."""

    title = forms.CharField(label=_("Тема"), max_length=255)
    description = forms.CharField(label=_("Опис"), widget=forms.Textarea)
    description_image = forms.FileField(
        label=_("Зображення до опису"),
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg"}),
        help_text=_("PNG або JPG до 10 МБ. Можна додати скріншот або фото."),
    )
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

    def clean_description_image(self) -> UploadedFile | None:
        uploaded_file = cast(
            UploadedFile | None,
            self.cleaned_data.get("description_image"),
        )
        return validate_description_image(uploaded_file)


class PublicTicketCreateForm(forms.Form):
    """Validate a public ticket without exposing internal user directories."""

    requester_name = forms.CharField(label=_("Ваше ім'я"), max_length=255)
    requester_contact = forms.CharField(
        label=_("Контакт для зворотного зв'язку"),
        max_length=255,
        help_text=_("Наприклад: email, телефон, кабінет або внутрішній номер."),
    )
    title = forms.CharField(label=_("Тема"), max_length=255)
    description = forms.CharField(label=_("Опис"), widget=forms.Textarea)
    description_image = forms.FileField(
        label=_("Зображення до опису"),
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg"}),
        help_text=_("PNG або JPG до 10 МБ. Можна додати скріншот або фото."),
    )
    category = forms.ModelChoiceField(
        label=_("Категорія"),
        queryset=TicketCategory.objects.none(),
    )
    priority = forms.ModelChoiceField(
        label=_("Пріоритет"),
        queryset=TicketPriority.objects.none(),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["category"]
        ).queryset = TicketCategory.objects.filter(is_active=True)
        priority_queryset = TicketPriority.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["priority"]
        ).queryset = priority_queryset
        self.fields["priority"].initial = priority_queryset.filter(
            code="NORMAL"
        ).first()

    def clean_requester_name(self) -> str:
        return cast(str, self.cleaned_data["requester_name"]).strip()

    def clean_requester_contact(self) -> str:
        return cast(str, self.cleaned_data["requester_contact"]).strip()

    def clean_description_image(self) -> UploadedFile | None:
        uploaded_file = cast(
            UploadedFile | None,
            self.cleaned_data.get("description_image"),
        )
        return validate_description_image(uploaded_file)


class PublicTicketLookupForm(forms.Form):
    """Validate a public ticket status lookup request."""

    ticket_number = forms.CharField(label=_("Номер заявки"), max_length=32)
    access_code = forms.CharField(label=_("Код доступу"), max_length=32)

    def clean_ticket_number(self) -> str:
        return cast(str, self.cleaned_data["ticket_number"]).strip().upper()

    def clean_access_code(self) -> str:
        return cast(str, self.cleaned_data["access_code"]).strip().upper()


class PublicTicketResolutionActionForm(PublicTicketLookupForm):
    """Validate a public requester close/reopen action."""

    action = forms.ChoiceField(
        choices=[("close", _("Закрити")), ("reopen", _("Повернути в роботу"))],
        widget=forms.HiddenInput,
    )
    reason = forms.CharField(
        label=_("Причина"),
        widget=forms.Textarea,
        required=False,
    )

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if (
            cleaned_data.get("action") == "reopen"
            and not str(cleaned_data.get("reason") or "").strip()
        ):
            raise forms.ValidationError(_("Вкажіть причину повторного відкриття."))
        return cleaned_data


class RequesterTicketResolutionActionForm(forms.Form):
    """Validate an authenticated requester close/reopen action."""

    reason = forms.CharField(
        label=_("Причина"),
        widget=forms.Textarea(attrs={"rows": 3}),
        required=False,
    )

    def __init__(self, *args: Any, require_reason: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["reason"].required = require_reason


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
            (code, display_label(code)) for code in allowed_codes
        ]


class TicketAttachmentForm(forms.Form):
    """Validate protected attachment upload input."""

    file = forms.FileField(label=_("Файл"))

    @property
    def uploaded_file(self) -> UploadedFile:
        return cast(UploadedFile, self.cleaned_data["file"])

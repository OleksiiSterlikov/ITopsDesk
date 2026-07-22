"""Forms for server-rendered work management workflows."""

from __future__ import annotations

from typing import Any, cast

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket
from apps.ui_labels import localized_choices
from apps.work_management.models import WorkOrderPriority, WorkType


class WorkOrderForm(forms.Form):
    """Validate work order creation input."""

    title = forms.CharField(label=_("Назва"), max_length=255)
    work_type = forms.ModelChoiceField(
        label=_("Тип роботи"),
        queryset=WorkType.objects.none(),
    )
    description = forms.CharField(
        label=_("Опис"),
        widget=forms.Textarea,
        required=False,
    )
    priority = forms.ChoiceField(
        label=_("Пріоритет"),
        choices=localized_choices(WorkOrderPriority.choices),
    )
    ticket = forms.ModelChoiceField(
        label=_("Заявка"),
        queryset=Ticket.objects.none(),
        required=False,
    )
    organization_unit = forms.ModelChoiceField(
        label=_("Підрозділ"),
        queryset=OrganizationUnit.objects.none(),
        required=False,
    )
    target_room = forms.ModelChoiceField(
        label=_("Кімната"),
        queryset=Room.objects.none(),
        required=False,
    )
    target_rack = forms.ModelChoiceField(
        label=_("Стійка"),
        queryset=Rack.objects.none(),
        required=False,
    )
    related_assets = forms.ModelMultipleChoiceField(
        label=_("Активи"),
        queryset=Asset.objects.none(),
        required=False,
    )
    due_at = forms.DateTimeField(label=_("Виконати до"), required=False)

    def __init__(self, *args: Any, ticket_queryset: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["work_type"]
        ).queryset = WorkType.objects.filter(is_active=True)
        cast(forms.ModelChoiceField, self.fields["ticket"]).queryset = ticket_queryset
        cast(
            forms.ModelChoiceField, self.fields["organization_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_rack"]
        ).queryset = Rack.objects.filter(is_active=True)
        cast(
            forms.ModelMultipleChoiceField, self.fields["related_assets"]
        ).queryset = Asset.objects.select_related("category", "manufacturer")

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        room = cleaned_data.get("target_room")
        rack = cleaned_data.get("target_rack")
        if room is not None and rack is not None and rack.room_id != room.pk:
            raise forms.ValidationError(_("Стійка має належати вибраній кімнаті."))
        return cleaned_data


class WorkOrderAssignmentForm(forms.Form):
    """Validate work order assignment input."""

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

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if not cleaned_data.get("assigned_to") and not cleaned_data.get(
            "assigned_team"
        ):
            raise forms.ValidationError(_("Оберіть виконавця або команду."))
        return cleaned_data


class WorkLogForm(forms.Form):
    """Validate completed work log input."""

    work_date = forms.DateField(label=_("Дата роботи"), required=False)
    duration_minutes = forms.IntegerField(label=_("Тривалість, хв"), min_value=1)
    performed_action = forms.CharField(label=_("Виконана дія"), widget=forms.Textarea)
    result = forms.CharField(label=_("Результат"), widget=forms.Textarea)
    related_assets = forms.ModelMultipleChoiceField(
        label=_("Активи"),
        queryset=Asset.objects.none(),
        required=False,
    )
    location_room = forms.ModelChoiceField(
        label=_("Кімната"),
        queryset=Room.objects.none(),
        required=False,
    )
    location_rack = forms.ModelChoiceField(
        label=_("Стійка"),
        queryset=Rack.objects.none(),
        required=False,
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelMultipleChoiceField, self.fields["related_assets"]
        ).queryset = Asset.objects.select_related("category", "manufacturer")
        cast(
            forms.ModelChoiceField, self.fields["location_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["location_rack"]
        ).queryset = Rack.objects.filter(is_active=True)


class WorkOrderCompleteForm(forms.Form):
    """Validate work order completion input."""

    completion_summary = forms.CharField(label=_("Підсумок"), widget=forms.Textarea)

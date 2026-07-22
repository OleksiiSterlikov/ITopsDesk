"""Forms for server-rendered asset workflows."""

from __future__ import annotations

from typing import Any, cast

from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.assets.models import (
    AssetCategory,
    AssetCondition,
    AssetLifecycleStatus,
    AssetModel,
    AssetTicketLink,
    Manufacturer,
)
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket
from apps.ui_labels import localized_choices


class AssetCreateForm(forms.Form):
    """Validate asset creation input before delegating to services."""

    inventory_number = forms.CharField(
        label=_("Інвентарний номер"),
        max_length=100,
        required=False,
    )
    serial_number = forms.CharField(
        label=_("Серійний номер"),
        max_length=120,
        required=False,
    )
    category = forms.ModelChoiceField(
        label=_("Категорія"),
        queryset=AssetCategory.objects.none(),
    )
    manufacturer = forms.ModelChoiceField(
        label=_("Виробник"),
        queryset=Manufacturer.objects.none(),
    )
    model = forms.ModelChoiceField(
        label=_("Модель"),
        queryset=AssetModel.objects.none(),
        required=False,
    )
    lifecycle_status = forms.ChoiceField(
        label=_("Статус"),
        choices=localized_choices(AssetLifecycleStatus.choices),
        initial=AssetLifecycleStatus.DRAFT,
    )
    condition = forms.ChoiceField(
        label=_("Стан"),
        choices=localized_choices(AssetCondition.choices),
        initial=AssetCondition.UNKNOWN,
    )
    current_location_room = forms.ModelChoiceField(
        label=_("Кімната"),
        queryset=Room.objects.none(),
        required=False,
    )
    current_location_rack = forms.ModelChoiceField(
        label=_("Стійка"),
        queryset=Rack.objects.none(),
        required=False,
    )
    responsible_person = forms.ModelChoiceField(
        label=_("Відповідальна особа"),
        queryset=User.objects.none(),
        required=False,
    )
    responsible_unit = forms.ModelChoiceField(
        label=_("Відповідальний підрозділ"),
        queryset=OrganizationUnit.objects.none(),
        required=False,
    )
    assigned_user = forms.ModelChoiceField(
        label=_("Закріплено за користувачем"),
        queryset=User.objects.none(),
        required=False,
    )
    acquisition_date = forms.DateField(label=_("Дата придбання"), required=False)
    commissioning_date = forms.DateField(label=_("Дата введення"), required=False)
    warranty_end_date = forms.DateField(label=_("Гарантія до"), required=False)
    purchase_cost = forms.DecimalField(
        label=_("Вартість"),
        max_digits=12,
        decimal_places=2,
        required=False,
    )
    hostname = forms.CharField(label=_("Hostname"), max_length=255, required=False)
    mac_address = forms.CharField(label=_("MAC-адреса"), max_length=64, required=False)
    ip_address = forms.GenericIPAddressField(label=_("IP-адреса"), required=False)
    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["category"]
        ).queryset = AssetCategory.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["manufacturer"]
        ).queryset = Manufacturer.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["model"]
        ).queryset = AssetModel.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["current_location_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["current_location_rack"]
        ).queryset = Rack.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["responsible_person"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["responsible_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["assigned_user"]
        ).queryset = User.objects.filter(is_active=True)


class AssetAssignmentForm(forms.Form):
    """Validate asset assignment input."""

    assigned_user = forms.ModelChoiceField(
        label=_("Закріплено за користувачем"),
        queryset=User.objects.none(),
        required=False,
    )
    responsible_person = forms.ModelChoiceField(
        label=_("Відповідальна особа"),
        queryset=User.objects.none(),
        required=False,
    )
    responsible_unit = forms.ModelChoiceField(
        label=_("Відповідальний підрозділ"),
        queryset=OrganizationUnit.objects.none(),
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
    reason = forms.CharField(label=_("Причина"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["assigned_user"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["responsible_person"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["responsible_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["location_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["location_rack"]
        ).queryset = Rack.objects.filter(is_active=True)

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if not any(
            [
                cleaned_data.get("assigned_user"),
                cleaned_data.get("responsible_person"),
                cleaned_data.get("responsible_unit"),
                cleaned_data.get("location_room"),
                cleaned_data.get("location_rack"),
            ]
        ):
            raise forms.ValidationError(_("Оберіть хоча б одну ціль призначення."))
        return cleaned_data


class AssetMoveForm(forms.Form):
    """Validate asset movement input."""

    to_location_room = forms.ModelChoiceField(
        label=_("Нова кімната"),
        queryset=Room.objects.none(),
        required=False,
    )
    to_location_rack = forms.ModelChoiceField(
        label=_("Нова стійка"),
        queryset=Rack.objects.none(),
        required=False,
    )
    reason = forms.CharField(label=_("Причина"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["to_location_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["to_location_rack"]
        ).queryset = Rack.objects.filter(is_active=True)

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if not cleaned_data.get("to_location_room") and not cleaned_data.get(
            "to_location_rack"
        ):
            raise forms.ValidationError(_("Оберіть кімнату або стійку."))
        return cleaned_data


class AssetStatusChangeForm(forms.Form):
    """Validate asset lifecycle status changes."""

    new_status = forms.ChoiceField(
        label=_("Новий статус"),
        choices=localized_choices(AssetLifecycleStatus.choices),
    )
    reason = forms.CharField(label=_("Причина"), widget=forms.Textarea)


class AssetAttachmentForm(forms.Form):
    """Validate protected attachment upload input."""

    file = forms.FileField(label=_("Файл"))

    @property
    def uploaded_file(self) -> UploadedFile:
        return cast(UploadedFile, self.cleaned_data["file"])


class AssetTicketLinkForm(forms.Form):
    """Validate linking an asset to a Service Desk ticket."""

    ticket = forms.ModelChoiceField(label=_("Заявка"), queryset=Ticket.objects.none())
    link_type = forms.ChoiceField(
        label=_("Тип зв'язку"),
        choices=localized_choices(AssetTicketLink.LinkType.choices),
        initial=AssetTicketLink.LinkType.AFFECTS,
    )

    def __init__(self, *args: Any, ticket_queryset: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(forms.ModelChoiceField, self.fields["ticket"]).queryset = ticket_queryset

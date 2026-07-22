"""Forms for server-rendered software asset workflows."""

from __future__ import annotations

from typing import Any, cast

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket
from apps.software_assets.models import (
    InstallationLifecycleState,
    InstallationSource,
    InstallationType,
    SecretProvider,
    SoftwareApprovalState,
    SoftwareEdition,
    SoftwareLicenseStatus,
    SoftwareLicenseType,
    SoftwareLicensingModel,
    SoftwareProduct,
    SoftwareSupportStatus,
    SoftwareTicketLink,
    SoftwareVendor,
    SoftwareVersion,
)
from apps.ui_labels import localized_choices


class SoftwareProductForm(forms.Form):
    """Validate software product creation input."""

    vendor = forms.ModelChoiceField(
        label=_("Виробник"),
        queryset=SoftwareVendor.objects.none(),
    )
    name = forms.CharField(label=_("Назва"), max_length=255)
    category = forms.CharField(label=_("Категорія"), max_length=100, required=False)
    purpose = forms.CharField(
        label=_("Призначення"), widget=forms.Textarea, required=False
    )
    licensing_model = forms.ChoiceField(
        label=_("Модель ліцензування"),
        choices=localized_choices(SoftwareLicensingModel.choices),
    )
    approval_state = forms.ChoiceField(
        label=_("Стан погодження"),
        choices=localized_choices(SoftwareApprovalState.choices),
    )
    support_status = forms.ChoiceField(
        label=_("Підтримка"),
        choices=localized_choices(SoftwareSupportStatus.choices),
    )
    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["vendor"]
        ).queryset = SoftwareVendor.objects.filter(is_active=True)


class SoftwareLicenseForm(forms.Form):
    """Validate software license input."""

    license_identifier = forms.CharField(label=_("Ідентифікатор"), max_length=120)
    edition = forms.ModelChoiceField(
        label=_("Редакція"),
        queryset=SoftwareEdition.objects.none(),
        required=False,
    )
    license_type = forms.ChoiceField(
        label=_("Тип ліцензії"),
        choices=localized_choices(SoftwareLicenseType.choices),
    )
    status = forms.ChoiceField(
        label=_("Статус"),
        choices=localized_choices(SoftwareLicenseStatus.choices),
    )
    valid_from = forms.DateField(label=_("Дійсна з"), required=False)
    valid_until = forms.DateField(label=_("Дійсна до"), required=False)
    support_end_date = forms.DateField(label=_("Підтримка до"), required=False)
    supplier = forms.CharField(label=_("Постачальник"), max_length=255, required=False)
    contract_reference = forms.CharField(
        label=_("Контракт"),
        max_length=255,
        required=False,
    )
    cost = forms.DecimalField(
        label=_("Вартість"),
        max_digits=12,
        decimal_places=2,
        required=False,
    )
    responsible_unit = forms.ModelChoiceField(
        label=_("Відповідальний підрозділ"),
        queryset=OrganizationUnit.objects.none(),
        required=False,
    )
    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, product: SoftwareProduct, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["edition"]
        ).queryset = product.editions.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["responsible_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)


class LicenseEntitlementForm(forms.Form):
    """Validate license entitlement input."""

    quantity = forms.IntegerField(label=_("Кількість"), min_value=1)
    valid_from = forms.DateField(label=_("Дійсна з"), required=False)
    valid_until = forms.DateField(label=_("Дійсна до"), required=False)
    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)


class LicenseSecretReferenceForm(forms.Form):
    """Validate license secret reference metadata."""

    provider = forms.ChoiceField(
        label=_("Провайдер"),
        choices=localized_choices(SecretProvider.choices),
    )
    provider_name = forms.CharField(
        label=_("Назва провайдера"),
        max_length=120,
        initial="KeePassXC",
    )
    external_identifier = forms.CharField(label=_("Посилання"), max_length=500)
    masked_value = forms.CharField(label=_("Маска"), max_length=120, required=False)
    responsible_unit = forms.ModelChoiceField(
        label=_("Відповідальний підрозділ"),
        queryset=OrganizationUnit.objects.none(),
        required=False,
    )
    owner_contact = forms.CharField(
        label=_("Власник/контакт"),
        max_length=255,
        required=False,
    )
    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["responsible_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)


class SoftwareInstallationForm(forms.Form):
    """Validate software installation input."""

    version = forms.ModelChoiceField(
        label=_("Версія"),
        queryset=SoftwareVersion.objects.none(),
        required=False,
    )
    target_asset = forms.ModelChoiceField(
        label=_("Актив"),
        queryset=Asset.objects.none(),
        required=False,
    )
    target_user = forms.ModelChoiceField(
        label=_("Користувач"),
        queryset=User.objects.none(),
        required=False,
    )
    target_unit = forms.ModelChoiceField(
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
    installation_type = forms.ChoiceField(
        label=_("Тип інсталяції"),
        choices=localized_choices(InstallationType.choices),
    )
    source = forms.ChoiceField(
        label=_("Джерело"),
        choices=localized_choices(InstallationSource.choices),
    )
    lifecycle_state = forms.ChoiceField(
        label=_("Стан"),
        choices=localized_choices(InstallationLifecycleState.choices),
    )
    installed_at = forms.DateField(label=_("Дата інсталяції"), required=False)
    confidence = forms.IntegerField(label=_("Довіра"), min_value=0, max_value=100)
    verification_notes = forms.CharField(
        label=_("Нотатки перевірки"),
        widget=forms.Textarea,
        required=False,
    )

    def __init__(self, *args: Any, product: SoftwareProduct, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(
            forms.ModelChoiceField, self.fields["version"]
        ).queryset = product.versions.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_asset"]
        ).queryset = Asset.objects.select_related("category", "manufacturer")
        cast(
            forms.ModelChoiceField, self.fields["target_user"]
        ).queryset = User.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_unit"]
        ).queryset = OrganizationUnit.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_room"]
        ).queryset = Room.objects.filter(is_active=True)
        cast(
            forms.ModelChoiceField, self.fields["target_rack"]
        ).queryset = Rack.objects.filter(is_active=True)

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean() or {}
        if not any(
            [
                cleaned_data.get("target_asset"),
                cleaned_data.get("target_user"),
                cleaned_data.get("target_unit"),
                cleaned_data.get("target_room"),
                cleaned_data.get("target_rack"),
            ]
        ):
            raise forms.ValidationError(_("Оберіть ціль інсталяції."))
        return cleaned_data


class InstallationVerifyForm(forms.Form):
    """Validate software installation verification input."""

    notes = forms.CharField(label=_("Нотатки"), widget=forms.Textarea, required=False)


class InstallationRemoveForm(forms.Form):
    """Validate software installation removal input."""

    reason = forms.CharField(label=_("Причина"), widget=forms.Textarea)


class SoftwareTicketLinkForm(forms.Form):
    """Validate product-to-ticket linking input."""

    ticket = forms.ModelChoiceField(label=_("Заявка"), queryset=Ticket.objects.none())
    link_type = forms.ChoiceField(
        label=_("Тип зв'язку"),
        choices=localized_choices(SoftwareTicketLink.LinkType.choices),
        initial=SoftwareTicketLink.LinkType.AFFECTS,
    )

    def __init__(self, *args: Any, ticket_queryset: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        cast(forms.ModelChoiceField, self.fields["ticket"]).queryset = ticket_queryset

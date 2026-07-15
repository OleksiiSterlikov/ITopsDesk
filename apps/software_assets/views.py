"""Server-rendered software asset management views."""

from __future__ import annotations

from typing import cast
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket
from apps.service_desk.policies import can_view_ticket
from apps.service_desk.selectors import tickets_visible_to_user
from apps.software_assets.forms import (
    InstallationRemoveForm,
    InstallationVerifyForm,
    LicenseEntitlementForm,
    LicenseSecretReferenceForm,
    SoftwareInstallationForm,
    SoftwareLicenseForm,
    SoftwareProductForm,
    SoftwareTicketLinkForm,
)
from apps.software_assets.models import (
    LicenseSecretReference,
    SecretProvider,
    SoftwareEdition,
    SoftwareProduct,
    SoftwareVendor,
    SoftwareVersion,
)
from apps.software_assets.policies import (
    can_manage_installation,
    can_manage_software_catalog,
    can_manage_software_license,
)
from apps.software_assets.selectors import (
    installation_base_queryset,
    installations_visible_to_user,
    license_compliance_rows,
    licenses_visible_to_user,
    products_visible_to_user,
)
from apps.software_assets.services import (
    create_license_entitlement,
    create_license_secret_reference,
    create_software_license,
    create_software_product,
    link_software_to_ticket,
    register_installation,
    remove_installation,
    verify_installation,
)


def _request_user(request: HttpRequest) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


@login_required
def product_list(request: HttpRequest) -> HttpResponse:
    """Show software products visible to the current user."""
    user = _request_user(request)
    products = products_visible_to_user(user)
    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(vendor__name__icontains=query)
            | Q(category__icontains=query)
        )

    context = {
        "products": products[:100],
        "query": query,
        "can_create": can_manage_software_catalog(user),
    }
    return render(request, "software_assets/product_list.html", context)


@login_required
def product_create(request: HttpRequest) -> HttpResponse:
    """Create a software product through the service layer."""
    user = _request_user(request)
    if not can_manage_software_catalog(user):
        raise PermissionDenied

    form = SoftwareProductForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        product = create_software_product(
            actor=user,
            vendor=cast(SoftwareVendor, form.cleaned_data["vendor"]),
            name=cast(str, form.cleaned_data["name"]),
            category=cast(str, form.cleaned_data["category"]),
            purpose=cast(str, form.cleaned_data["purpose"]),
            licensing_model=cast(str, form.cleaned_data["licensing_model"]),
            approval_state=cast(str, form.cleaned_data["approval_state"]),
            support_status=cast(str, form.cleaned_data["support_status"]),
            notes=cast(str, form.cleaned_data["notes"]),
            reason=_("Software product created."),
        )
        messages.success(request, _("Продукт ПЗ створено."))
        return redirect("software_assets:product_detail", product_id=product.pk)

    return render(request, "software_assets/product_form.html", {"form": form})


@login_required
def product_detail(request: HttpRequest, product_id: UUID) -> HttpResponse:
    """Show product detail with related license and installation workflows."""
    user = _request_user(request)
    product = get_object_or_404(products_visible_to_user(user), pk=product_id)
    return _render_product_detail(request, product)


@login_required
@require_POST
def license_create(request: HttpRequest, product_id: UUID) -> HttpResponse:
    """Create a software license for a product."""
    user = _request_user(request)
    product = get_object_or_404(products_visible_to_user(user), pk=product_id)
    form = SoftwareLicenseForm(request.POST, product=product)
    if form.is_valid():
        responsible_unit = cast(
            OrganizationUnit | None,
            form.cleaned_data["responsible_unit"],
        )
        if not can_manage_software_license(user, organization_unit=responsible_unit):
            raise PermissionDenied
        license_record = create_software_license(
            actor=user,
            product=product,
            license_identifier=cast(str, form.cleaned_data["license_identifier"]),
            edition=cast(SoftwareEdition | None, form.cleaned_data["edition"]),
            license_type=cast(str, form.cleaned_data["license_type"]),
            status=cast(str, form.cleaned_data["status"]),
            valid_from=form.cleaned_data["valid_from"],
            valid_until=form.cleaned_data["valid_until"],
            support_end_date=form.cleaned_data["support_end_date"],
            supplier=cast(str, form.cleaned_data["supplier"]),
            contract_reference=cast(str, form.cleaned_data["contract_reference"]),
            cost=form.cleaned_data["cost"],
            responsible_unit=responsible_unit,
            notes=cast(str, form.cleaned_data["notes"]),
            reason=_("Software license created."),
        )
        messages.success(request, _("Ліцензію створено."))
        return redirect(
            "software_assets:product_detail", product_id=license_record.product_id
        )

    return _render_product_detail(request, product, license_form=form)


@login_required
@require_POST
def entitlement_create(request: HttpRequest, license_id: UUID) -> HttpResponse:
    """Create a license entitlement."""
    user = _request_user(request)
    license_record = get_object_or_404(licenses_visible_to_user(user), pk=license_id)
    if not can_manage_software_license(user, license_record):
        raise PermissionDenied
    form = LicenseEntitlementForm(request.POST)
    if form.is_valid():
        create_license_entitlement(
            actor=user,
            license_record=license_record,
            quantity=cast(int, form.cleaned_data["quantity"]),
            valid_from=form.cleaned_data["valid_from"],
            valid_until=form.cleaned_data["valid_until"],
            notes=cast(str, form.cleaned_data["notes"]),
        )
        messages.success(request, _("Право на ліцензію додано."))
    return redirect(
        "software_assets:product_detail", product_id=license_record.product_id
    )


@login_required
@require_POST
def secret_reference_create(request: HttpRequest, license_id: UUID) -> HttpResponse:
    """Create or replace a license secret reference."""
    user = _request_user(request)
    license_record = get_object_or_404(licenses_visible_to_user(user), pk=license_id)
    if not can_manage_software_license(user, license_record):
        raise PermissionDenied
    form = LicenseSecretReferenceForm(request.POST)
    if form.is_valid():
        existing = LicenseSecretReference.objects.filter(license=license_record).first()
        if existing is not None:
            existing.delete()
        create_license_secret_reference(
            actor=user,
            license_record=license_record,
            provider=cast(str, form.cleaned_data["provider"]),
            provider_name=cast(str, form.cleaned_data["provider_name"]),
            external_identifier=cast(str, form.cleaned_data["external_identifier"]),
            masked_value=cast(str, form.cleaned_data["masked_value"]),
            responsible_unit=cast(
                OrganizationUnit | None,
                form.cleaned_data["responsible_unit"],
            ),
            owner_contact=cast(str, form.cleaned_data["owner_contact"]),
            notes=cast(str, form.cleaned_data["notes"]),
        )
        messages.success(request, _("Посилання на секрет ліцензії збережено."))
    return redirect(
        "software_assets:product_detail", product_id=license_record.product_id
    )


@login_required
@require_POST
def installation_create(request: HttpRequest, product_id: UUID) -> HttpResponse:
    """Register a software installation."""
    user = _request_user(request)
    product = get_object_or_404(products_visible_to_user(user), pk=product_id)
    form = SoftwareInstallationForm(request.POST, product=product)
    if form.is_valid():
        target_unit = cast(OrganizationUnit | None, form.cleaned_data["target_unit"])
        if not can_manage_installation(user, organization_unit=target_unit):
            raise PermissionDenied
        register_installation(
            actor=user,
            product=product,
            version=cast(SoftwareVersion | None, form.cleaned_data["version"]),
            target_asset=cast(Asset | None, form.cleaned_data["target_asset"]),
            target_user=cast(User | None, form.cleaned_data["target_user"]),
            target_unit=target_unit,
            target_room=cast(Room | None, form.cleaned_data["target_room"]),
            target_rack=cast(Rack | None, form.cleaned_data["target_rack"]),
            installation_type=cast(str, form.cleaned_data["installation_type"]),
            source=cast(str, form.cleaned_data["source"]),
            lifecycle_state=cast(str, form.cleaned_data["lifecycle_state"]),
            installed_at=form.cleaned_data["installed_at"],
            confidence=cast(int, form.cleaned_data["confidence"]),
            verification_notes=cast(str, form.cleaned_data["verification_notes"]),
            reason=_("Software installation registered."),
        )
        messages.success(request, _("Інсталяцію зареєстровано."))
        return redirect("software_assets:product_detail", product_id=product.pk)

    return _render_product_detail(request, product, installation_form=form)


@login_required
@require_POST
def installation_verify(request: HttpRequest, installation_id: UUID) -> HttpResponse:
    """Verify a software installation."""
    user = _request_user(request)
    installation = get_object_or_404(installation_base_queryset(), pk=installation_id)
    if not can_manage_installation(user, installation):
        raise PermissionDenied
    form = InstallationVerifyForm(request.POST)
    if form.is_valid():
        verify_installation(
            actor=user,
            installation=installation,
            notes=cast(str, form.cleaned_data["notes"]),
        )
        messages.success(request, _("Інсталяцію перевірено."))
    return redirect(
        "software_assets:product_detail", product_id=installation.product_id
    )


@login_required
@require_POST
def installation_remove(request: HttpRequest, installation_id: UUID) -> HttpResponse:
    """Remove a software installation while preserving history."""
    user = _request_user(request)
    installation = get_object_or_404(installation_base_queryset(), pk=installation_id)
    if not can_manage_installation(user, installation):
        raise PermissionDenied
    form = InstallationRemoveForm(request.POST)
    if form.is_valid():
        remove_installation(
            actor=user,
            installation=installation,
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Інсталяцію закрито як видалену."))
    return redirect(
        "software_assets:product_detail", product_id=installation.product_id
    )


@login_required
@require_POST
def product_ticket_link(request: HttpRequest, product_id: UUID) -> HttpResponse:
    """Link a product to a visible Service Desk ticket."""
    user = _request_user(request)
    product = get_object_or_404(products_visible_to_user(user), pk=product_id)
    if not can_manage_software_catalog(user):
        raise PermissionDenied
    form = SoftwareTicketLinkForm(
        request.POST,
        ticket_queryset=tickets_visible_to_user(user),
    )
    if form.is_valid():
        ticket = cast(Ticket, form.cleaned_data["ticket"])
        if not can_view_ticket(user, ticket):
            raise PermissionDenied
        link_software_to_ticket(
            actor=user,
            product=product,
            ticket=ticket,
            link_type=cast(str, form.cleaned_data["link_type"]),
        )
        messages.success(request, _("Заявку пов'язано з продуктом ПЗ."))
    return redirect("software_assets:product_detail", product_id=product.pk)


def _render_product_detail(
    request: HttpRequest,
    product: SoftwareProduct,
    *,
    license_form: SoftwareLicenseForm | None = None,
    installation_form: SoftwareInstallationForm | None = None,
) -> HttpResponse:
    user = _request_user(request)
    product = (
        products_visible_to_user(user)
        .prefetch_related("ticket_links__ticket")
        .get(pk=product.pk)
    )
    licenses = licenses_visible_to_user(user).filter(product=product)
    installations = installations_visible_to_user(user).filter(product=product)
    context = {
        "product": product,
        "licenses": licenses,
        "installations": installations,
        "compliance_rows": license_compliance_rows(user).filter(
            license__product=product
        ),
        "license_form": license_form or SoftwareLicenseForm(product=product),
        "entitlement_form": LicenseEntitlementForm(),
        "secret_reference_form": LicenseSecretReferenceForm(
            initial={
                "provider": SecretProvider.PASSWORD_MANAGER,
                "provider_name": "KeePassXC",
            }
        ),
        "installation_form": installation_form
        or SoftwareInstallationForm(product=product),
        "verify_form": InstallationVerifyForm(),
        "remove_form": InstallationRemoveForm(),
        "ticket_link_form": SoftwareTicketLinkForm(
            ticket_queryset=tickets_visible_to_user(user),
        ),
        "can_manage_catalog": can_manage_software_catalog(user),
    }
    return render(request, "software_assets/product_detail.html", context)

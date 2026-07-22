"""Server-rendered asset inventory views."""

from __future__ import annotations

from typing import cast
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.assets.forms import (
    AssetAssignmentForm,
    AssetAttachmentForm,
    AssetCreateForm,
    AssetMoveForm,
    AssetStatusChangeForm,
    AssetTicketLinkForm,
)
from apps.assets.models import (
    Asset,
    AssetAttachment,
    AssetCategory,
    AssetLifecycleStatus,
    AssetModel,
    Manufacturer,
)
from apps.assets.policies import (
    can_access_asset_create,
    can_create_asset,
    can_manage_asset,
    can_view_asset,
)
from apps.assets.selectors import asset_base_queryset, assets_visible_to_user
from apps.assets.services import (
    AssetAttachmentInput,
    assign_asset,
    attach_asset_file,
    change_asset_status,
    create_asset,
    link_asset_to_ticket,
    move_asset,
)
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket
from apps.service_desk.policies import can_view_ticket
from apps.service_desk.selectors import tickets_visible_to_user
from apps.ui_labels import localized_choices


def _request_user(request: HttpRequest) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


@login_required
def asset_list(request: HttpRequest) -> HttpResponse:
    """Show assets visible to the current user."""
    user = _request_user(request)
    assets = assets_visible_to_user(user)

    query = request.GET.get("q", "").strip()
    if query:
        assets = assets.filter(
            Q(inventory_number__icontains=query)
            | Q(serial_number__icontains=query)
            | Q(hostname__icontains=query)
            | Q(mac_address__icontains=query)
            | Q(ip_address__icontains=query)
            | Q(model__name__icontains=query)
            | Q(category__name__icontains=query)
        )

    status = request.GET.get("status", "").strip()
    if status:
        assets = assets.filter(lifecycle_status=status)

    category_id = request.GET.get("category", "").strip()
    if category_id:
        try:
            assets = assets.filter(category_id=UUID(category_id))
        except ValueError:
            assets = assets.none()

    context = {
        "assets": assets[:100],
        "query": query,
        "selected_status": status,
        "selected_category": category_id,
        "statuses": localized_choices(AssetLifecycleStatus.choices),
        "categories": AssetCategory.objects.filter(is_active=True),
        "can_create": can_access_asset_create(user),
    }
    return render(request, "assets/asset_list.html", context)


@login_required
def asset_create(request: HttpRequest) -> HttpResponse:
    """Create an asset card through the service layer."""
    user = _request_user(request)
    if not can_access_asset_create(user):
        raise PermissionDenied

    form = AssetCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        category = cast(AssetCategory, form.cleaned_data["category"])
        manufacturer = cast(Manufacturer, form.cleaned_data["manufacturer"])
        current_location_room = cast(
            Room | None,
            form.cleaned_data["current_location_room"],
        )
        current_location_rack = cast(
            Rack | None,
            form.cleaned_data["current_location_rack"],
        )
        responsible_unit = cast(
            OrganizationUnit | None,
            form.cleaned_data["responsible_unit"],
        )
        asset_scope = Asset(
            category=category,
            manufacturer=manufacturer,
            current_location_room=current_location_room,
            current_location_rack=current_location_rack,
            responsible_unit=responsible_unit,
        )
        if not can_create_asset(user, asset_scope=asset_scope):
            raise PermissionDenied
        asset = create_asset(
            actor=user,
            category=category,
            manufacturer=manufacturer,
            model=cast(AssetModel | None, form.cleaned_data["model"]),
            inventory_number=cast(str, form.cleaned_data["inventory_number"]),
            serial_number=cast(str, form.cleaned_data["serial_number"]),
            lifecycle_status=cast(str, form.cleaned_data["lifecycle_status"]),
            condition=cast(str, form.cleaned_data["condition"]),
            current_location_room=current_location_room,
            current_location_rack=current_location_rack,
            responsible_person=cast(
                User | None,
                form.cleaned_data["responsible_person"],
            ),
            responsible_unit=responsible_unit,
            assigned_user=cast(User | None, form.cleaned_data["assigned_user"]),
            acquisition_date=form.cleaned_data["acquisition_date"],
            commissioning_date=form.cleaned_data["commissioning_date"],
            warranty_end_date=form.cleaned_data["warranty_end_date"],
            purchase_cost=form.cleaned_data["purchase_cost"],
            hostname=cast(str, form.cleaned_data["hostname"]),
            mac_address=cast(str, form.cleaned_data["mac_address"]),
            ip_address=cast(str | None, form.cleaned_data["ip_address"]),
            notes=cast(str, form.cleaned_data["notes"]),
            reason=_("Asset created."),
        )
        messages.success(request, _("Актив створено."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return render(request, "assets/asset_form.html", {"form": form})


@login_required
def asset_detail(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Show one visible asset and workflow forms."""
    user = _request_user(request)
    asset = get_object_or_404(
        assets_visible_to_user(user).prefetch_related(
            "identifiers",
            "assignments",
            "movements",
            "status_history",
            "attachments",
            "ticket_links__ticket",
        ),
        pk=asset_id,
    )
    return _render_asset_detail(request, asset)


@login_required
@require_POST
def asset_assign(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Assign an asset through the service layer."""
    user = _request_user(request)
    asset = _get_asset_for_action(asset_id)
    if not can_manage_asset(user, asset):
        raise PermissionDenied

    form = AssetAssignmentForm(request.POST)
    if form.is_valid():
        assign_asset(
            actor=user,
            asset=asset,
            assigned_user=cast(User | None, form.cleaned_data["assigned_user"]),
            responsible_person=cast(
                User | None,
                form.cleaned_data["responsible_person"],
            ),
            responsible_unit=cast(
                OrganizationUnit | None,
                form.cleaned_data["responsible_unit"],
            ),
            location_room=cast(Room | None, form.cleaned_data["location_room"]),
            location_rack=cast(Rack | None, form.cleaned_data["location_rack"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Актив призначено."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return _render_asset_detail(request, asset, assignment_form=form)


@login_required
@require_POST
def asset_move(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Move an asset through the service layer."""
    user = _request_user(request)
    asset = _get_asset_for_action(asset_id)
    if not can_manage_asset(user, asset):
        raise PermissionDenied

    form = AssetMoveForm(request.POST)
    if form.is_valid():
        move_asset(
            actor=user,
            asset=asset,
            to_location_room=cast(Room | None, form.cleaned_data["to_location_room"]),
            to_location_rack=cast(Rack | None, form.cleaned_data["to_location_rack"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Актив переміщено."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return _render_asset_detail(request, asset, move_form=form)


@login_required
@require_POST
def asset_status_change(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Change asset lifecycle status through the service layer."""
    user = _request_user(request)
    asset = _get_asset_for_action(asset_id)
    if not can_manage_asset(user, asset):
        raise PermissionDenied

    form = AssetStatusChangeForm(request.POST)
    if form.is_valid():
        change_asset_status(
            actor=user,
            asset=asset,
            new_status=cast(str, form.cleaned_data["new_status"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Статус активу оновлено."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return _render_asset_detail(request, asset, status_form=form)


@login_required
@require_POST
def asset_attachment_upload(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Attach a protected file to an asset."""
    user = _request_user(request)
    asset = _get_asset_for_action(asset_id)
    if not can_manage_asset(user, asset):
        raise PermissionDenied

    form = AssetAttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        uploaded_file = form.uploaded_file
        attach_asset_file(
            actor=user,
            asset=asset,
            attachment=AssetAttachmentInput(
                file=uploaded_file,
                original_filename=uploaded_file.name or "attachment",
                content_type=getattr(uploaded_file, "content_type", ""),
                size=uploaded_file.size or 0,
            ),
        )
        messages.success(request, _("Файл додано."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return _render_asset_detail(request, asset, attachment_form=form)


@login_required
def asset_attachment_download(
    request: HttpRequest,
    asset_id: UUID,
    attachment_id: UUID,
) -> FileResponse:
    """Download a protected asset attachment after object-level authorization."""
    user = _request_user(request)
    attachment = get_object_or_404(
        AssetAttachment.objects.select_related("asset"),
        pk=attachment_id,
        asset_id=asset_id,
    )
    if not can_view_asset(user, attachment.asset):
        raise PermissionDenied
    if not attachment.file:
        raise Http404

    try:
        opened_file = attachment.file.open("rb")
    except OSError as exc:
        raise Http404 from exc

    return FileResponse(
        opened_file,
        as_attachment=True,
        filename=attachment.original_filename,
        content_type=attachment.content_type or None,
    )


@login_required
@require_POST
def asset_ticket_link(request: HttpRequest, asset_id: UUID) -> HttpResponse:
    """Link an asset to a visible Service Desk ticket."""
    user = _request_user(request)
    asset = _get_asset_for_action(asset_id)
    if not can_manage_asset(user, asset):
        raise PermissionDenied

    form = AssetTicketLinkForm(
        request.POST,
        ticket_queryset=tickets_visible_to_user(user),
    )
    if form.is_valid():
        ticket = cast(Ticket, form.cleaned_data["ticket"])
        if not can_view_ticket(user, ticket):
            raise PermissionDenied
        link_asset_to_ticket(
            actor=user,
            asset=asset,
            ticket=ticket,
            link_type=cast(str, form.cleaned_data["link_type"]),
        )
        messages.success(request, _("Заявку пов'язано з активом."))
        return redirect("assets:asset_detail", asset_id=asset.pk)

    return _render_asset_detail(request, asset, ticket_link_form=form)


def _get_asset_for_action(asset_id: UUID) -> Asset:
    return get_object_or_404(asset_base_queryset(), pk=asset_id)


def _render_asset_detail(
    request: HttpRequest,
    asset: Asset,
    *,
    assignment_form: AssetAssignmentForm | None = None,
    move_form: AssetMoveForm | None = None,
    status_form: AssetStatusChangeForm | None = None,
    attachment_form: AssetAttachmentForm | None = None,
    ticket_link_form: AssetTicketLinkForm | None = None,
) -> HttpResponse:
    user = _request_user(request)
    asset = (
        asset_base_queryset()
        .prefetch_related(
            "identifiers",
            "assignments",
            "movements",
            "status_history",
            "attachments",
            "ticket_links__ticket",
        )
        .get(pk=asset.pk)
    )
    context = {
        "asset": asset,
        "assignment_form": assignment_form or AssetAssignmentForm(),
        "move_form": move_form or AssetMoveForm(),
        "status_form": status_form or AssetStatusChangeForm(),
        "attachment_form": attachment_form or AssetAttachmentForm(),
        "ticket_link_form": ticket_link_form
        or AssetTicketLinkForm(
            ticket_queryset=tickets_visible_to_user(user),
        ),
        "can_manage": can_manage_asset(user, asset),
        "can_view": can_view_asset(user, asset),
    }
    return render(request, "assets/asset_detail.html", context)

"""Server-rendered work management views."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, cast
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
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket
from apps.service_desk.selectors import tickets_visible_to_user
from apps.ui_labels import localized_choices
from apps.work_management.forms import (
    WorkLogForm,
    WorkOrderAssignmentForm,
    WorkOrderCompleteForm,
    WorkOrderForm,
)
from apps.work_management.models import WorkOrder, WorkType
from apps.work_management.policies import (
    can_access_work_order_create,
    can_assign_work_order,
    can_complete_work_order,
    can_create_work_order,
    can_record_work_log,
)
from apps.work_management.selectors import (
    work_logs_visible_to_user,
    work_orders_visible_to_user,
)
from apps.work_management.services import (
    assign_work_order,
    complete_work_order,
    create_work_order,
    record_work_log,
)


def _request_user(request: HttpRequest) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


@login_required
def work_order_list(request: HttpRequest) -> HttpResponse:
    """Show work orders visible to the current user."""
    user = _request_user(request)
    work_orders = work_orders_visible_to_user(user)
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if query:
        work_orders = work_orders.filter(
            Q(number__icontains=query)
            | Q(title__icontains=query)
            | Q(ticket__number__icontains=query)
        )
    if status:
        work_orders = work_orders.filter(status=status)
    status_choices = cast(
        Iterable[tuple[Any, object]],
        WorkOrder._meta.get_field("status").choices or [],
    )

    context = {
        "work_orders": work_orders[:100],
        "query": query,
        "selected_status": status,
        "can_create": can_access_work_order_create(user),
        "statuses": localized_choices(status_choices),
    }
    return render(request, "work_management/work_order_list.html", context)


@login_required
def work_order_create(request: HttpRequest) -> HttpResponse:
    """Create a work order through the service layer."""
    user = _request_user(request)
    if not can_access_work_order_create(user):
        raise PermissionDenied

    form = WorkOrderForm(
        request.POST or None,
        ticket_queryset=tickets_visible_to_user(user),
    )
    if request.method == "POST" and form.is_valid():
        organization_unit = cast(
            OrganizationUnit | None,
            form.cleaned_data["organization_unit"],
        )
        if not can_create_work_order(user, organization_unit=organization_unit):
            raise PermissionDenied
        work_order = create_work_order(
            actor=user,
            title=cast(str, form.cleaned_data["title"]),
            work_type=cast(WorkType, form.cleaned_data["work_type"]),
            description=cast(str, form.cleaned_data["description"]),
            priority=cast(str, form.cleaned_data["priority"]),
            ticket=cast(Ticket | None, form.cleaned_data["ticket"]),
            organization_unit=organization_unit,
            target_room=cast(Room | None, form.cleaned_data["target_room"]),
            target_rack=cast(Rack | None, form.cleaned_data["target_rack"]),
            related_assets=list(cast(list[Asset], form.cleaned_data["related_assets"])),
            due_at=form.cleaned_data["due_at"],
            reason=_("Work order created."),
        )
        messages.success(request, _("Наряд створено."))
        return redirect(
            "work_management:work_order_detail",
            work_order_id=work_order.pk,
        )

    return render(request, "work_management/work_order_form.html", {"form": form})


@login_required
def work_order_detail(request: HttpRequest, work_order_id: UUID) -> HttpResponse:
    """Show work order detail and operational forms."""
    user = _request_user(request)
    work_order = get_object_or_404(
        work_orders_visible_to_user(user),
        pk=work_order_id,
    )
    return _render_work_order_detail(request, work_order)


@login_required
@require_POST
def work_order_assign(request: HttpRequest, work_order_id: UUID) -> HttpResponse:
    """Assign a work order."""
    user = _request_user(request)
    work_order = get_object_or_404(
        work_orders_visible_to_user(user),
        pk=work_order_id,
    )
    if not can_assign_work_order(user, work_order):
        raise PermissionDenied
    form = WorkOrderAssignmentForm(request.POST)
    if form.is_valid():
        assign_work_order(
            actor=user,
            work_order=work_order,
            assigned_to=cast(User | None, form.cleaned_data["assigned_to"]),
            assigned_team=cast(Team | None, form.cleaned_data["assigned_team"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Наряд призначено."))
        return redirect(
            "work_management:work_order_detail",
            work_order_id=work_order.pk,
        )
    return _render_work_order_detail(request, work_order, assignment_form=form)


@login_required
@require_POST
def work_log_create(request: HttpRequest, work_order_id: UUID) -> HttpResponse:
    """Record completed work for a work order."""
    user = _request_user(request)
    work_order = get_object_or_404(
        work_orders_visible_to_user(user),
        pk=work_order_id,
    )
    if not can_record_work_log(user, work_order=work_order):
        raise PermissionDenied
    form = WorkLogForm(request.POST)
    if form.is_valid():
        record_work_log(
            actor=user,
            work_order=work_order,
            work_date=form.cleaned_data["work_date"],
            duration_minutes=cast(int, form.cleaned_data["duration_minutes"]),
            performed_action=cast(str, form.cleaned_data["performed_action"]),
            result=cast(str, form.cleaned_data["result"]),
            related_assets=list(cast(list[Asset], form.cleaned_data["related_assets"])),
            location_room=cast(Room | None, form.cleaned_data["location_room"]),
            location_rack=cast(Rack | None, form.cleaned_data["location_rack"]),
            reason=_("Work log recorded."),
        )
        messages.success(request, _("Запис роботи додано."))
        return redirect(
            "work_management:work_order_detail",
            work_order_id=work_order.pk,
        )
    return _render_work_order_detail(request, work_order, work_log_form=form)


@login_required
@require_POST
def work_order_complete(request: HttpRequest, work_order_id: UUID) -> HttpResponse:
    """Complete a work order explicitly."""
    user = _request_user(request)
    work_order = get_object_or_404(
        work_orders_visible_to_user(user),
        pk=work_order_id,
    )
    if not can_complete_work_order(user, work_order):
        raise PermissionDenied
    form = WorkOrderCompleteForm(request.POST)
    if form.is_valid():
        complete_work_order(
            actor=user,
            work_order=work_order,
            completion_summary=cast(str, form.cleaned_data["completion_summary"]),
            reason=_("Work order completed."),
        )
        messages.success(request, _("Наряд завершено."))
        return redirect(
            "work_management:work_order_detail",
            work_order_id=work_order.pk,
        )
    return _render_work_order_detail(request, work_order, complete_form=form)


def _render_work_order_detail(
    request: HttpRequest,
    work_order: WorkOrder,
    *,
    assignment_form: WorkOrderAssignmentForm | None = None,
    work_log_form: WorkLogForm | None = None,
    complete_form: WorkOrderCompleteForm | None = None,
) -> HttpResponse:
    user = _request_user(request)
    work_order = work_orders_visible_to_user(user).get(pk=work_order.pk)
    context = {
        "work_order": work_order,
        "work_logs": work_logs_visible_to_user(user).filter(work_order=work_order),
        "assignment_form": assignment_form or WorkOrderAssignmentForm(),
        "work_log_form": work_log_form or WorkLogForm(),
        "complete_form": complete_form or WorkOrderCompleteForm(),
        "can_assign": can_assign_work_order(user, work_order),
        "can_record": can_record_work_log(user, work_order=work_order),
        "can_complete": can_complete_work_order(user, work_order),
    }
    return render(request, "work_management/work_order_detail.html", context)

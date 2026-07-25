"""Server-rendered Service Desk views."""

from __future__ import annotations

from typing import cast
from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Q
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.locations.models import Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.forms import (
    PublicTicketCreateForm,
    PublicTicketLookupForm,
    PublicTicketResolutionActionForm,
    RequesterTicketResolutionActionForm,
    TicketAssignmentForm,
    TicketAttachmentForm,
    TicketCommentForm,
    TicketCreateForm,
    TicketStatusChangeForm,
)
from apps.service_desk.models import (
    Ticket,
    TicketAttachment,
    TicketCategory,
    TicketPriority,
    TicketQueue,
    TicketStatus,
)
from apps.service_desk.policies import (
    can_assign_ticket,
    can_create_ticket,
    can_requester_close_ticket,
    can_requester_reopen_ticket,
    can_view_ticket,
    can_work_ticket,
    public_ticket_intake_enabled,
)
from apps.service_desk.selectors import ticket_base_queryset, tickets_visible_to_user
from apps.service_desk.services import (
    AttachmentInput,
    add_ticket_comment,
    assign_ticket,
    attach_ticket_file,
    change_ticket_status,
    confirm_ticket_resolution,
    create_public_ticket,
    create_ticket,
    get_public_ticket_by_access_code,
    reopen_ticket_for_requester,
)


def _request_user(request: HttpRequest) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


@login_required
def ticket_list(request: HttpRequest) -> HttpResponse:
    """Show tickets visible to the current user."""
    user = _request_user(request)
    tickets = tickets_visible_to_user(user)

    query = request.GET.get("q", "").strip()
    if query:
        tickets = tickets.filter(
            Q(number__icontains=query)
            | Q(title__icontains=query)
            | Q(public_requester_name__icontains=query)
            | Q(public_requester_contact__icontains=query)
            | Q(requester__username__icontains=query)
            | Q(affected_user__username__icontains=query)
        )

    status_code = request.GET.get("status", "").strip()
    if status_code:
        tickets = tickets.filter(status__code=status_code)

    priority_code = request.GET.get("priority", "").strip()
    if priority_code:
        tickets = tickets.filter(priority__code=priority_code)

    queue_id = request.GET.get("queue", "").strip()
    if queue_id:
        try:
            tickets = tickets.filter(queue_id=UUID(queue_id))
        except ValueError:
            tickets = tickets.none()

    context = {
        "tickets": tickets[:100],
        "query": query,
        "selected_status": status_code,
        "selected_priority": priority_code,
        "selected_queue": queue_id,
        "statuses": TicketStatus.objects.filter(is_active=True),
        "priorities": TicketPriority.objects.filter(is_active=True),
        "queues": TicketQueue.objects.filter(is_active=True),
        "can_create": can_create_ticket(user),
    }
    return render(request, "service_desk/ticket_list.html", context)


def ticket_create(request: HttpRequest) -> HttpResponse:
    """Create a requester ticket through the service layer."""
    if not request.user.is_authenticated:
        return _public_ticket_create(request)

    user = _request_user(request)
    if not can_create_ticket(user):
        raise PermissionDenied

    form = TicketCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        ticket = create_ticket(
            actor=user,
            requester=user,
            title=cast(str, form.cleaned_data["title"]),
            description=cast(str, form.cleaned_data["description"]),
            category=cast(TicketCategory, form.cleaned_data["category"]),
            priority=cast(TicketPriority, form.cleaned_data["priority"]),
            affected_user=cast(User | None, form.cleaned_data["affected_user"]),
            queue=cast(TicketQueue | None, form.cleaned_data["queue"]),
            organization_unit=cast(
                OrganizationUnit | None,
                form.cleaned_data["organization_unit"],
            ),
            location_room=cast(Room | None, form.cleaned_data["location_room"]),
        )
        _attach_description_image(actor=user, ticket=ticket, form=form)
        messages.success(request, "Заявку створено.")
        return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)

    return render(request, "service_desk/ticket_form.html", {"form": form})


def public_ticket_lookup(request: HttpRequest) -> HttpResponse:
    """Let public internal-network users check one ticket by number and code."""
    if not public_ticket_intake_enabled():
        return redirect_to_login(request.get_full_path())

    form = PublicTicketLookupForm(request.POST or None)
    ticket: Ticket | None = None
    public_ticket_number = ""
    public_access_code = ""
    if request.method == "POST" and form.is_valid():
        public_ticket_number = cast(str, form.cleaned_data["ticket_number"])
        public_access_code = cast(str, form.cleaned_data["access_code"])
        ticket = get_public_ticket_by_access_code(
            ticket_number=public_ticket_number,
            access_code=public_access_code,
        )
        if ticket is None:
            form.add_error(
                None,
                _("Заявку не знайдено або код доступу неправильний."),
            )

    return render(
        request,
        "service_desk/public_ticket_lookup.html",
        {
            "form": form,
            "ticket": ticket,
            "public_ticket_number": public_ticket_number,
            "public_access_code": public_access_code,
        },
    )


def public_ticket_resolution_action(request: HttpRequest) -> HttpResponse:
    """Close or reopen a public ticket with number and access code."""
    if not public_ticket_intake_enabled():
        return redirect_to_login(request.get_full_path())

    form = PublicTicketResolutionActionForm(request.POST or None)
    ticket: Ticket | None = None
    status_message = ""
    if request.method == "POST" and form.is_valid():
        ticket = get_public_ticket_by_access_code(
            ticket_number=cast(str, form.cleaned_data["ticket_number"]),
            access_code=cast(str, form.cleaned_data["access_code"]),
        )
        if ticket is None:
            form.add_error(None, _("Заявку не знайдено або код доступу неправильний."))
        else:
            try:
                action = cast(str, form.cleaned_data["action"])
                if action == "close":
                    confirm_ticket_resolution(
                        actor=None,
                        ticket=ticket,
                        reason=cast(str, form.cleaned_data["reason"]),
                    )
                    status_message = _("Виконання заявки підтверджено. Заявку закрито.")
                else:
                    reopen_ticket_for_requester(
                        actor=None,
                        ticket=ticket,
                        reason=cast(str, form.cleaned_data["reason"]),
                    )
                    status_message = _("Заявку повернуто в роботу.")
                ticket.refresh_from_db()
            except ValidationError as exc:
                form.add_error(
                    None, "; ".join(str(message) for message in exc.messages)
                )

    lookup_form = PublicTicketLookupForm(
        initial={
            "ticket_number": form.data.get("ticket_number", ""),
            "access_code": form.data.get("access_code", ""),
        }
    )
    public_ticket_number = str(form.data.get("ticket_number", ""))
    public_access_code = str(form.data.get("access_code", ""))
    return render(
        request,
        "service_desk/public_ticket_lookup.html",
        {
            "form": lookup_form,
            "action_form": form,
            "ticket": ticket,
            "public_status_message": status_message,
            "public_ticket_number": public_ticket_number,
            "public_access_code": public_access_code,
        },
    )


@login_required
def ticket_detail(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Show one visible ticket and its workflow forms."""
    user = _request_user(request)
    ticket = get_object_or_404(
        tickets_visible_to_user(user).prefetch_related(
            "comments__author",
            "attachments",
            "history__actor",
            "assignments",
        ),
        pk=ticket_id,
    )
    return _render_ticket_detail(request, ticket)


@login_required
@require_POST
def ticket_requester_close(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Let the requester confirm a resolved ticket."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_requester_close_ticket(user, ticket):
        raise PermissionDenied
    form = RequesterTicketResolutionActionForm(request.POST)
    if form.is_valid():
        confirm_ticket_resolution(
            actor=user,
            ticket=ticket,
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(
            request,
            _("Виконання заявки підтверджено. Заявку закрито."),
        )
    return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)


@login_required
@require_POST
def ticket_requester_reopen(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Let the requester reopen a resolved or closed ticket."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_requester_reopen_ticket(user, ticket):
        raise PermissionDenied
    form = RequesterTicketResolutionActionForm(request.POST, require_reason=True)
    if form.is_valid():
        reopen_ticket_for_requester(
            actor=user,
            ticket=ticket,
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, _("Заявку повернуто в роботу."))
    else:
        messages.error(request, _("Вкажіть причину повторного відкриття."))
    return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)


@login_required
@require_POST
def ticket_assign(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Assign a ticket through the service layer."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_assign_ticket(user, ticket):
        raise PermissionDenied

    form = TicketAssignmentForm(request.POST)
    if form.is_valid():
        assign_ticket(
            actor=user,
            ticket=ticket,
            assigned_to=cast(User | None, form.cleaned_data["assigned_to"]),
            assigned_team=cast(Team | None, form.cleaned_data["assigned_team"]),
            queue=cast(TicketQueue | None, form.cleaned_data["queue"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, "Заявку призначено.")
        return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)

    return _render_ticket_detail(request, ticket, assignment_form=form)


@login_required
@require_POST
def ticket_comment(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Add a ticket comment after server-side authorization."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_view_ticket(user, ticket):
        raise PermissionDenied

    form = TicketCommentForm(request.POST, allow_internal=can_work_ticket(user, ticket))
    if form.is_valid():
        add_ticket_comment(
            actor=user,
            ticket=ticket,
            body=cast(str, form.cleaned_data["body"]),
            is_internal=cast(bool, form.cleaned_data["is_internal"]),
        )
        messages.success(request, "Коментар додано.")
        return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)

    return _render_ticket_detail(request, ticket, comment_form=form)


@login_required
@require_POST
def ticket_status_change(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Apply a ticket status transition through the service layer."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_work_ticket(user, ticket):
        raise PermissionDenied

    form = TicketStatusChangeForm(request.POST, ticket=ticket)
    if form.is_valid():
        change_ticket_status(
            actor=user,
            ticket=ticket,
            new_status_code=cast(str, form.cleaned_data["new_status_code"]),
            reason=cast(str, form.cleaned_data["reason"]),
        )
        messages.success(request, "Статус оновлено.")
        return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)

    return _render_ticket_detail(request, ticket, status_form=form)


@login_required
@require_POST
def ticket_attachment_upload(request: HttpRequest, ticket_id: UUID) -> HttpResponse:
    """Attach a protected file to a visible ticket."""
    user = _request_user(request)
    ticket = _get_ticket_for_action(ticket_id)
    if not can_view_ticket(user, ticket):
        raise PermissionDenied

    form = TicketAttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        uploaded_file = form.uploaded_file
        attach_ticket_file(
            actor=user,
            ticket=ticket,
            attachment=AttachmentInput(
                file=uploaded_file,
                original_filename=uploaded_file.name or "attachment",
                content_type=getattr(uploaded_file, "content_type", ""),
                size=uploaded_file.size or 0,
            ),
        )
        messages.success(request, "Файл додано.")
        return redirect("service_desk:ticket_detail", ticket_id=ticket.pk)

    return _render_ticket_detail(request, ticket, attachment_form=form)


@login_required
def ticket_attachment_download(
    request: HttpRequest,
    ticket_id: UUID,
    attachment_id: UUID,
) -> FileResponse:
    """Download a protected ticket attachment after object-level authorization."""
    user = _request_user(request)
    attachment = get_object_or_404(
        TicketAttachment.objects.select_related("ticket"),
        pk=attachment_id,
        ticket_id=ticket_id,
    )
    if not can_view_ticket(user, attachment.ticket):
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


def _get_ticket_for_action(ticket_id: UUID) -> Ticket:
    return get_object_or_404(
        ticket_base_queryset(),
        pk=ticket_id,
    )


def _public_ticket_create(request: HttpRequest) -> HttpResponse:
    if not public_ticket_intake_enabled():
        return redirect_to_login(request.get_full_path())

    form = PublicTicketCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        result = create_public_ticket(
            requester_name=cast(str, form.cleaned_data["requester_name"]),
            requester_contact=cast(str, form.cleaned_data["requester_contact"]),
            title=cast(str, form.cleaned_data["title"]),
            description=cast(str, form.cleaned_data["description"]),
            category=cast(TicketCategory, form.cleaned_data["category"]),
            priority=cast(TicketPriority, form.cleaned_data["priority"]),
        )
        _attach_description_image(
            actor=result.ticket.requester,
            ticket=result.ticket,
            form=form,
        )
        return render(
            request,
            "service_desk/public_ticket_receipt.html",
            {
                "ticket": result.ticket,
                "access_code": result.access_code,
            },
        )

    return render(request, "service_desk/public_ticket_form.html", {"form": form})


def _attach_description_image(
    *,
    actor: User,
    ticket: Ticket,
    form: TicketCreateForm | PublicTicketCreateForm,
) -> None:
    description_image = cast(
        UploadedFile | None,
        form.cleaned_data.get("description_image"),
    )
    if description_image is None:
        return
    attach_ticket_file(
        actor=actor,
        ticket=ticket,
        attachment=AttachmentInput(
            file=description_image,
            original_filename=description_image.name or "description-image",
            content_type=getattr(description_image, "content_type", ""),
            size=description_image.size or 0,
        ),
    )


def _render_ticket_detail(
    request: HttpRequest,
    ticket: Ticket,
    *,
    assignment_form: TicketAssignmentForm | None = None,
    comment_form: TicketCommentForm | None = None,
    status_form: TicketStatusChangeForm | None = None,
    attachment_form: TicketAttachmentForm | None = None,
) -> HttpResponse:
    user = _request_user(request)
    ticket = (
        ticket_base_queryset()
        .prefetch_related(
            "comments__author",
            "attachments",
            "history__actor",
            "assignments",
        )
        .get(pk=ticket.pk)
    )
    context = {
        "ticket": ticket,
        "assignment_form": assignment_form or TicketAssignmentForm(),
        "comment_form": comment_form
        or TicketCommentForm(allow_internal=can_work_ticket(user, ticket)),
        "status_form": status_form or TicketStatusChangeForm(ticket=ticket),
        "attachment_form": attachment_form or TicketAttachmentForm(),
        "can_assign": can_assign_ticket(user, ticket),
        "can_work": can_work_ticket(user, ticket),
        "can_view": can_view_ticket(user, ticket),
        "can_requester_close": can_requester_close_ticket(user, ticket),
        "can_requester_reopen": can_requester_reopen_ticket(user, ticket),
        "requester_close_form": RequesterTicketResolutionActionForm(),
        "requester_reopen_form": RequesterTicketResolutionActionForm(
            require_reason=True,
        ),
    }
    return render(request, "service_desk/ticket_detail.html", context)

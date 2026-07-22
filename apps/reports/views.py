"""Server-rendered reporting and controlled exchange views."""

from __future__ import annotations

from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.reports.forms import ImportConfirmForm, ImportPreviewForm, ReportExportForm
from apps.reports.models import ImportBatch
from apps.reports.policies import (
    can_confirm_import,
    can_export_report,
    can_preview_any_import,
    can_preview_import,
    can_view_reports,
)
from apps.reports.selectors import (
    available_report_types,
    dashboard_summary,
    report_field_definitions,
    report_field_names,
    report_rows,
    report_title,
)
from apps.reports.services import (
    confirm_import_batch,
    generate_report_export,
    preview_csv_import,
)
from apps.ui_labels import display_label


def _request_user(request: HttpRequest) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Show permission-filtered dashboard summary."""
    user = _request_user(request)
    if not can_view_reports(user):
        raise PermissionDenied
    context = {
        "summary": dashboard_summary(user),
        "report_types": available_report_types(),
        "can_preview_imports": can_preview_any_import(user),
    }
    return render(request, "reports/dashboard.html", context)


@login_required
def report_list(request: HttpRequest) -> HttpResponse:
    """Show available reports."""
    user = _request_user(request)
    if not can_view_reports(user):
        raise PermissionDenied
    return render(
        request,
        "reports/report_list.html",
        {"report_types": available_report_types()},
    )


@login_required
def report_detail(request: HttpRequest, report_type: str) -> HttpResponse:
    """Show a report table."""
    user = _request_user(request)
    if not can_view_reports(user):
        raise PermissionDenied
    try:
        rows = report_rows(user, report_type)
        fields = report_field_names(report_type)
        field_labels = [
            display_label(field.label)
            for field in report_field_definitions(report_type)
        ]
        title = report_title(report_type)
    except ValidationError as exc:
        raise Http404 from exc
    context = {
        "report_type": report_type,
        "title": title,
        "fields": fields,
        "field_labels": field_labels,
        "table_rows": [[row.get(field, "") for field in fields] for row in rows],
        "export_form": ReportExportForm(),
        "can_export_current_report": can_export_report(user, report_type),
    }
    return render(request, "reports/report_detail.html", context)


@login_required
@require_POST
def report_export(request: HttpRequest, report_type: str) -> HttpResponse:
    """Generate a controlled CSV report export."""
    user = _request_user(request)
    form = ReportExportForm(request.POST)
    if not form.is_valid():
        return report_detail(request, report_type)
    try:
        generated = generate_report_export(
            actor=user,
            report_type=report_type,
            export_format=form.cleaned_data["export_format"],
        )
    except ValidationError as exc:
        raise Http404 from exc
    response = HttpResponse(generated.content, content_type=generated.content_type)
    response["Content-Disposition"] = f'attachment; filename="{generated.filename}"'
    return response


@login_required
def import_preview(request: HttpRequest) -> HttpResponse:
    """Upload a CSV file and create an import preview."""
    user = _request_user(request)
    if not can_preview_any_import(user):
        raise PermissionDenied
    form = ImportPreviewForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        import_type = str(form.cleaned_data["import_type"])
        if not can_preview_import(user, import_type):
            raise PermissionDenied
        uploaded_file = form.cleaned_data["file"]
        content = uploaded_file.read().decode("utf-8-sig")
        batch = preview_csv_import(
            actor=user,
            import_type=import_type,
            original_filename=uploaded_file.name,
            content=content,
        )
        messages.success(request, _("Попередній перегляд імпорту створено."))
        return redirect("reports:import_batch_detail", batch_id=batch.pk)
    return render(request, "reports/import_preview.html", {"form": form})


@login_required
def import_batch_detail(request: HttpRequest, batch_id: UUID) -> HttpResponse:
    """Show import preview result rows."""
    user = _request_user(request)
    batch = get_object_or_404(
        ImportBatch.objects.select_related("uploaded_by").prefetch_related("rows"),
        pk=batch_id,
    )
    if not can_preview_import(user, batch.import_type):
        raise PermissionDenied
    can_confirm_batch = can_confirm_import(user, batch.import_type)
    return render(
        request,
        "reports/import_batch_detail.html",
        {
            "batch": batch,
            "confirm_form": ImportConfirmForm(),
            "can_confirm_batch": can_confirm_batch,
        },
    )


@login_required
@require_POST
def import_batch_confirm(request: HttpRequest, batch_id: UUID) -> HttpResponse:
    """Confirm a completed CSV import preview."""
    user = _request_user(request)
    batch = get_object_or_404(ImportBatch, pk=batch_id)
    if not can_confirm_import(user, batch.import_type):
        raise PermissionDenied
    form = ImportConfirmForm(request.POST)
    if form.is_valid():
        try:
            confirm_import_batch(
                actor=user,
                batch=batch,
                reason=form.cleaned_data["reason"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(str(message) for message in exc.messages))
        else:
            messages.success(request, _("Імпорт підтверджено та застосовано."))
    else:
        messages.error(request, _("Вкажіть підставу підтвердження імпорту."))
    return redirect("reports:import_batch_detail", batch_id=batch.pk)

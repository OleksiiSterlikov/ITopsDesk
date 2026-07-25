"""Internal reporting and controlled exchange API views."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, cast

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.utils.translation import gettext as _
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.reports.forms import MAX_IMPORT_PREVIEW_SIZE_BYTES
from apps.reports.models import ExportFormat, ImportBatch, ImportType
from apps.reports.policies import (
    can_export_report,
    can_preview_import,
    can_view_reports,
)
from apps.reports.selectors import (
    dashboard_summary,
    report_field_names,
    report_rows,
    report_title,
)
from apps.reports.services import generate_report_export, preview_import


def _api_user(request: Request) -> User:
    if not isinstance(request.user, User) or not request.user.is_authenticated:
        raise PermissionDenied
    return request.user


def _validation_error_response(exc: ValidationError) -> Response:
    return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class ReportExportSerializer(serializers.Serializer[Any]):
    export_format = serializers.ChoiceField(
        choices=ExportFormat.choices,
        default=ExportFormat.CSV,
    )


class ImportPreviewSerializer(serializers.Serializer[Any]):
    import_type = serializers.ChoiceField(choices=ImportType.choices)
    file = serializers.FileField()

    def validate_file(self, uploaded_file: Any) -> Any:
        if uploaded_file.size > MAX_IMPORT_PREVIEW_SIZE_BYTES:
            raise serializers.ValidationError(_("File is too large for preview."))
        file_name = str(uploaded_file.name).lower()
        if not (file_name.endswith(".csv") or file_name.endswith(".xlsx")):
            raise serializers.ValidationError(
                _("Only CSV or XLSX files are supported.")
            )
        return uploaded_file


class ImportBatchSerializer(serializers.ModelSerializer[ImportBatch]):
    class Meta:
        model = ImportBatch
        fields = [
            "id",
            "import_type",
            "file_format",
            "status",
            "original_filename",
            "total_rows",
            "valid_rows",
            "invalid_rows",
            "duplicate_rows",
            "created_at",
            "preview_completed_at",
        ]


class DashboardApiView(APIView):
    def get(self, request: Request) -> Response:
        user = _api_user(request)
        if not can_view_reports(user):
            raise PermissionDenied
        return Response(asdict(dashboard_summary(user)))


class ReportRowsApiView(APIView):
    def get(self, request: Request, report_type: str) -> Response:
        user = _api_user(request)
        if not can_view_reports(user):
            raise PermissionDenied
        try:
            fields = report_field_names(report_type)
            rows = report_rows(user, report_type)
            title = report_title(report_type)
        except ValidationError as exc:
            raise Http404 from exc
        return Response(
            {
                "report_type": report_type,
                "title": title,
                "fields": fields,
                "rows": rows,
            }
        )


class ReportExportApiView(APIView):
    def post(self, request: Request, report_type: str) -> HttpResponse | Response:
        user = _api_user(request)
        if not can_export_report(user, report_type):
            raise PermissionDenied
        serializer = ReportExportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            generated = generate_report_export(
                actor=user,
                report_type=report_type,
                export_format=cast(str, serializer.validated_data["export_format"]),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        response = HttpResponse(generated.content, content_type=generated.content_type)
        response["Content-Disposition"] = f'attachment; filename="{generated.filename}"'
        return response


class ImportPreviewApiView(APIView):
    def post(self, request: Request) -> Response:
        user = _api_user(request)
        serializer = ImportPreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        import_type = cast(str, serializer.validated_data["import_type"])
        if not can_preview_import(user, import_type):
            raise PermissionDenied
        uploaded_file = serializer.validated_data["file"]
        try:
            batch = preview_import(
                actor=user,
                import_type=import_type,
                original_filename=uploaded_file.name,
                content=uploaded_file.read(),
            )
        except ValidationError as exc:
            return _validation_error_response(exc)
        return Response(
            ImportBatchSerializer(batch).data,
            status=status.HTTP_201_CREATED,
        )

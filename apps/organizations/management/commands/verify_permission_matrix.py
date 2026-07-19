"""Verify that permission documentation and report policy metadata stay aligned."""

from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.organizations.models import RoleAssignment
from apps.reports.models import ReportType
from apps.reports.policies import (
    REPORT_EXPORT_ROLES_BY_TYPE,
    REPORT_FIELD_EXPORT_ROLES_BY_SENSITIVITY,
)
from apps.reports.selectors import REPORT_FIELD_DEFINITIONS, ReportFieldSensitivity


class Command(BaseCommand):
    help = "Verify permission matrix coverage for roles and reporting exports."

    def handle(self, *args: object, **options: object) -> None:
        errors = _permission_matrix_errors()
        if errors:
            raise CommandError(
                "Permission matrix verification failed:\n"
                + "\n".join(f"- {error}" for error in errors)
            )
        self.stdout.write(
            self.style.SUCCESS("Permission matrix verification passed."),
        )


def _permission_matrix_errors() -> list[str]:
    errors: list[str] = []
    matrix_text = _permission_matrix_text()

    for role, _label in RoleAssignment.BusinessRole.choices:
        if f"`{role}`" not in matrix_text:
            errors.append(f"Missing role `{role}` in permission matrix.")

    for report_type, _label in ReportType.choices:
        if report_type not in REPORT_EXPORT_ROLES_BY_TYPE:
            errors.append(f"Missing export role mapping for report `{report_type}`.")
        if report_type not in REPORT_FIELD_DEFINITIONS:
            errors.append(f"Missing field definitions for report `{report_type}`.")

    for sensitivity in _report_field_sensitivities():
        if not REPORT_FIELD_EXPORT_ROLES_BY_SENSITIVITY.get(sensitivity):
            errors.append(
                f"Missing export role mapping for sensitivity `{sensitivity}`."
            )

    return errors


def _permission_matrix_text() -> str:
    matrix_path = (
        Path(__file__).resolve().parents[4]
        / "docs"
        / "architecture"
        / "permission-matrix.md"
    )
    return matrix_path.read_text(encoding="utf-8")


def _report_field_sensitivities() -> list[str]:
    return [
        ReportFieldSensitivity.STANDARD,
        ReportFieldSensitivity.PERSONAL,
        ReportFieldSensitivity.FINANCIAL,
        ReportFieldSensitivity.CONTRACT,
        ReportFieldSensitivity.SECRET_REFERENCE,
        ReportFieldSensitivity.LABOR_TIME,
    ]

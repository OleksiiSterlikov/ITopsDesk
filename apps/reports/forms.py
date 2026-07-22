"""Forms for server-rendered reporting workflows."""

from __future__ import annotations

from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.reports.models import ExportFormat, ImportType
from apps.ui_labels import localized_choices

MAX_IMPORT_PREVIEW_SIZE_BYTES = 1024 * 1024


class ReportExportForm(forms.Form):
    """Validate report export request."""

    export_format = forms.ChoiceField(
        label=_("Формат"),
        choices=[(ExportFormat.CSV, "CSV")],
        initial=ExportFormat.CSV,
    )


class ImportPreviewForm(forms.Form):
    """Validate CSV import preview request."""

    import_type = forms.ChoiceField(
        label=_("Тип імпорту"),
        choices=localized_choices(ImportType.choices),
    )
    file = forms.FileField(label=_("CSV файл"))

    def clean_file(self) -> Any:
        uploaded_file = self.cleaned_data["file"]
        if uploaded_file.size > MAX_IMPORT_PREVIEW_SIZE_BYTES:
            raise forms.ValidationError(_("Файл завеликий для попереднього перегляду."))
        if not uploaded_file.name.lower().endswith(".csv"):
            raise forms.ValidationError(_("Підтримується лише CSV файл."))
        return uploaded_file


class ImportConfirmForm(forms.Form):
    """Validate import confirmation intent."""

    reason = forms.CharField(
        label=_("Підстава підтвердження"),
        widget=forms.Textarea(attrs={"rows": 3}),
        max_length=1000,
    )

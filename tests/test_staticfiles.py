from __future__ import annotations

from django.contrib.staticfiles import finders


def test_app_css_static_file_is_discoverable() -> None:
    assert finders.find("css/app.css")

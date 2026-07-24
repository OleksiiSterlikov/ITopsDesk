from __future__ import annotations

import pytest
from django.test import Client, override_settings
from django.urls import reverse

from apps.accounts.models import User


def test_home_page_shows_request_and_staff_entry_points(client: Client) -> None:
    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert "Залишити заявку".encode() in response.content
    assert "Перевірити заявку".encode() in response.content
    assert "Вхід для персоналу".encode() in response.content
    assert "Вийти".encode() not in response.content


@override_settings(SERVICE_DESK_PUBLIC_INTAKE_ENABLED=False)
def test_home_page_hides_public_entry_points_when_disabled(client: Client) -> None:
    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert "Залишити заявку".encode() not in response.content
    assert "Перевірити заявку".encode() not in response.content
    assert "Вхід для персоналу".encode() in response.content


@pytest.mark.django_db
def test_authenticated_navigation_shows_logout_action(client: Client) -> None:
    user = User.objects.create_user(username="staff")
    client.force_login(user)

    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert "Вийти".encode() in response.content
    assert reverse("logout").encode() in response.content

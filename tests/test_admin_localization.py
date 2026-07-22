from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User


@pytest.mark.django_db
def test_admin_index_uses_ukrainian_app_and_model_labels(client: Client) -> None:
    admin_user = User.objects.create_superuser(
        username="admin",
        email="admin@example.local",
        password="password",
    )
    client.force_login(admin_user)

    response = client.get(reverse("admin:index"))

    assert response.status_code == 200
    content = response.content.decode("utf-8")
    assert "Активи" in content
    assert "Призначення активів" in content
    assert "Локації" in content
    assert "Будівлі" in content
    assert "Служба підтримки" in content
    assert "Заявки" in content
    assert "Програмні активи" in content
    assert "Програмні продукти" in content
    assert "Work_Management" not in content
    assert "Asset assignments" not in content
    assert "Software products" not in content

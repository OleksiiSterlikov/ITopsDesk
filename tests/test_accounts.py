from __future__ import annotations

from typing import Any

import pytest

from apps.accounts.models import User


@pytest.mark.django_db
def test_custom_user_model_can_create_user(settings: Any) -> None:
    assert settings.AUTH_USER_MODEL == "accounts.User"

    user = User.objects.create_user(username="tech", password="local-password")

    assert user.id is not None
    assert user.check_password("local-password")

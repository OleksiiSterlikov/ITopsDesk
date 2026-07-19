from __future__ import annotations

import pytest
from django.test import Client


def test_health_endpoint_returns_liveness_payload(client: Client) -> None:
    response = client.get("/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_endpoint_omits_environment_details(client: Client) -> None:
    response = client.get("/health/")

    payload = response.json()
    serialized_payload = str(payload).lower()

    assert "secret" not in serialized_payload
    assert "password" not in serialized_payload
    assert "database" not in serialized_payload


@pytest.mark.django_db
def test_readiness_endpoint_checks_database_and_cache(client: Client) -> None:
    response = client.get("/health/ready/")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "cache": "ok"},
    }


@pytest.mark.django_db
def test_readiness_endpoint_omits_sensitive_configuration(client: Client) -> None:
    response = client.get("/health/ready/")

    serialized_payload = str(response.json()).lower()
    assert "secret" not in serialized_payload
    assert "password" not in serialized_payload
    assert "postgres" not in serialized_payload
    assert "redis" not in serialized_payload

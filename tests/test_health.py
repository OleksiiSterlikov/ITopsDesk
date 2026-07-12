from __future__ import annotations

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

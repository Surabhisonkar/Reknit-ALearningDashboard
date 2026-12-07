import types

import pytest

from app.routes import health
from tests.helpers import new_id, put, vec

PROTECTED = [
    ("get", f"/v1/users/{new_id()}/concepts"),
    ("delete", f"/v1/users/{new_id()}"),
    ("delete", f"/v1/concepts/{new_id()}?user_id={new_id()}"),
    ("post", "/v1/related"),
    ("put", f"/v1/concepts/{new_id()}/embedding"),
]


@pytest.mark.parametrize("method, path", PROTECTED)
def test_every_v1_route_rejects_a_missing_key(anonymous_client, method, path):
    assert getattr(anonymous_client, method)(path).status_code == 401


@pytest.mark.parametrize("method, path", PROTECTED)
def test_every_v1_route_rejects_a_wrong_key(anonymous_client, method, path):
    response = getattr(anonymous_client, method)(path, headers={"X-Service-Key": "x" * 40})
    assert response.status_code == 401


def test_a_non_ascii_key_is_a_clean_401_not_a_crash(anonymous_client):
    response = anonymous_client.get(
        f"/v1/users/{new_id()}/concepts", headers={"X-Service-Key": "kéy".encode("latin-1")}
    )
    assert response.status_code == 401


def test_a_valid_key_is_accepted(client):
    assert client.get(f"/v1/users/{new_id()}/concepts").status_code == 200


def test_health_and_ready_need_no_key(anonymous_client):
    assert anonymous_client.get("/health").json() == {"status": "ok"}
    assert anonymous_client.get("/ready").json() == {"status": "ready"}


def test_ready_is_503_when_the_database_is_unreachable(anonymous_client, unreachable_database):
    response = anonymous_client.get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_liveness_does_not_depend_on_the_database(anonymous_client, unreachable_database):
    assert anonymous_client.get("/health").status_code == 200


def test_ready_is_503_when_the_configured_dimension_differs_from_the_column(
    anonymous_client, monkeypatch
):
    monkeypatch.setattr(health, "get_settings", lambda: types.SimpleNamespace(embedding_dim=9))

    response = anonymous_client.get("/ready")

    assert response.status_code == 503
    assert "dimension" in response.json()["reason"]


def test_database_outage_on_a_v1_call_is_503_not_a_crash(client, unreachable_database):
    response = client.get(f"/v1/users/{new_id()}/concepts")

    assert response.status_code == 503
    assert response.json() == {"detail": "database unavailable"}


def test_request_id_is_echoed_and_unsafe_ids_are_replaced(anonymous_client):
    echoed = anonymous_client.get("/health", headers={"X-Request-Id": "abc-123"})
    replaced = anonymous_client.get("/health", headers={"X-Request-Id": "bad id with spaces"})
    generated = anonymous_client.get("/health")

    assert echoed.headers["x-request-id"] == "abc-123"
    assert replaced.headers["x-request-id"] != "bad id with spaces"
    assert len(generated.headers["x-request-id"]) == 32


def test_upsert_through_the_api_leaves_no_trace_of_the_vector_in_logs(client, caplog):
    with caplog.at_level("DEBUG"):
        put(client, new_id(), new_id(), vec(0.123456))
    assert "0.123456" not in caplog.text

import pytest
from sqlalchemy import text

from tests.helpers import MODEL, new_id, put, vec


def row_count(db) -> int:
    return db.execute(text("SELECT count(*) FROM concept_embeddings")).scalar_one()


def test_upsert_is_idempotent_one_row_created_then_updated(client, db):
    concept, user = new_id(), new_id()

    first = put(client, concept, user, vec(0.1))
    second = put(client, concept, user, vec(0.2))
    third = put(client, concept, user, vec(0.2))

    assert [first.json()["status"], second.json()["status"], third.json()["status"]] == [
        "created",
        "updated",
        "updated",
    ]
    assert first.json()["concept_id"] == str(concept)
    assert row_count(db) == 1


def test_upsert_overwrites_the_stored_vector(client, db):
    concept, user = new_id(), new_id()
    put(client, concept, user, vec(0.1))
    put(client, concept, user, vec(0.5))

    stored = db.execute(
        text("SELECT embedding::text FROM concept_embeddings WHERE concept_id = :c"),
        {"c": concept},
    ).scalar_one()
    assert abs(float(stored.strip("[]").split(",")[0]) - 0.5) < 1e-6  # cos = 1 - 0.5


def test_upsert_for_a_concept_owned_by_another_user_is_409_and_changes_nothing(client, db):
    concept, owner, intruder = new_id(), new_id(), new_id()
    put(client, concept, owner, vec(0.1))
    before = db.execute(text("SELECT user_id, embedding::text FROM concept_embeddings")).one()

    response = put(client, concept, intruder, vec(0.9))

    assert response.status_code == 409
    db.expire_all()
    after = db.execute(text("SELECT user_id, embedding::text FROM concept_embeddings")).one()
    assert tuple(after) == tuple(before)
    assert row_count(db) == 1


EIGHT = "0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8"


@pytest.mark.parametrize(
    "embedding_json, model",
    [
        pytest.param("[0.1, 0.2, 0.3]", MODEL, id="too-few-values"),
        pytest.param(f"[{EIGHT},0.9]", MODEL, id="too-many-values"),
        pytest.param("[NaN,0.2,0.3,0.4,0.5,0.6,0.7,0.8]", MODEL, id="nan"),
        pytest.param("[Infinity,0.2,0.3,0.4,0.5,0.6,0.7,0.8]", MODEL, id="infinity"),
        pytest.param("[0,0,0,0,0,0,0,0]", MODEL, id="zero-vector"),
        pytest.param(f"[{EIGHT}]", "some-other-model", id="wrong-model"),
    ],
)
def test_invalid_embeddings_are_rejected_with_422_and_nothing_is_stored(
    client, db, embedding_json, model
):
    user = new_id()
    body = f'{{"user_id":"{user}","embedding":{embedding_json},"embedding_model":"{model}"}}'

    response = client.put(
        f"/v1/concepts/{new_id()}/embedding",
        content=body,
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert row_count(db) == 0


def test_validation_errors_do_not_echo_the_submitted_vector(client):
    response = put(client, new_id(), new_id(), [0.123456789] * 500)

    assert response.status_code == 422
    assert "0.123456789" not in response.text
    assert "input" not in response.json()["detail"][0]


def test_missing_fields_and_bad_ids_are_422(client):
    assert client.put(f"/v1/concepts/{new_id()}/embedding", json={}).status_code == 422
    assert client.put("/v1/concepts/not-a-uuid/embedding", json={}).status_code == 422

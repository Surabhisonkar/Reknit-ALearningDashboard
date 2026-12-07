from sqlalchemy import text

from tests.helpers import new_id, put, vec


def exists(db, concept_id) -> bool:
    db.expire_all()
    return (
        db.execute(
            text("SELECT 1 FROM concept_embeddings WHERE concept_id = :c"), {"c": concept_id}
        ).first()
        is not None
    )


def test_concept_delete_is_idempotent(client, db):
    concept, user = new_id(), new_id()
    put(client, concept, user, vec(0.1))

    first = client.delete(f"/v1/concepts/{concept}", params={"user_id": str(user)})
    second = client.delete(f"/v1/concepts/{concept}", params={"user_id": str(user)})

    assert first.status_code == second.status_code == 204
    assert first.content == b""
    assert not exists(db, concept)


def test_concept_delete_is_scoped_to_the_owner(client, db):
    concept, owner, stranger = new_id(), new_id(), new_id()
    put(client, concept, owner, vec(0.1))

    response = client.delete(f"/v1/concepts/{concept}", params={"user_id": str(stranger)})

    assert response.status_code == 204  # indistinguishable from "not found"
    assert exists(db, concept)


def test_concept_delete_requires_user_id(client):
    assert client.delete(f"/v1/concepts/{new_id()}").status_code == 422


def test_user_delete_removes_only_that_users_rows(client, db):
    leaving, staying = new_id(), new_id()
    for _ in range(3):
        put(client, new_id(), leaving, vec(0.1))
    keep = new_id()
    put(client, keep, staying, vec(0.1))

    response = client.delete(f"/v1/users/{leaving}")

    assert response.status_code == 200
    assert response.json() == {"deleted": 3}
    assert exists(db, keep)
    assert client.delete(f"/v1/users/{leaving}").json() == {"deleted": 0}  # idempotent


def test_listing_paginates_every_id_exactly_once_in_stable_order(client):
    user, other = new_id(), new_id()
    created = sorted(str(new_id()) for _ in range(5))
    for concept in created:
        put(client, concept, user, vec(0.1))
    put(client, new_id(), other, vec(0.1))  # must never show up

    collected, cursor, pages = [], None, 0
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = client.get(f"/v1/users/{user}/concepts", params=params).json()
        collected += page["concept_ids"]
        cursor, pages = page["next_cursor"], pages + 1
        if cursor is None:
            break

    assert collected == created
    assert pages == 3


def test_listing_an_unknown_user_is_empty_and_limit_is_validated(client):
    empty = client.get(f"/v1/users/{new_id()}/concepts").json()
    assert empty == {"concept_ids": [], "next_cursor": None}
    assert client.get(f"/v1/users/{new_id()}/concepts", params={"limit": 0}).status_code == 422

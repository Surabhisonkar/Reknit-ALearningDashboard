import math
import uuid

from fastapi.testclient import TestClient

from tests.conftest import DIM

MODEL = "gemini-embedding-001"


def vec(distance: float) -> list[float]:
    """A unit vector whose cosine distance to vec(0.0) is exactly `distance`.

    cos(theta) = 1 - distance, so the vector is (cos, sin, 0, ...).
    """
    cos = 1 - distance
    sin = math.sqrt(max(0.0, 1 - cos * cos))
    v = [0.0] * DIM
    v[0], v[1] = cos, sin
    return v


def put(client: TestClient, concept_id, user_id, embedding, model: str = MODEL):
    return client.put(
        f"/v1/concepts/{concept_id}/embedding",
        json={"user_id": str(user_id), "embedding": embedding, "embedding_model": model},
    )


def related(client: TestClient, concept_id, user_id, top_k: int = 5, max_distance: float = 0.35):
    return client.post(
        "/v1/related",
        json={
            "concept_id": str(concept_id),
            "user_id": str(user_id),
            "top_k": top_k,
            "max_distance": max_distance,
        },
    )


def related_ids(client: TestClient, concept_id, user_id, **kwargs) -> list[str]:
    response = related(client, concept_id, user_id, **kwargs)
    assert response.status_code == 200, response.text
    return [r["concept_id"] for r in response.json()["results"]]


def new_id() -> uuid.UUID:
    return uuid.uuid4()

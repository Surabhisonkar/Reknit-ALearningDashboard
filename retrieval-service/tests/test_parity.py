"""Ranking parity with the Java implementation.

`fixtures/parity.json` is consumed by this test (PostgreSQL / pgvector) and by a Java test
(`CosineSimilarity`). Both must reproduce `expected_order`, which was computed by the
independent reference function below, so neither implementation is grading itself.
"""

import json
import math
from pathlib import Path

import pytest

from tests.helpers import put, related

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "parity.json").read_text())
USER = "11111111-1111-4111-8111-111111111111"


def reference_distance(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return 1 - dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def test_fixture_is_consistent_with_the_reference_function():
    query = FIXTURE["query"]
    scored = sorted(
        (reference_distance(query, c["vector"]), c["id"]) for c in FIXTURE["candidates"]
    )
    inside = [(d, i) for d, i in scored if d <= FIXTURE["max_distance"]]

    assert [i for _, i in inside] == FIXTURE["expected_order"]
    for distance, concept_id in inside:
        assert distance == pytest.approx(
            FIXTURE["expected_distances"][concept_id], abs=FIXTURE["tolerance"]
        )


def test_pgvector_ranking_matches_the_fixture(client):
    assert len(FIXTURE["query"]) == FIXTURE["dim"] == 8
    put(client, FIXTURE["query_id"], USER, FIXTURE["query"])
    for candidate in FIXTURE["candidates"]:
        assert put(client, candidate["id"], USER, candidate["vector"]).status_code == 200

    response = related(
        client, FIXTURE["query_id"], USER, top_k=20, max_distance=FIXTURE["max_distance"]
    )

    results = response.json()["results"]
    assert [r["concept_id"] for r in results] == FIXTURE["expected_order"]
    for r in results:
        assert r["distance"] == pytest.approx(
            FIXTURE["expected_distances"][r["concept_id"]], abs=FIXTURE["tolerance"]
        )

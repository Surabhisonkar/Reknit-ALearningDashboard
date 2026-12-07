import pytest

from tests.helpers import new_id, put, related, related_ids, vec


@pytest.fixture
def library(client):
    """One user's concepts at known distances from `source`, plus another tenant's twin."""
    user, other_user = new_id(), new_id()
    ids = {name: new_id() for name in ("source", "a", "b", "c", "far", "twin")}
    put(client, ids["source"], user, vec(0.0))
    put(client, ids["a"], user, vec(0.10))
    put(client, ids["b"], user, vec(0.20))
    put(client, ids["c"], user, vec(0.30))
    put(client, ids["far"], user, vec(0.60))
    put(client, ids["twin"], other_user, vec(0.0))  # identical vector, different tenant
    return {"user": user, "other_user": other_user, **ids}


def test_results_are_nearest_first_within_threshold_excluding_self_and_other_tenants(
    client, library
):
    ids = related_ids(client, library["source"], library["user"])

    assert ids == [str(library["a"]), str(library["b"]), str(library["c"])]


def test_distances_are_cosine_distances(client, library):
    results = related(client, library["source"], library["user"]).json()["results"]

    assert [round(r["distance"], 4) for r in results] == [0.10, 0.20, 0.30]


def test_top_k_limits_the_result_count_keeping_the_closest(client, library):
    ids = related_ids(client, library["source"], library["user"], top_k=2)

    assert ids == [str(library["a"]), str(library["b"])]


def test_threshold_is_inclusive(client, library):
    all_results = related(client, library["source"], library["user"], max_distance=2).json()
    exact = next(
        r["distance"] for r in all_results["results"] if r["concept_id"] == str(library["c"])
    )

    at_boundary = related_ids(client, library["source"], library["user"], max_distance=exact)
    just_below = related_ids(client, library["source"], library["user"], max_distance=exact - 1e-6)

    assert str(library["c"]) in at_boundary
    assert str(library["c"]) not in just_below


def test_wider_threshold_admits_farther_concepts(client, library):
    ids = related_ids(client, library["source"], library["user"], max_distance=0.7)

    assert str(library["far"]) in ids


def test_equal_distances_are_ordered_by_concept_id(client, library):
    first, second = sorted([new_id(), new_id()], key=str)
    put(client, second, library["user"], vec(0.15))
    put(client, first, library["user"], vec(0.15))

    ids = related_ids(client, library["source"], library["user"], top_k=20)

    assert ids.index(str(first)) < ids.index(str(second))


def test_tenant_isolation_both_directions(client, library):
    # The other tenant's twin must not appear for this user ...
    assert str(library["twin"]) not in related_ids(
        client, library["source"], library["user"], max_distance=2
    )
    # ... this user's concepts must not appear for the other tenant ...
    assert related_ids(client, library["twin"], library["other_user"], max_distance=2) == []
    # ... and asking about someone else's concept reveals nothing, not even that it exists.
    leaked = related(client, library["source"], library["other_user"]).json()
    assert leaked == {"source_indexed": False, "results": []}


def test_unindexed_source_is_reported_not_silently_empty(client, library):
    response = related(client, new_id(), library["user"])

    assert response.status_code == 200
    assert response.json() == {"source_indexed": False, "results": []}


def test_indexed_source_with_no_neighbours_is_distinguishable_from_unindexed(client):
    lonely, user = new_id(), new_id()
    put(client, lonely, user, vec(0.0))

    assert related(client, lonely, user).json() == {"source_indexed": True, "results": []}


def test_reindexing_a_concept_changes_what_is_related(client, library):
    assert str(library["far"]) not in related_ids(client, library["source"], library["user"])

    put(client, library["far"], library["user"], vec(0.05))  # the concept was edited

    assert related_ids(client, library["source"], library["user"])[0] == str(library["far"])


@pytest.mark.parametrize(
    "top_k, max_distance",
    [(0, 0.3), (21, 0.3), (3, -0.1), (3, 2.5)],
)
def test_out_of_range_parameters_are_422(client, top_k, max_distance):
    response = client.post(
        "/v1/related",
        json={
            "concept_id": str(new_id()),
            "user_id": str(new_id()),
            "top_k": top_k,
            "max_distance": max_distance,
        },
    )
    assert response.status_code == 422

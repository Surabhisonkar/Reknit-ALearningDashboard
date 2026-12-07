"""End-to-end check of a running service. Exits non-zero on the first failed expectation.

Uses fresh random ids and removes its own data, so it is safe to run repeatedly and against
a database that holds other data.

    python scripts/smoke.py
"""

import sys
import uuid

from _common import Api, vector_at_distance

api = Api()
failures: list[str] = []


def check(label: str, condition: bool, detail: object = "") -> None:
    print(f"{'PASS' if condition else 'FAIL'}  {label}" + ("" if condition else f"   {detail}"))
    if not condition:
        failures.append(label)


def ids(body) -> list[str]:
    return [hit["concept_id"] for hit in body["results"]]


user, other = uuid.uuid4(), uuid.uuid4()
source, near, far, foreign = (uuid.uuid4() for _ in range(4))

try:
    check("GET /health", api.call("GET", "/health", auth=False)[0] == 200)
    status, body = api.call("GET", "/ready", auth=False)
    check("GET /ready", status == 200, body)
    if status != 200:
        sys.exit(f"Service at {api.base_url} is not ready; stopping.")
    check(
        "v1 route without key is 401",
        api.call("GET", f"/v1/users/{user}/concepts", auth=False)[0] == 401,
    )

    d = api.dim
    check("PUT source", api.put_embedding(source, user, vector_at_distance(d, 0.0))[0] == 200)
    check(
        "PUT near (distance 0.10)",
        api.put_embedding(near, user, vector_at_distance(d, 0.10))[0] == 200,
    )
    check(
        "PUT far (distance 0.60)",
        api.put_embedding(far, user, vector_at_distance(d, 0.60))[0] == 200,
    )
    check(
        "PUT other tenant, identical vector",
        api.put_embedding(foreign, other, vector_at_distance(d, 0.0))[0] == 200,
    )
    check("PUT wrong dimension is 422", api.put_embedding(uuid.uuid4(), user, [0.1, 0.2])[0] == 422)

    status, body = api.related(source, user)
    check(
        "related: nearest only, far and other tenant excluded",
        status == 200 and ids(body) == [str(near)],
        body,
    )
    check("related: source_indexed is true", body["source_indexed"] is True)
    status, body = api.related(source, user, max_distance=0.7)
    check("related: wider threshold admits far", ids(body) == [str(near), str(far)], body)
    status, body = api.related(uuid.uuid4(), user)
    check(
        "related: unknown concept reports source_indexed=false",
        body == {"source_indexed": False, "results": []},
        body,
    )

    status, _ = api.call("DELETE", f"/v1/concepts/{near}?user_id={user}")
    check("DELETE concept is 204", status == 204)
    check(
        "deleted concept no longer related",
        ids(api.related(source, user, max_distance=0.7)[1]) == [str(far)],
    )

    status, body = api.call("DELETE", f"/v1/users/{user}")
    check("DELETE user removes the rest", status == 200 and body == {"deleted": 2}, body)
finally:
    # Leave nothing behind, even after a failure.
    api.call("DELETE", f"/v1/users/{user}")
    api.call("DELETE", f"/v1/users/{other}")

if failures:
    sys.exit(f"\n{len(failures)} check(s) failed")
print("\nAll checks passed.")

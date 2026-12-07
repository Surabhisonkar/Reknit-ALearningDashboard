"""Load demo data so the service can be tried in a minute.

Two users, a few concepts each, grouped into topics. Vectors are synthetic (a topic centre
plus noise), so concepts of the same topic are close and different topics are far apart.
The service stores no titles, so this script keeps the id -> title mapping and prints it.
Ids and vectors are deterministic: running it twice changes nothing.

    python scripts/seed.py
    docker compose exec api python scripts/seed.py
"""

import math
import random
import uuid

from _common import Api

NAMESPACE = uuid.UUID("6f1c2a54-0000-4000-8000-0000000000aa")

LIBRARIES = {
    "alice": {
        "Networking": [
            "TCP three-way handshake",
            "DNS resolution",
            "TLS handshake",
            "HTTP/2 multiplexing",
        ],
        "Databases": ["B-tree indexes", "MVCC and transactions", "Query planner basics"],
    },
    "bob": {
        "Biology": ["Photosynthesis", "Krebs cycle", "Mitosis vs meiosis"],
        "Astronomy": ["Stellar nucleosynthesis", "Doppler redshift"],
    },
}


def gaussian_unit(rng: random.Random, dim: int) -> list[float]:
    v = [rng.gauss(0, 1) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in v))
    return [x / norm for x in v]


def concept_vector(user: str, topic: str, title: str, dim: int) -> list[float]:
    centre = gaussian_unit(random.Random(f"{user}/{topic}"), dim)
    rng = random.Random(f"{user}/{topic}/{title}")
    spread = 0.3 + 0.4 * rng.random()  # how far this concept sits from its topic centre
    noise = gaussian_unit(rng, dim)
    return [c + spread * n for c, n in zip(centre, noise, strict=True)]


def main() -> None:
    api = Api()
    status, _ = api.call("GET", "/ready", auth=False)
    if status != 200:
        raise SystemExit(f"Service at {api.base_url} is not ready (HTTP {status}).")

    titles: dict[str, str] = {}
    users: dict[str, uuid.UUID] = {}
    for user, topics in LIBRARIES.items():
        users[user] = uuid.uuid5(NAMESPACE, user)
        for topic, concepts in topics.items():
            for title in concepts:
                concept_id = uuid.uuid5(users[user], title)
                titles[str(concept_id)] = f"{title}  [{topic}]"
                status, body = api.put_embedding(
                    concept_id, users[user], concept_vector(user, topic, title, api.dim)
                )
                if status != 200:
                    raise SystemExit(f"Upsert failed for '{title}': HTTP {status} {body}")

    print(f"Seeded {len(titles)} concepts for {len(users)} users into {api.base_url}\n")
    for user, user_id in users.items():
        print(f"user {user}: {user_id}")
    print()

    demo_title = "TCP three-way handshake"
    demo_id = uuid.uuid5(users["alice"], demo_title)
    _, body = api.related(demo_id, users["alice"], top_k=5, max_distance=0.35)
    print(f"related to '{demo_title}' (alice, max_distance 0.35):")
    for hit in body["results"]:
        print(f"  {hit['distance']:.3f}  {titles[hit['concept_id']]}")
    print(f"\nTry it yourself:\n  concept_id = {demo_id}\n  user_id    = {users['alice']}")


if __name__ == "__main__":
    main()

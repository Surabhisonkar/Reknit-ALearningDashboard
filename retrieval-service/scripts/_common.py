"""Helpers shared by the demo scripts. Standard library only, so the scripts run anywhere
(host, CI, or inside the container) without installing anything."""

import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parent.parent


def _env_file_values() -> dict[str, str]:
    path = SERVICE_DIR / ".env"
    values: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip("'\"")
    return values


def setting(name: str, default: str | None = None) -> str:
    """Environment variable first, then ./.env, then the default."""
    value = os.environ.get(name) or _env_file_values().get(name) or default
    if value is None:
        raise SystemExit(f"{name} is not set (export it or put it in .env)")
    return value


class Api:
    def __init__(self) -> None:
        port = setting("API_PORT", "8000")
        self.base_url = setting("BASE_URL", f"http://localhost:{port}").rstrip("/")
        self.key = setting("SERVICE_API_KEY")
        self.dim = int(setting("EMBEDDING_DIM", "3072"))
        self.model = setting("EMBEDDING_MODEL", "gemini-embedding-001")

    def call(self, method: str, path: str, body: dict | None = None, *, auth: bool = True):
        """Returns (status_code, parsed_json_or_None)."""
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["X-Service-Key"] = self.key
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw, status = response.read(), response.status
        except urllib.error.HTTPError as error:
            raw, status = error.read(), error.code
        return status, (json.loads(raw) if raw else None)

    def put_embedding(self, concept_id, user_id, vector):
        return self.call(
            "PUT",
            f"/v1/concepts/{concept_id}/embedding",
            {"user_id": str(user_id), "embedding": vector, "embedding_model": self.model},
        )

    def related(self, concept_id, user_id, top_k=5, max_distance=0.35):
        return self.call(
            "POST",
            "/v1/related",
            {
                "concept_id": str(concept_id),
                "user_id": str(user_id),
                "top_k": top_k,
                "max_distance": max_distance,
            },
        )


def vector_at_distance(dim: int, distance: float) -> list[float]:
    """A unit vector whose cosine distance to vector_at_distance(dim, 0) is `distance`."""
    cos = 1 - distance
    vector = [0.0] * dim
    vector[0], vector[1] = cos, math.sqrt(max(0.0, 1 - cos * cos))
    return vector

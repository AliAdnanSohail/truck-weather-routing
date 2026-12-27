"""Place search via Photon (https://photon.komoot.io), built on OpenStreetMap."""

from __future__ import annotations

import hashlib

import httpx
from django.conf import settings
from django.core.cache import cache

from ..models import Place
from .http import get_json

CACHE_SECONDS = 24 * 60 * 60


class PhotonClient:
    def __init__(self, client: httpx.Client, base_url: str | None = None) -> None:
        self._client = client
        self._base_url = (base_url or settings.PHOTON_BASE_URL).rstrip("/")

    def search(self, query: str, limit: int = 6) -> list[Place]:
        """Places matching free text, best match first."""
        query = " ".join(query.split())
        digest = hashlib.sha1(query.lower().encode()).hexdigest()
        key = f"geo:{limit}:{digest}"
        cached = cache.get(key)
        if cached is not None:
            return cached

        _, payload = get_json(
            self._client,
            f"{self._base_url}/api/",
            {"q": query, "limit": limit, "lang": "en"},
            provider="The place search service",
        )
        places: list[Place] = []
        seen: set[str] = set()
        for feature in payload.get("features", []):
            lon, lat = feature["geometry"]["coordinates"][:2]
            label = _label(feature.get("properties", {}))
            if label and label not in seen:
                seen.add(label)
                places.append(Place(lat=lat, lon=lon, label=label))
        cache.set(key, places, CACHE_SECONDS)
        return places


def _label(props: dict) -> str:
    """Build "Name, City, State, Country" without repeating parts."""
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    country = props.get("countrycode") or props.get("country")
    parts = [props.get("name"), street, props.get("city"), props.get("state"), country]
    unique: list[str] = []
    for part in parts:
        if part and part not in unique:
            unique.append(part)
    return ", ".join(unique)

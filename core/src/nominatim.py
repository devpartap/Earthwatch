"""User-triggered Nominatim searches for the single-process preview."""

import asyncio
import time

import httpx
from pydantic import BaseModel, Field, TypeAdapter

PUBLIC_URL = "https://nominatim.openstreetmap.org/search"
ATTRIBUTION = "© OpenStreetMap contributors · https://www.openstreetmap.org/copyright"


class Place(BaseModel):
    display_name: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    category: str
    type: str
    address: dict[str, str]

    @property
    def is_waterbody(self) -> bool:
        return (self.category, self.type) in {
            ("natural", "water"), ("landuse", "reservoir"),
            ("water", "lake"), ("water", "reservoir"), ("water", "lagoon"),
        }


class Geocoder:
    def __init__(self, url: str):
        self.url = url
        self.lock = asyncio.Lock()
        self.next_request = 0.0
        self.cache: dict[tuple[str, bool], list[Place]] = {}

    async def search(self, query: str, india_only: bool) -> tuple[list[Place], bool]:
        key = (query.casefold(), india_only)
        async with self.lock:
            if key in self.cache:
                return self.cache[key], True
            delay = self.next_request - time.monotonic()
            if delay > 1:
                raise httpx.HTTPError("Geocoder cooling down")
            if delay > 0:
                await asyncio.sleep(delay)

            params = dict(q=query, format="jsonv2", addressdetails=1, limit=5)
            if india_only:
                params["countrycodes"] = "in"
            headers = {
                "User-Agent": "EarthWatch/0.1 (satellite water investigation preview)",
                "Accept-Language": "en",
            }
            try:
                async with httpx.AsyncClient(timeout=8) as client:
                    response = await client.get(self.url, params=params, headers=headers)
            finally:
                self.next_request = time.monotonic() + 1
            if response.status_code in (429, 503):
                retry = response.headers.get("Retry-After", "")
                seconds = int(retry) if retry.isdecimal() and len(retry) < 10 else 60
                self.next_request = time.monotonic() + max(seconds, 60)
            response.raise_for_status()
            places = TypeAdapter(list[Place]).validate_json(response.content)
            if len(self.cache) >= 512:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = places
            return places, False

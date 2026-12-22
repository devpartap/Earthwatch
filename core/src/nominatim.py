"""User-triggered Nominatim searches for the single-process preview."""

import asyncio
import time
from math import cos, radians
from typing import Literal

import httpx
from pydantic import BaseModel, Field, TypeAdapter

PUBLIC_URL = "https://nominatim.openstreetmap.org/search"
ATTRIBUTION = "© OpenStreetMap contributors · https://www.openstreetmap.org/copyright"


PlaceKind = Literal["waterbody", "city", "district", "forest", "park"]


class Place(BaseModel):
    display_name: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    category: str
    type: str
    address: dict[str, str]

    addresstype: str = ""
    osm_type: str = ""
    boundingbox: tuple[float, float, float, float] | None = None

    def feature_bounds(self) -> tuple[float, float, float, float] | None:
        # A node's display extent does not describe a mapped feature.
        return None if self.osm_type == "node" else self.boundingbox

    def matches(self, kind: PlaceKind) -> bool:
        if kind == "city":
            return ((self.category == "place" and self.type in {"city", "town"})
                    or (self.category == "boundary" and self.type == "administrative"
                        and self.addresstype in {"city", "town", "municipality"}))
        if kind == "district":
            return (self.category == "boundary" and self.type == "administrative"
                    and self.addresstype in {"district", "state_district", "county"})
        if kind in {"forest", "park"}:
            return (self.category, self.type) in {
                ("boundary", "national_park"), ("boundary", "protected_area"),
                ("leisure", "nature_reserve"), ("leisure", "park"),
                ("landuse", "forest"), ("natural", "wood"),
            }

        return (self.category, self.type) in {
            ("natural", "water"), ("landuse", "reservoir"),
            ("water", "lake"), ("water", "reservoir"), ("water", "lagoon"),
        }

    def exceeds_span(self) -> bool:
        if not self.boundingbox:
            return False
        south, north, west, east = self.boundingbox
        width = (east - west) * cos(radians(self.lat))
        return max(north - south, width) * 111.32 > 150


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

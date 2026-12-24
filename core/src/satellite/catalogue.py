"""Bounded Earth Search metadata checks for the preview camera point."""

import asyncio
from datetime import datetime

import httpx

SEARCH = "https://earth-search.aws.element84.com/v1/search"
# The collection's temporal extent starts on 2015-06-27. Local coverage varies.
FIRST_FULL_YEAR = 2016


async def missing_quarters(lon: float, lat: float, first: int, last: int) -> list[str]:
    missing = {f"{year} Q{q}" for year in range(first, last + 1) for q in range(1, 5)}
    query = {
        "collections": ["sentinel-2-l2a"],
        "intersects": {"type": "Point", "coordinates": [lon, lat]},
        "datetime": f"{first}-01-01T00:00:00Z/{last}-12-31T23:59:59.999Z",
        "fields": {"include": ["properties.datetime"], "exclude": ["assets", "links", "geometry"]},
        "limit": 1000,
    }
    retry_available = True
    async with asyncio.timeout(15), httpx.AsyncClient() as client:
        for _ in range(4):
            try:
                response = await client.post(SEARCH, json=query)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if not retry_available:
                    raise
                retry_available = False
                response = await client.post(SEARCH, json=query)
            response.raise_for_status()
            page = response.json()
            for scene in page["features"]:
                when = datetime.fromisoformat(scene["properties"]["datetime"])
                missing.discard(f"{when.year} Q{(when.month - 1) // 3 + 1}")
            if not missing:
                return []
            link = next((link for link in page["links"] if link["rel"] == "next"), None)
            if link is None:
                return sorted(missing)
            # Only copy the cursor. Keep the endpoint, collection and point fixed.
            query["next"] = link["body"]["next"]
    raise ValueError("Incomplete catalogue search")

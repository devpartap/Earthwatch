import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from satellite.catalogue import SEARCH, missing_quarters


def page(months, more=False):
    return httpx.Response(200, request=httpx.Request("POST", SEARCH), json={
        "features": [{"properties": {"datetime": f"2019-{m:02d}-01T12:00:00Z"}} for m in months],
        "links": [{"rel": "next", "href": "https://other.invalid", "body": {"next": "cursor"}}]
                 if more else [],
    })


def test_search_keeps_point_and_dates_across_pages(monkeypatch):
    post = AsyncMock(side_effect=[page([12, 10, 7], True), page([4, 1])])
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert asyncio.run(missing_quarters(77, 11, 2019, 2019)) == []
    assert post.await_count == 2
    assert post.await_args.args == (SEARCH,)
    query = post.await_args.kwargs["json"]
    assert query["collections"] == ["sentinel-2-l2a"]
    assert query["intersects"] == {"type": "Point", "coordinates": [77, 11]}
    assert query["datetime"].startswith("2019-01-01T00:00:00Z/2019-12-31")
    assert query["next"] == "cursor"


def test_interior_gap(monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient, "post", AsyncMock(return_value=page([1, 3, 7, 12])))
    assert asyncio.run(missing_quarters(77, 11, 2019, 2019)) == ["2019 Q2"]


def test_page_limit_is_inconclusive(monkeypatch):
    post = AsyncMock(return_value=page([1], True))
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(ValueError):
        asyncio.run(missing_quarters(77, 11, 2019, 2019))
    assert post.await_count == 4


def test_connect_timeout_retries_current_page(monkeypatch):
    post = AsyncMock(side_effect=[page([12, 7], True), httpx.ConnectTimeout("slow"), page([4, 1])])
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert asyncio.run(missing_quarters(77, 11, 2019, 2019)) == []
    assert post.await_count == 3
    assert post.await_args.kwargs["json"]["next"] == "cursor"


def test_only_one_connection_retry_across_pages(monkeypatch):
    post = AsyncMock(side_effect=[httpx.ConnectError("offline"), page([1], True), httpx.ConnectTimeout("slow")])
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(httpx.ConnectTimeout):
        asyncio.run(missing_quarters(77, 11, 2019, 2019))
    assert post.await_count == 3

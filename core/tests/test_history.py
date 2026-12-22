import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api
import history
import preflight
from execution import Finding

args = {
    "latitude": 34.09722,
    "longitude": 74.86278,
    "side_meters": 100,
    "first_year": 2021,
    "last_year": 2022,
}
client = TestClient(api.app)


def events(**changes):
    response = client.post("/api/v1/water-series", json=args | changes)
    return [json.loads(s[6:]) for s in response.text.splitlines() if s]


@pytest.mark.parametrize(
    "change",
    [
        {"first_year": 2016, "last_year": 2022},
        {"last_year": 2020},
        {"first_year": True},
    ],
)
def test_invalid(change):
    assert client.post("/api/v1/water-series", json=args | change).status_code == 422


def test_worldwide_history(monkeypatch):
    location = dict(latitude=-33.86, longitude=151.21)
    monkeypatch.setattr(history, "covering_scenes", lambda *args, **kwargs: [])
    monkeypatch.setenv("INDIA_ONLY", "true")
    assert "India" in events(**location)[0]["message"]
    monkeypatch.setenv("INDIA_ONLY", "false")
    frames = events(**location)
    assert frames[0]["type"] == "started" and frames[0]["epsg"] == 32756
    assert frames[-1]["type"] == "complete"


def test_budget():
    assert events(side_meters=50000)[0]["type"] == "error"


def tile(day, x, key):
    return {
        "id": key,
        "properties": {
            "datetime": str(day),
            "eo:cloud_cover": 1,
            "sat:relative_orbit": 1,
        },
        "assets": {
            "green": {"proj:shape": [20, 20], "proj:transform": [10, 0, x, 0, -10, 200]}
        },
    }


def band(reads, scene, name, epsg, extent):
    a, b, c, d = extent
    return np.full(
        ((d - b) // 10, (c - a) // 10),
        {"green": 2, "nir": 1, "scl": 6}[name],
        dtype="float32",
    )


def test_overlap(monkeypatch):
    monkeypatch.setattr(history, "read_band", band)
    tiles = [tile("", 0, "a"), tile("", 100, "b"), tile("", 100, "c")]
    index, ids = history.mosaic(
        history.Reads(), tiles, 32643, (0, 0, 300, 200), np.ones((20, 30), bool)
    )
    assert ids == ["a", "b"]
    assert (index > 0).sum() == 600


@pytest.mark.parametrize("wrong", ["year", "citation", None])
def test_resume(monkeypatch, wrong):
    calls = []

    def scenes(reads, bbox, start, end, epsg, extent, partial):
        calls.append(start)
        if len(calls) == 2:
            raise OSError()
        return [tile(start, 0, "a"), tile(start.replace(day=20), 0, "b")]

    def mosaic(reads, tiles, epsg, extent, inside):
        value = 1 if tiles[0]["properties"]["datetime"].startswith("2022") else -1
        return np.where(inside, value, np.nan), ["synthetic"]

    async def model(*args):
        return Finding(
            action="minimum",
            year=2022 if wrong == "year" else 2021,
            mean_km2=0,
            citations=[] if wrong == "citation" else [f"2021Q{i}" for i in range(1, 5)],
        )

    monkeypatch.setattr(preflight, "API_KEY", "test")
    monkeypatch.setattr(preflight, "interpret", model)
    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "mosaic", mosaic)
    first = events()
    assert [e["type"] for e in first] == ["started", "quarter", "error"]
    token = first[0]["token"]
    assert events(resume=token, side_meters=120)[0]["type"] == "error"
    rest = events(resume=token)
    assert rest[0]["rows"][0]["day"] == "2021-01-20"
    assert len(calls) == 9
    assert rest[-1]["minima"] == [2021]
    assert rest[-1]["verified"] == (wrong is None)


def test_matching():
    job = history.History(history.WaterSeries(**args))
    job.rows = [{"year": 2021 + i // 4} for i in range(8)]
    valid = np.packbits(job.inside)
    job.masks = {i: (valid, valid) for i in range(8)}
    assert job.compare()["minima"] == [2021, 2022]
    assert job.compare()["largest_change_quarter"] is None
    job.masks[4] = (valid, np.zeros_like(valid))
    assert job.compare()["quarter_change_km2"] == {1: -job.total / 10000, 2: 0, 3: 0, 4: 0}
    assert job.compare()["largest_change_quarter"] == 1
    del job.masks[0]
    assert 1 not in job.compare()["quarter_change_km2"]
    assert job.compare()["quarters"] == [2, 3, 4]
    assert job.compare()["minima"] == []
    job.masks[1] = (np.zeros_like(valid), valid)
    assert job.compare()["means"] == {}
    assert job.compare()["quarter_change_km2"] == {}


def test_coverage_beats_midpoint(monkeypatch):
    job = history.History(history.WaterSeries(**args))
    candidates = [tile("2021-02-15", 0, "near"), tile("2021-03-10", 0, "clear")]
    monkeypatch.setattr(history, "covering_scenes", lambda *a, **kw: candidates)

    def mosaic(reads, tiles, epsg, extent, inside):
        scene = tiles[0]["id"]
        index = np.where(inside, 0.5, np.nan)
        if scene == "near":
            index[: len(index) // 2] = np.nan
        return index, [scene]

    monkeypatch.setattr(history, "mosaic", mosaic)
    row = job.sample()
    assert row["scenes"] == ["clear"]
    assert row["rejected"][0]["scenes"] == ["near"]
    assert row["pixels"] == job.total


def test_near_deadline_stops_before_network(monkeypatch):
    def sample(job):
        job.reads.deadline = api.monotonic() + 0.026
        job.reads.fetch_range("unused", 0, 1)

    monkeypatch.setattr(history.History, "sample", sample)
    error = events()[-1]
    assert error["type"] == "error"
    assert error["retryable"] is False
    assert "Time limit" in error["message"]

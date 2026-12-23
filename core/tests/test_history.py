import asyncio
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api
from analysis import history
from investigation import preflight
from investigation.execution import Finding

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
    index, ids, excluded = history.mosaic(
        history.Reads(), tiles, 32643, (0, 0, 300, 200), np.ones((20, 30), bool)
    )
    assert not excluded
    assert ids == ["a", "b"]
    assert (index > 0).sum() == 600


@pytest.mark.parametrize("wrong", ["year", "citation", None])
def test_resume(monkeypatch, wrong):
    calls = []

    def scenes(reads, bbox, start, end, epsg, extent, partial):
        reads.downloaded += 123
        calls.append(start)
        if len(calls) == 2:
            raise OSError()
        return [tile(start, 0, "a"), tile(start.replace(day=20), 0, "b")]

    def mosaic(reads, tiles, epsg, extent, inside, analysis):
        value = 1 if tiles[0]["properties"]["datetime"].startswith("2022") else 0
        return np.where(inside, value, 255), ["synthetic"], {}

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
    assert first[-1]["downloaded_bytes"] == rest[0]["downloaded_bytes"] == 246
    assert rest[-1]["downloaded_bytes"] == 9 * 123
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
    assert job.compare()["quarters"] == [3, 4]
    job.masks.clear()
    assert job.compare()["means"] == {}
    assert job.compare()["quarter_change_km2"] == {}


def test_coverage_beats_midpoint(monkeypatch):
    job = history.History(history.WaterSeries(**args))
    candidates = [tile("2021-02-15", 0, "near"), tile("2021-03-10", 0, "clear")]
    monkeypatch.setattr(history, "covering_scenes", lambda *a, **kw: candidates)

    def mosaic(reads, tiles, epsg, extent, inside, analysis):
        scene = tiles[0]["id"]
        index = np.where(inside, 1, 255)
        if scene == "near":
            index[: len(index) // 2] = 255
        return index, [scene], {}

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


@pytest.mark.parametrize("analysis", ["vegetation", "combined"])
def test_green_history(monkeypatch, analysis):
    seen = set()

    def scenes(reads, bbox, start, end, epsg, extent, partial):
        left, bottom, right, top = extent
        item = tile(start, left, str(start))
        item["assets"]["green"]["proj:transform"][-1] = top
        return [item]

    def read(reads, scene, name, epsg, extent):
        seen.add(name)
        early = scene["id"].startswith("2021")
        values = dict(nir=.2, scl=4, red=.2 if early else .05, green=.3 if early else .1)
        a, b, c, d = extent
        return np.full(((d - b) // 10, (c - a) // 10), values[name])

    monkeypatch.setattr(history, "read_band", read)
    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(preflight, "API_KEY", None)
    frames = events(analysis=analysis)
    report = frames[-1]
    full = frames[0]["total"] / 10000
    assert report["analysis"] == analysis
    assert frames[1]["row"]["green_km2"] == 0
    assert frames[5]["row"]["green_km2"] == full
    if analysis == "combined":
        assert seen == {"red", "green", "nir", "scl"}
        assert report["green_means"] == {"2021": 0, "2022": full}
        assert report["comparisons"]["0"]["water_to_green"] is None
        assert report["comparisons"]["4"]["water_to_green"] == 0
        change = report["transitions"]["1"]
        assert change["km2"] == full and change["share"] == 1
        assert change["image"].startswith("data:image/png;base64,")
    else:
        assert seen == {"red", "nir", "scl"}
        assert report["means"] == {"2021": 0, "2022": full}
        assert not report["transitions"]


@pytest.mark.parametrize("latest", [2023, 2024])
def test_endpoint_history_resumes_without_intermediate_years(monkeypatch, latest):
    dates = []
    interrupted = False

    def scenes(reads, bbox, start, end, epsg, extent, partial):
        nonlocal interrupted
        if len(dates) == 3 and not interrupted:
            interrupted = True
            raise OSError()
        dates.append((start.year, start.month))
        return [tile(start, 0, str(start))]

    def mosaic(reads, tiles, epsg, extent, inside, analysis):
        code = 2 if dates[-1][0] == latest else 0
        return np.where(inside, code, 255), [tiles[0]["id"]], {}

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "mosaic", mosaic)
    monkeypatch.setattr(preflight, "API_KEY", None)
    request = dict(first_year=2020, last_year=latest, analysis="vegetation", endpoints_only=True)
    first = events(**request)
    assert len(first) == 5 and first[-1]["type"] == "error"
    request["resume"] = first[0]["token"]
    assert events(**(request | {"endpoints_only": False}))[0]["type"] == "error"
    rest = events(**request)
    assert len(rest[0]["rows"]) == 3
    assert dates == [(year, month) for year in (2020, latest) for month in (1, 4, 7, 10)]
    assert rest[-1]["mean_change_km2"] == first[0]["total"] / 10000
    assert set(rest[-1]["means"]) == {"2020", str(latest)}


def test_mumbai_pair_partial_coverage():
    job = history.History(history.WaterSeries(
        latitude=19.076, longitude=72.8777, side_meters=100, analysis="vegetation",
        first_year=2020, last_year=2025, endpoints_only=True,
    ))
    job.rows = [{"year": year} for year in job.request.years for _ in range(4)]
    assert job.total == 100
    full = np.packbits(job.inside)
    job.masks = {i: (full, full if i >= 4 else np.zeros_like(full)) for i in range(8)}

    def obscure(i, start, stop):
        valid = job.inside.copy()
        valid.flat[np.flatnonzero(valid)[start:stop]] = False
        job.masks[i] = (np.packbits(valid), job.masks[i][1])

    obscure(2, 0, 20)
    assert job.compare()["quarters"] == [1, 2, 3, 4]
    obscure(2, 0, 21)
    result = job.compare()
    assert result["quarter_pixels"][3] == 79
    assert result["quarters"] == [1, 2, 4]
    assert result["mean_change_km2"] == 0.01
    assert result["minima"] == []
    assert set(result["matched"]) == {0, 1, 3, 4, 5, 7}

    # Each season passes separately, but their missing cells differ.
    obscure(2, 0, 15)
    obscure(0, 15, 25)
    result = job.compare()
    assert result["quarters"] == [1, 2, 4]
    assert result["common_pixels"] == 90


def test_cloud_exclusions_after_overlap(monkeypatch):
    def cloudy(reads, scene, name, epsg, extent):
        values = band(reads, scene, name, epsg, extent)
        if scene["id"] == "a" and name == "scl":
            values[:] = 9
            values[0] = 3
        return values

    monkeypatch.setattr(history, "read_band", cloudy)
    _, _, excluded = history.mosaic(
        history.Reads(), [tile("", 0, "a"), tile("", 100, "b")],
        32643, (0, 0, 300, 200), np.ones((20, 30), bool),
    )
    assert excluded == {"cloud or cirrus": 190, "cloud shadow": 10}


@pytest.mark.parametrize("analysis", ["vegetation", "water", "combined"])
@pytest.mark.parametrize("pair", [True, False])
def test_pair_preview(monkeypatch, analysis, pair):
    job = history.History(history.WaterSeries(**(args | {"last_year": 2024}), endpoints_only=pair, analysis=analysis))
    job.expires = api.monotonic() + 60
    job.result = {"quarters": [2]}
    token = "a" * 32
    monkeypatch.setitem(api.histories, token, job)
    path = "/api/v1/water-series/preview"
    assert client.post(path, json=dict(token=token, quarter=3)).status_code == 422
    left, _, _, top = job.extent
    for i in (1, 5 if pair else 13):
        scene = tile("", left, str(i))
        scene["assets"]["green"]["proj:transform"][5] = top
        job.preview_tiles[i] = [scene]

    def synthetic(reads, scene, name, epsg, extent):
        reads.downloaded += 10
        value = {"scl": 4, "nir": 0.2, "red": 0.05 if scene["id"] == "1" else 0.25,
                 "green": 0.1, "blue": 0.15}[name]
        return np.full(job.inside.shape, value, dtype="float32")

    monkeypatch.setattr(history, "read_band", synthetic)
    response = client.post(path, json=dict(token=token, quarter=2))
    assert response.status_code == 200
    data = response.json()
    assert data["downloaded_bytes"] == 100
    first, last = data["images"]
    assert first["rgb"] != last["rgb"]
    assert first["ndvi"] != last["ndvi"]
    assert first["mask"].startswith("data:image/png;base64,")
    assert ("ndwi" in first) == (analysis != "vegetation")
    assert response.headers["content-encoding"] == "gzip"
    assert int(response.headers["content-length"]) < len(response.content)
    job.request.endpoints_only = False
    job.request.last_year = job.request.first_year
    assert client.post(path, json=dict(token=token, quarter=2)).status_code == 422


def test_preview_ready_when_complete_frame_arrives(monkeypatch):
    async def check():
        response = await api.water_series(api.HistoryRequest(**args, endpoints_only=True))
        stream = response.body_iterator
        try:
            async for frame in stream:
                event = json.loads(frame[6:])
                if event["type"] == "started":
                    token = event["token"]
                if event["type"] == "complete":
                    request = api.PairPreview(token=token, quarter=1)
                    preview = await api.pair_preview(request)
                    assert preview.status_code == 200
                    return
            pytest.fail("No completed report")
        finally:
            await stream.aclose()

    def sample(job):
        mask = np.packbits(job.inside)
        job.masks[len(job.rows)] = (mask, mask)
        row = dict(year=job.request.years[len(job.rows) // 4],
                   quarter=len(job.rows) % 4 + 1, pixels=job.total)
        job.rows.append(row)
        return row

    monkeypatch.setattr(history.History, "sample", sample)
    monkeypatch.setattr(history.History, "preview_pair", lambda job, q: {"images": []})
    asyncio.run(check())


def test_change_and_frequency_exclude_gaps():
    from base64 import b64decode

    job = history.History(history.WaterSeries(
        latitude=19.076, longitude=72.8777, side_meters=100,
        first_year=2020, last_year=2021,
    ))
    job.rows = [{"year": year} for year in job.request.years for _ in range(4)]
    valid = job.inside.copy()
    cells = np.flatnonzero(valid)
    before = np.zeros_like(valid)
    before.flat[cells[:3]] = True
    after = np.zeros_like(valid)
    after.flat[cells[2:5]] = True
    job.masks[0] = np.packbits(valid), np.packbits(before)
    valid.flat[cells[0]] = False
    job.masks[4] = np.packbits(valid), np.packbits(after)
    result = job.compare()
    delta = result["change"][1]["water"]
    assert delta["gain_km2"] == .0002 and delta["loss_km2"] == .0001
    assert delta["relative"] == .5
    assert sum(z["net_km2"] for z in delta["zones"].values()) == .0001
    counts = np.frombuffer(b64decode(result["frequency"]["counts"]), dtype="uint8")
    assert counts.reshape(-1, 2)[cells[:3]].tolist() == [[1, 1], [1, 2], [2, 2]]
    job.masks[0] = np.packbits(valid), np.packbits(np.zeros_like(valid))
    assert job.compare()["change"][1]["water"]["relative"] is None

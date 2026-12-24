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


def test_budget(monkeypatch):
    monkeypatch.setenv("INDIA_ONLY", "false")
    monkeypatch.setattr(history, "covering_scenes", lambda *a: pytest.fail("unexpected search"))
    assert events(side_meters=900000, latitude=20, longitude=78, first_year=2018, last_year=2023)[0]["type"] == "error"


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


def band(reads, scene, name, epsg, extent, *, resolution=10):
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

    def scenes(reads, bbox, start, end, epsg):
        reads.downloaded += 123
        calls.append(start)
        if len(calls) == 3:
            raise OSError()
        return [tile(start, 0, "a"), tile(start.replace(day=20), 0, "b")]

    def mosaic(reads, tiles, epsg, extent, inside, analysis, *, resolution=10):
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
    assert [e["type"] for e in first if e["type"] != "progress"] == ["started", "quarter", "error"]
    token = first[0]["token"]
    assert events(resume=token, side_meters=120)[0]["type"] == "error"
    rest = events(resume=token)
    assert rest[0]["rows"][0]["day"] == "2021-01-20"
    assert first[-1]["downloaded_bytes"] == rest[0]["downloaded_bytes"] == 369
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
    job = history.History(history.WaterSeries(**(args | {"last_year": 2021})))
    candidates = [tile("2021-02-15", 0, "near"), tile("2021-03-10", 0, "clear")]
    monkeypatch.setattr(history, "covering_scenes", lambda *a, **kw: candidates)

    def mosaic(reads, tiles, epsg, extent, inside, analysis, *, resolution=10):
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
    left, _, _, top = history.study_grid(history.WaterSeries(**args))[3]

    def scenes(reads, bbox, start, end, epsg):
        reads.progress("metadata", reads.downloaded)
        reads.progress("processing_metadata", reads.downloaded)
        item = tile(start, left, str(start))
        item["assets"]["green"]["proj:transform"][-1] = top
        return [item]

    def read(reads, scene, name, epsg, extent, *, resolution=10):
        seen.add(name)
        early = scene["id"].startswith("2021")
        values = dict(nir=.2, scl=4, red=.2 if early else .05, green=.3 if early else .1)
        a, b, c, d = extent
        pixels = np.full(((d - b) // 10, (c - a) // 10), values[name])
        if name != "scl":
            reads.imagery_bytes += pixels.size * 2
            reads.report_imagery()
        return pixels

    monkeypatch.setattr(history, "read_band", read)
    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(preflight, "API_KEY", None)
    frames = events(analysis=analysis)
    report = frames[-1]
    full = frames[0]["total"] / 10000
    assert report["analysis"] == analysis
    rows = [f["row"] for f in frames if f["type"] == "quarter"]
    assert rows[0]["green_km2"] == 0
    assert rows[4]["green_km2"] == full
    phases = [f for f in frames if f["type"] == "progress"]
    assert [f["phase"] for f in phases[:2]] == ["metadata", "processing_metadata"]
    downloads = [f for f in phases if f.get("phase") == "downloading" and f.get("imagery_total_bytes")]
    first = downloads[0]
    assert len({(f["year"], f["quarter"]) for f in phases if f.get("quarter_complete")}) == 8
    assert first["candidate"] == first["candidates"] == first["tiles"] == 1
    assert first["day"] == "2021-01-01" and first["quarter"] == first["tile"] == 1
    size = first["imagery_total_bytes"]
    bands = 3 if analysis == "combined" else 2
    assert [f["imagery_bytes"] for f in downloads[:bands + 2]] == [
        *(i * size // bands for i in range(bands + 1)), 0,
    ]
    assert any(f["phase"] == "measuring" for f in phases)
    assert api.histories[frames[0]["token"]].reads.progress is None
    if analysis == "combined":
        assert seen == {"red", "green", "nir", "scl"}
        assert report["green_means"] == {"2021": 0, "2022": full}
        assert report["comparisons"]["0"]["water_to_green"] is None
        assert report["comparisons"]["4"]["water_to_green"] == 0
        change = report["transitions"]["1"]
        assert change["km2"] == full and change["share"] == 1
        assert change["image"].startswith("data:image/jpeg;base64,")
    else:
        assert seen == {"red", "nir", "scl"}
        assert report["means"] == {"2021": 0, "2022": full}
        assert not report["transitions"]


@pytest.mark.parametrize("latest", [2023, 2024])
def test_endpoint_history_resumes_without_intermediate_years(monkeypatch, latest):
    dates = []
    interrupted = False

    def scenes(reads, bbox, start, end, epsg):
        nonlocal interrupted
        if len(dates) == 2 and not interrupted:
            interrupted = True
            raise OSError()
        dates.append((start.year, start.month))
        return [tile(start, 0, str(start))]

    def mosaic(reads, tiles, epsg, extent, inside, analysis, *, resolution=10):
        code = 2 if tiles[0]["id"].startswith(str(latest)) else 0
        return np.where(inside, code, 255), [tiles[0]["id"]], {}

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "mosaic", mosaic)
    monkeypatch.setattr(preflight, "API_KEY", None)
    request = dict(first_year=2020, last_year=latest, analysis="vegetation", endpoints_only=True)
    first = events(**request)
    assert [e["type"] for e in first if e["type"] != "progress"] == ["started", "quarter", "error"]
    request["resume"] = first[0]["token"]
    assert events(**(request | {"endpoints_only": False}))[0]["type"] == "error"
    rest = events(**request)
    assert len(rest[0]["rows"]) == 1
    assert dates == [(year, month) for month in (1, 4, 7, 10) for year in (2020, latest)]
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
    def cloudy(reads, scene, name, epsg, extent, *, resolution=10):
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

    def synthetic(reads, scene, name, epsg, extent, *, resolution=10):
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
    assert all(url.startswith("data:image/jpeg;base64,") for pair in (first, last) for url in pair.values())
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


@pytest.mark.parametrize("day,cloud,fallback", [(26, 1, False), (31, 14, True), (31, 26, None)])
def test_seasonal_selection(monkeypatch, day, cloud, fallback):
    job = history.History(history.WaterSeries(**(args | {"first_year": 2020, "last_year": 2024}),
                                              endpoints_only=True))
    def scenes(reads, bbox, start, end, epsg):
        if start.year == 2020:
            return [tile("2020-10-19", 0, "first")]
        close = tile(f"2024-10-{day}", 0, "close")
        close["properties"]["eo:cloud_cover"] = cloud
        return [tile("2024-11-20", 0, "late"), close]

    reads = []
    def mosaic(read, tiles, epsg, extent, inside, analysis, **kwargs):
        reads.append(tiles[0]["id"])
        return np.where(inside, 1, 255), [reads[-1]], {}

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "mosaic", mosaic)
    first, last = job.sample_pair(3)
    if fallback is None:
        assert not reads and not job.masks and first["gap_reason"] == last["gap_reason"]
    else:
        assert reads == ["first", "close"]
        assert last["fallback"] is fallback and first["days_apart"] == day - 19


def test_local_overlap_retries_and_reuses_pass(monkeypatch):
    job = history.History(history.WaterSeries(**args))
    def scenes(reads, bbox, start, end, epsg):
        if start.year == 2021:
            return [tile("2021-02-15", 0, "first")]
        return [tile("2022-02-15", 0, "cloudy"), tile("2022-02-16", 0, "clear")]

    calls = []
    def mosaic(reads, tiles, epsg, extent, inside, analysis, **kwargs):
        calls.append(tiles[0]["id"])
        cells = np.where(inside, 1, 255)
        if calls[-1] == "cloudy":
            cells[:len(cells)//2] = 255
        return cells, [calls[-1]], {}

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "mosaic", mosaic)
    first, last = job.sample_pair(0)
    assert calls == ["first", "cloudy", "clear"]
    assert last["day"] == "2022-02-16" and first["days_apart"] == 1


def test_taupo_four_tiles_and_40m_areas(monkeypatch):
    monkeypatch.setenv("INDIA_ONLY", "false")
    job = history.History(history.WaterSeries(
        latitude=-38.806535, longitude=175.9311663, side_meters=39789,
        first_year=2020, last_year=2024, endpoints_only=True, analysis="combined",
    ))
    assert job.resolution == 40 and job.epsg == 32760
    left, bottom, right, top = job.extent
    width, height = (right-left)//40, (top-bottom)//40

    def scenes(reads, bbox, start, end, epsg):
        items = []
        for i in range(4):
            x = left + (width//2)*40*(i % 2)
            y = top - (height//2)*40*(i // 2)
            item = tile(start.replace(month=3), x, str(i))
            item["properties"]["platform"] = "sentinel-2b"
            item["assets"]["green"].update({"proj:shape": [4*(height-height//2), 4*(width-width//2)],
                                            "proj:transform": [10, 0, x, 0, -10, y]})
            items.append(item)
        return items + [items[0] | {"id": "duplicate"}]

    def read(reads, scene, name, epsg, extent, *, resolution):
        assert resolution == 40
        a, b, c, d = extent
        return np.full(((d-b)//40, (c-a)//40), dict(scl=6, green=.4, nir=.2, red=.2)[name], "float32")

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "read_band", read)
    first, last = job.sample_pair(0)
    assert first["scenes"] == last["scenes"] == ["0", "1", "2", "3"]
    assert first["days_apart"] == 0 and first["pixels"] == job.total
    job.rows = [{"year": y} for y in job.request.years for _ in range(4)]
    result = job.compare()
    assert result["means"][2020] == first["water_km2"] == job.total / 625
    assert result["comparisons"][4]["water_km2"] == first["water_km2"]
    assert 1570 < first["water_km2"] < 1600


def test_product_variants_under_separate_pass_ids(monkeypatch):
    job = history.History(history.WaterSeries(**args))
    variants = [tile("2021-02-15", 0, key) for key in ("old", "new")]
    variants[0]["properties"]["eo:cloud_cover"] = 2
    monkeypatch.setattr(history, "covering_scenes", lambda *a: variants)
    options = job.candidates(2021, 0)
    assert len(options) == 1 and options[0]["tiles"] == variants[1:]


def test_large_history_five_tiles(monkeypatch):
    monkeypatch.setenv("INDIA_ONLY", "false")
    monkeypatch.delenv("MAX_BBOX_KM", raising=False)
    monkeypatch.setattr(preflight, "config", {})
    job = history.History(history.WaterSeries(**(args | dict(
        side_meters=120000, first_year=2018, last_year=2023,
    ))))
    assert job.resolution == 160
    left, bottom, right, top = job.extent
    tiles = []
    for i in range(5):
        item = tile("2018-02-15", left, str(i))
        start = left + i * 160 * (job.inside.shape[1] // 5)
        stop = right if i == 4 else start + 160 * (job.inside.shape[1] // 5)
        item["properties"]["platform"] = "sentinel-2b"
        item["assets"]["green"].update({"proj:shape": [(top-bottom)//10, (stop-start)//10],
                                         "proj:transform": [10, 0, start, 0, -10, top]})
        tiles.append(item)

    def read(reads, scene, name, epsg, extent, *, resolution):
        a, b, c, d = extent
        return np.full(((d-b)//resolution, (c-a)//resolution),
                       {"green": 2, "nir": 1, "scl": 6}[name], dtype="float32")

    monkeypatch.setattr(history, "covering_scenes", lambda *args: tiles)
    monkeypatch.setattr(history, "read_band", read)
    row = job.sample()
    assert row["scenes"] == list("01234")
    assert row["water_km2"] == pytest.approx(job.total * .0256)


def test_mumbai_progress_before_first_pair(monkeypatch):
    from time import sleep

    def scenes(reads, bbox, start, end, epsg):
        reads.downloaded += 100
        if start.year == 2024 and start.month == 1:
            sleep(0.05)
        return [tile(start, 0, str(start))]

    def mosaic(reads, tiles, epsg, extent, inside, analysis, *, resolution):
        assert resolution == 40 and analysis == "vegetation"
        day = tiles[0]["id"]
        if day == "2020-01-01":
            sleep(0.05)
        return np.where(inside, 2, 255), [day], {}

    monkeypatch.setattr(history, "mosaic", mosaic)
    monkeypatch.setattr(preflight, "API_KEY", None)
    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(api, "HISTORY_PROGRESS_SECONDS", 0.005)
    frames = events(latitude=19.08081835, longitude=72.87888045, side_meters=50120,
                    analysis="vegetation", first_year=2020, last_year=2024, endpoints_only=True)
    assert frames[0]["resolution"] == 40
    first = next(i for i, f in enumerate(frames) if f["type"] == "quarter")
    assert any(f["type"] == "progress" and f["stage"] == "search" and f["year"] == 2024
               and f["quarter"] == 1 and f["downloaded_bytes"] == 200 for f in frames[:first])
    assert any(f["type"] == "progress" and f["stage"] == "imagery" and f["year"] == 2020
               and f["quarter"] == 1 for f in frames[:first])
    assert [f["row"]["year"] for f in frames if f["type"] == "quarter"] == [2020] * 4 + [2024] * 4
    assert frames[-1]["quarters"] == [1, 2, 3, 4]
    assert frames[-1]["mean_change_km2"] == 0
    assert frames[-1]["type"] == "complete"


def test_close_during_progress_stops_reads_before_resume(monkeypatch):
    from time import sleep
    from threading import Event

    stopped = Event()

    def scenes(reads, *args):
        try:
            for _ in range(200):
                reads.timeout()
                sleep(0.005)
        finally:
            stopped.set()
        return []

    async def check():
        response = await api.water_series(api.HistoryRequest(**args))
        stream = response.body_iterator
        token = json.loads((await anext(stream))[6:])["token"]
        async for frame in stream:
            event = json.loads(frame[6:])
            if event.get("stage") == "search":
                break
        await stream.aclose()
        assert stopped.is_set()
        assert api.histories[token].expires != float("inf")
        assert not api.histories[token].rows

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(api, "HISTORY_PROGRESS_SECONDS", 0.01)
    asyncio.run(check())


def test_twenty_quarter_download_cycles(monkeypatch):
    left, _, _, top = history.study_grid(history.WaterSeries(**args))[3]

    def scenes(reads, bbox, start, end, epsg):
        options = []
        for day in (1, 15):
            item = tile(start.replace(day=day), left, str(day))
            item["assets"]["green"]["proj:transform"][-1] = top
            options.append(item)
        return options

    def read(reads, scene, name, epsg, extent, *, resolution):
        a, b, c, d = extent
        return np.full(((d - b) // resolution, (c - a) // resolution),
                       9 if name == "scl" and scene["id"] == "15" else {"scl": 6, "nir": 1, "green": 2}[name], dtype="float32")

    monkeypatch.setattr(history, "covering_scenes", scenes)
    monkeypatch.setattr(history, "read_band", read)
    monkeypatch.setattr(preflight, "API_KEY", None)
    frames = events(first_year=2020, last_year=2024)
    assert frames[-1]["type"] == "complete"
    completed = [(f["year"], f["quarter"]) for f in frames if f.get("quarter_complete")]
    assert completed == [(year, q) for year in range(2020, 2025) for q in range(1, 5)]
    for year, q in completed:
        steps = [f for f in frames if (f.get("year"), f.get("quarter")) == (year, q) and f.get("candidate")]
        assert {f["candidate"] for f in steps} == {1, 2}
        assert all(f["candidates"] == 2 for f in steps)

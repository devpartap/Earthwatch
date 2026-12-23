"""Synthetic scenes only. No credentials, catalogue or network required."""

import json
from datetime import date, timedelta
from io import BytesIO
from unittest.mock import Mock
from base64 import b64decode

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import api
from satellite import imagery
from analysis import measurements
from investigation import preflight

client = TestClient(api.app)
url = "/api/v1/observations"
square = dict(latitude=34.09722, longitude=74.86278, side_meters=1000, day="2024-05-14")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(preflight, "config", {})
    monkeypatch.delenv("INDIA_ONLY", raising=False)
    monkeypatch.setenv("MAX_BBOX_KM", "100")
    monkeypatch.setattr(imagery.Reads, "request", Mock(side_effect=AssertionError("Network access")))


@pytest.mark.parametrize("setting", ["true", "typo", ""])
def test_only_explicit_false_unlocks_analysis(monkeypatch, setting):
    monkeypatch.setenv("INDIA_ONLY", setting)
    response = client.post(url, json=dict(square, latitude=-33.86, longitude=151.21))
    assert response.status_code == 422 and "India" in response.json()["message"]
    imagery.Reads.request.assert_not_called()


@pytest.mark.parametrize("lat,lon,epsg", [
    (39, -120, 32611), (-33.86, 151.21, 32756), (-34.6, -58.38, 32721),
    (60, 5, 32632), (78, 16, 32633),
])
def test_worldwide_grid(monkeypatch, lat, lon, epsg):
    monkeypatch.setenv("INDIA_ONLY", "false")
    selection = measurements.Selection(latitude=lat, longitude=lon, side_meters=1000)
    assert measurements.study_grid(selection)[1] == epsg


@pytest.mark.parametrize("lat,lon,side", [(90, 0, 1000), (0, 180, 1000), (-33, 151, 100000)])
def test_worldwide_grid_limits(monkeypatch, lat, lon, side):
    monkeypatch.setenv("INDIA_ONLY", "false")
    response = client.post(url, json=dict(square, latitude=lat, longitude=lon, side_meters=side))
    assert response.status_code == 422
    imagery.Reads.request.assert_not_called()


def test_config_limits_preview_and_processing(monkeypatch):
    monkeypatch.setenv("MAX_BBOX_KM", "5")
    region = preflight.square(34, 75, None)
    assert region["max_side_km"] == 5 and region["requires_resize"]
    measurements.study_grid(measurements.Selection(**dict(square, side_meters=5000)))
    reply = client.post(url, json=dict(square, side_meters=5001))
    assert reply.status_code == 422 and "5 km" in reply.json()["message"]
    imagery.Reads.request.assert_not_called()


@pytest.mark.parametrize("invalid", [
    {"day": "2015-01-01"}, {"day": "2100-01-01"}, {"side_meters": 9},
    {"bounds": {}}, {"side_meters": 100001}, {"latitude": 0, "longitude": 0},
    {"latitude": 28.6139, "longitude": 77.209, "side_meters": 100000},
    # Amritsar centre inside, western edge outside India.
    {"latitude": 31.63, "longitude": 74.87, "side_meters": 70000},
    # Offshore beyond the coastal allowance, and just across the land border.
    {"latitude": 9.6, "longitude": 76.0, "side_meters": 1000},
    {"latitude": 31.55, "longitude": 74.35, "side_meters": 1000},
])
def test_invalid_selection_stops_before_catalogue(invalid):
    assert client.post(url, json={**square, **invalid}).status_code == 422
    imagery.Reads.request.assert_not_called()


@pytest.mark.parametrize("side", [1000, 20000, 50000])
def test_vembanad_coastal_square(side):
    selection = measurements.Selection(latitude=9.6, longitude=76.4, side_meters=side)
    measurements.study_grid(selection)
    imagery.Reads.request.assert_not_called()


def test_harmonization_and_nodata():
    band = dict(scale=0.0001, offset=-0.1, nodata=0)
    raw = np.array([0, 1500], dtype=np.uint16)
    np.testing.assert_allclose(imagery.reflectance(raw, band, True), [np.nan, 0.15])
    np.testing.assert_allclose(imagery.reflectance(raw, band, False), [np.nan, 0.05], atol=1e-7)


def test_water_excludes_bad_quality_denominators_and_outside():
    result = measurements.water_index(
        np.array([3., 1., 2., 2., 0., np.nan, 1., 1.]),
        np.array([1., 3., 2., 1., 0., 1., 1., 0.]),
        np.array([4, 5, 6, 8, 6, 5, 3, 6]),
        np.array([True] * 7 + [False]))
    np.testing.assert_allclose(result, [.5, -.5, 0, np.nan, np.nan, np.nan, np.nan, np.nan])


def test_exact_date_and_full_tile():
    reads = Mock(downloaded=0)
    response = reads.post.return_value
    response.content = b""
    grid = {"proj:shape": [100, 100], "proj:transform": [10, 0, 0, 0, -10, 1000]}
    scene = dict(id="synthetic", assets=dict.fromkeys(imagery.BANDS, grid),
                 properties={"datetime": "2024-05-14T03:00:00Z", "proj:epsg": 32643, "eo:cloud_cover": 18})
    response.json.return_value = dict(features=[scene])
    args = (reads, [74, 34, 75, 35], date(2024, 5, 14), 32643)
    assert imagery.find_scene(*args, (0, 0, 1000, 1000)) == [(scene, (0, 0, 1000, 1000))]
    with pytest.raises(imagery.Unavailable, match="single pass"):
        imagery.find_scene(*args, (0, 0, 1000, 1020))
    scene["properties"]["datetime"] = "2024-05-15T03:00:00Z"
    with pytest.raises(imagery.Unavailable, match="2024-05-15"):
        imagery.find_scene(*args, (0, 0, 1000, 1000))


@pytest.mark.parametrize("location", [{}, {"latitude": -33.86, "longitude": 151.21}])
def test_measurement_and_previews(monkeypatch, location):
    if location:
        monkeypatch.setitem(preflight.config, "INDIA_ONLY", "false")
    selection = square | location
    scene = dict(id="synthetic", properties={"datetime": "2024-05-14T03:00:00Z"})
    monkeypatch.setattr(measurements, "find_scene", lambda *args: [(scene, args[-1])])
    shape = measurements.study_grid(measurements.Selection(**selection))[-1]
    scl = np.full(shape, 4)
    scl[20:30, 20:30] = 9
    scl[30:40, 30:40] = 6
    green = np.full(shape, 0.1)
    green[20:40, 20:40] = 0.3
    bands = dict(scl=scl, green=green, nir=np.full(shape, 0.2))
    monkeypatch.setattr(measurements, "read_band", lambda r, s, key, *args: bands.get(key, green).copy())
    response = client.post(url, json=selection)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["water_km2"] == 0.03 and data["missing_km2"] == 0.01
    assert data["coverage"] == 1 - 100 / data["square_pixels"]
    assert data["scene_id"] == "synthetic" and data["selection"] == selection
    assert set(data["images"]) == {"rgb", "ndwi", "mask"}
    for layer, url_data in data["images"].items():
        prefix, encoded = url_data.split(",", 1)
        assert prefix == "data:image/jpeg;base64"
        with Image.open(BytesIO(b64decode(encoded))) as image:
            assert image.format == "JPEG" and image.mode == "RGB"
            image.load()
            if layer == "mask":
                # JPEG can shift colours near class boundaries.
                np.testing.assert_allclose(np.asarray(image)[20:30, 20:30].mean(axis=(0, 1)), (60, 65, 75), atol=10)
                np.testing.assert_allclose(np.asarray(image)[30:40, 30:40].mean(axis=(0, 1)), (0, 160, 235), atol=10)
    scl[:] = 9
    assert "No clear pixels" in client.post(url, json=selection).json()["message"]


def test_read_limits_and_failure():
    with imagery.Reads() as reads:
        reads.downloaded = imagery.MAX_BYTES
        with pytest.raises(imagery.Unavailable, match="Download"):
            reads.fetch_range("unused", 1, 1)
        reads.deadline = 0
        with pytest.raises(imagery.Unavailable, match="Time"):
            reads.timeout()
    imagery.Reads.request.side_effect = OSError("private information")
    response = client.post(url, json=square)
    assert response.status_code == 503 and "private" not in response.text


def test_synthetic_cog_reads_aligned_window_and_expands_scl(monkeypatch, capsys):
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin

    pixels = np.arange(512 * 512, dtype="uint32").reshape(512, 512).astype("uint8")
    with MemoryFile() as file:
        with file.open(driver="GTiff", height=512, width=512, count=1, dtype="uint8",
                       crs="EPSG:32643", transform=from_origin(0, 10240, 20, 20),
                       tiled=True, blockxsize=128, blockysize=128) as dataset:
            dataset.write(pixels, 1)
        tif = file.read()

    def ranges(url, start, length):
        return tif[start:start + length], len(tif)

    base = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
    scene = {"assets": {"scl": {"href": base + "synthetic/SCL.tif"}}}
    with imagery.Reads() as reads:
        fetch = Mock(side_effect=ranges)
        monkeypatch.setattr(reads, "fetch_range", fetch)
        result = imagery.read_band(reads, scene, "scl", 32643, (9980, 0, 10240, 40))
        np.testing.assert_array_equal(result, pixels[-2:, -13:].repeat(2, 0).repeat(2, 1))
        assert fetch.call_count >= 2
        with pytest.raises(OSError, match="Misaligned"):
            imagery.read_band(reads, scene, "scl", 32643, (9990, 0, 10240, 40))


        def stalled(url, start, length):
            if start:
                raise imagery.requests.ReadTimeout("private URL")
            return ranges(url, start, length)

        fetch.side_effect = stalled
        with pytest.raises(imagery.requests.ReadTimeout):
            imagery.read_band(reads, scene, "scl", 32643, (9980, 0, 10240, 40))
        assert "Traceback" not in capsys.readouterr().err


def test_range_timeout_retry(monkeypatch):
    with imagery.Reads() as reads:
        request = Mock(side_effect=[imagery.requests.ReadTimeout(), (b"x", 1)])
        monkeypatch.setattr(reads, "_range", request)
        assert reads.fetch_range("unused", 0, 1) == (b"x", 1)
        assert request.call_count == 2

        def stall(*args):
            reads.deadline = imagery.monotonic() + 0.026
            raise imagery.requests.ReadTimeout()

        request.side_effect = stall
        with pytest.raises(imagery.Unavailable, match="Time limit"):
            reads.fetch_range("unused", 0, 1)
        assert request.call_count == 3


@pytest.mark.parametrize("end, start", [
    (date(2026, 1, 31), date(2025, 10, 31)),
    (date(2024, 5, 31), date(2024, 2, 29)),
    (date(2026, 5, 31), date(2026, 2, 28)),
])
def test_recent_window(end, start):
    assert measurements.recent_start(end) == start


def test_recent_selection_checks_local_pixels_and_preserves_evidence(monkeypatch):
    selection = square.copy()
    del selection["day"]
    shape = measurements.study_grid(measurements.Selection(**selection))[-1]
    grid = {"proj:shape": [1000000, 1000000], "proj:transform": [10, 0, 0, 0, -10, 9000000]}
    today = measurements.datetime.now(measurements.UTC).date()
    scenes = [
        dict(id=name, assets=dict.fromkeys(imagery.BANDS, grid), properties={
            "datetime": f"{today - timedelta(days=age)}T06:00:00Z", "eo:cloud_cover": cloud, "proj:epsg": 32643,
        })
        for name, age, cloud in [("older", 2, 3), ("newer", 1, 3), ("cloudy_here", 0, 1)]
    ]
    response = imagery.Reads.request.return_value
    imagery.Reads.request.side_effect = None
    response.content = b"test"
    response.json.return_value = {"features": scenes}
    calls = []

    def band(reads, scene, key, *args):
        calls.append((scene["id"], key))
        if key != "scl":
            return np.full(shape, 0.1)
        return np.full(shape, 9 if scene["id"] == "cloudy_here" else 6)

    monkeypatch.setattr(measurements, "read_band", band)
    result = client.post(url, json=selection).json()
    assert result["selection"]["day"] == str(today - timedelta(days=1))
    assert result["scene_id"] == "newer" and result["cloud_percent"] == 3
    assert result["search"]["checked"] == 2 and result["search"]["candidates"] == 3
    assert calls[:2] == [("cloudy_here", "scl"), ("newer", "scl")]
    assert all(scene == "newer" for scene, _ in calls[2:])
    assert result["coverage"] == 1
    assert imagery.Reads.request.call_args.kwargs["json"]["datetime"].startswith(result["search"]["start"])


def test_recent_shortlist_is_bounded_and_clouds_are_unknown(monkeypatch):
    monkeypatch.setattr(measurements, "covering_passes", lambda *args: [[({}, (0, 0, 20, 20))]] * 12)
    band = Mock(return_value=np.full((2, 2), 9))
    monkeypatch.setattr(measurements, "read_band", band)
    with imagery.Reads() as reads, pytest.raises(imagery.Unavailable, match="No clear pixels"):
        measurements.recent_scene(reads, None, None, None, np.ones((2, 2), dtype=bool))
    assert band.call_count == 6


def test_combined_shared_validity_and_conflicts():
    classes, indices = measurements.classify(
        np.array([2., 2, 2, 2, 2, 0, 2]), np.array([4, 5, 6, 4, 4, 4, 9]),
        np.ones(7, bool), green=np.array([3., 1, 3, 1, np.nan, 1, 1]),
        red=np.array([2., 1, 1, 2, 1, 0, 1]),
    )
    assert classes.tolist() == [1, 2, 3, 0, 255, 255, 255]
    assert indices["ndvi"][1] == pytest.approx(1 / 3)
    for index in indices.values():
        assert np.isnan(index[4:]).all()
    assert measurements.areas("combined", 1, 0, 2)["water_to_green"] is None


@pytest.mark.parametrize("analysis", ["vegetation", "combined"])
def test_green_observation(monkeypatch, analysis):
    selection = dict(square, analysis=analysis)
    shape = measurements.study_grid(measurements.Selection(**selection))[-1]
    scene = dict(id="synthetic", properties={"datetime": "2024-05-14T03:00:00Z"})
    monkeypatch.setattr(measurements, "find_scene", lambda *args: [(scene, args[-1])])
    values = dict(red=.1, nir=.3, green=.2, blue=.1, scl=4)
    monkeypatch.setattr(measurements, "read_band", lambda r, s, key, *args: np.full(shape, values[key]))
    result = client.post(url, json=selection).json()
    assert result["green_share"] == 1
    assert result["water_share"] == (0 if analysis == "combined" else None)
    assert result["green_km2"] == result["usable_km2"]
    assert result["selection"] == selection
    assert "ndvi" in result["images"]
    assert ("ndwi" in result["images"]) == (analysis == "combined")
    if analysis == "combined":
        assert result["water_to_green"] == result["unclear_pixels"] == 0
    else:
        assert "water_km2" not in result


def test_optional_land_layers(monkeypatch):
    scene = dict(id="synthetic", assets={"swir16": {}}, properties={"datetime": "2024-05-14T03:00:00Z"})
    monkeypatch.setattr(measurements, "find_scene", lambda *args: [(scene, args[-1])])
    shape = measurements.study_grid(measurements.Selection(**square))[-1]

    def read(reads, item, key, *args):
        if key == "swir16":
            return np.full(tuple(n // 2 for n in shape), .4)
        return np.full(shape, 5 if key == "scl" else .2)

    monkeypatch.setattr(measurements, "read_band", read)
    base = client.post(url, json=square).json()
    result = client.post(url, json=dict(square, land_indices=True)).json()
    assert "land" not in base
    assert all(result["images"][k] == v for k, v in base["images"].items())
    assert result["water_km2"] == base["water_km2"]
    assert set(result["images"]) - set(base["images"]) == {"ndbi", "bsi", "ndwi20", "mndwi", "ndmi"}
    land = result["land"]
    assert land["paired"] > 0 and land["different"] == land["vegetated"] == 0
    assert 0 < land["usable_cells"] == land["positive_ndbi"] == land["both_positive"]
    assert land["usable_cells"] * 4 <= result["usable_pixels"]
    monkeypatch.setattr(measurements, "covering_passes", lambda *args: [[(scene, args[-1])]])
    monkeypatch.setattr(measurements, "MAX_BYTES", int(shape[0] * shape[1] * 9))
    recent = client.post(url, json={**{k: v for k, v in square.items() if k != "day"}, "land_indices": True})
    assert recent.json()["land"] == land
    scene["assets"].clear()
    assert "B11" in client.post(url, json=dict(square, land_indices=True)).json()["message"]


@pytest.mark.parametrize("recent", [False, True])
def test_four_tile_observation(monkeypatch, recent):
    extent = (100, 100, 180, 180)
    polygon = measurements.shapely.box(*extent)
    monkeypatch.setattr(measurements, "study_grid", lambda _: ([], 32760, polygon, extent, (8, 8)))
    day = measurements.datetime.now(measurements.UTC).date()
    scenes = []
    for name, x, y in [("a", 80, 200), ("b", 120, 200), ("c", 80, 160), ("d", 120, 160)]:
        grid = {"proj:shape": [8, 8], "proj:transform": [10, 0, x, 0, -10, y]}
        scenes.append(dict(id=name, assets=dict.fromkeys((*imagery.BANDS, "swir16"), grid),
                           properties={"datetime": f"{day}T03:00:00Z", "proj:epsg": 32760,
                                       "platform": "sentinel-2a", "sat:relative_orbit": 12,
                                       "eo:cloud_cover": 1}))
    monkeypatch.setattr(imagery, "covering_scenes", lambda *args: scenes[::-1])
    calls = []

    def read(reads, tile, key, epsg, bounds):
        calls.append((tile["id"], key, bounds))
        assert bounds == imagery.tile_bounds(tile, extent)
        assert bounds[2] - bounds[0] == bounds[3] - bounds[1] == 60
        if key == "scl":
            return np.full((6, 6), 9 if tile["id"] == "a" else 6)
        if key == "swir16":
            return np.full((3, 3), .1)
        return np.full((6, 6), .3 if key == "green" and tile["id"] == "b" else .2)

    monkeypatch.setattr(measurements, "read_band", read)
    query = dict(square, day=None if recent else str(day), land_indices=True)
    result = client.post(url, json=query).json()
    assert [t["scene_id"] for t in result["sources"]] == list("abcd")
    assert result["square_pixels"] == 64 and result["usable_pixels"] == 60
    assert result["water_pixels"] == 36 and result["land"]["paired"] == 15
    assert result["coverage"] == 60 / 64
    assert len(calls) == 24
    calls.clear()
    monkeypatch.setattr(measurements, "MAX_BYTES", 1000)
    assert "500 MB" in client.post(url, json=query).json()["message"]
    monkeypatch.setattr(measurements, "MAX_BYTES", imagery.MAX_BYTES)
    scenes[-1]["properties"]["sat:relative_orbit"] = 13
    assert "single pass" in client.post(url, json=query).json()["message"]
    assert not calls


def test_observation_progress_is_driven_by_imagery_reads(monkeypatch):
    scene = dict(id="synthetic", properties={"datetime": "2024-05-14T03:00:00Z"})
    monkeypatch.setattr(measurements, "find_scene", lambda *args: [(scene, args[-1])])
    shape = measurements.study_grid(measurements.Selection(**square))[-1]

    def fetch(reads, url, start, length):
        reads.downloaded += length
        return bytes(length), length

    def band(reads, scene, key, *args):
        reads.fetch_range(key, 0, 100)
        return np.full(shape, 6 if key == "scl" else .2)

    monkeypatch.setattr(imagery.Reads, "_range", fetch)
    monkeypatch.setattr(measurements, "read_band", band)

    def frames(selection):
        response = client.post(url, json=selection, headers={"Accept": "text/event-stream"})
        assert response.headers["content-type"].startswith("text/event-stream")
        return [json.loads(frame.removeprefix("data: ")) for frame in response.text.strip().split("\n\n")]

    events = frames(square)
    assert [event["type"] for event in events] == ["downloading"] * 5 + ["measuring", "complete"]
    assert [event["downloaded_bytes"] for event in events[:-1]] == list(range(0, 501, 100))
    assert events[-1]["data"] == client.post(url, json=square).json()
    failure, = frames(dict(square, side_meters=100001))
    assert failure["type"] == "error" and "Resize" in failure["data"]["message"]


def test_20m_reflectance_overview(monkeypatch):
    from rasterio.enums import Resampling
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin

    pixels = np.arange(64 * 64, dtype="uint16").reshape(64, 64)
    with MemoryFile() as file:
        with file.open(driver="GTiff", height=64, width=64, count=1, dtype="uint16",
                       crs="EPSG:32760", transform=from_origin(0, 640, 10, 10)) as dataset:
            dataset.write(pixels, 1)
            dataset.build_overviews([2], Resampling.nearest)
        tif = file.read()
    asset = {"href": "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/test/B08.tif",
             "raster:bands": [{"scale": 1, "nodata": 65535}]}
    scene = {"assets": {"nir": asset}, "properties": {"earthsearch:boa_offset_applied": True}}
    with imagery.Reads() as reads:
        monkeypatch.setattr(reads, "fetch_range", lambda url, start, length: (tif[start:start+length], len(tif)))
        result = imagery.read_band(reads, scene, "nir", 32760, (20, 0, 640, 600), resolution=20)
    np.testing.assert_array_equal(result, pixels[4::2, 2::2])

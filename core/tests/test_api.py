import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import api
from investigation import model_pool
from investigation import preflight

client = TestClient(api.app)
url = "/api/v1/investigations"


@pytest.fixture(autouse=True)
def model(monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 21)

    parser = AsyncMock()
    parser.ainvoke.return_value = dict(raw=SimpleNamespace(usage_metadata=None), parsed=dict(
        kind="waterbody", location="Dal Lake", objective="minimum_annual_visible_water_area",
        first_year=2021, last_year=2025, observation="annual",
    ))
    monkeypatch.setattr(preflight, "missing_quarters", AsyncMock(return_value=[]))
    monkeypatch.setattr(preflight, "date", FixedDate)
    monkeypatch.setattr(preflight, "API_KEY", "offline")
    monkeypatch.setattr(preflight, "build_parser", lambda name, schema: parser)
    monkeypatch.setattr(model_pool, "MODELS", [model_pool.Model("fake", 1, 250_000, 20)])
    monkeypatch.setattr(preflight, "config", {})
    monkeypatch.delenv("INDIA_ONLY", raising=False)
    monkeypatch.delenv("MAX_BBOX_KM", raising=False)
    return parser


def events(question):
    response = client.post(url, json={"question": question})
    if response.status_code != 200:
        assert response.status_code in {422, 429, 500, 503}
        assert response.json()["type"] == "unsupported"
        return [response.json()]
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "content-encoding" not in response.headers
    frames = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
    scope, location, end = frames
    assert scope["type"] == "scope_checked"
    assert location["type"] == "location_resolved"
    assert -90 <= location["latitude"] <= 90
    assert -180 <= location["longitude"] <= 180
    assert end["type"] == "preview_complete"
    return frames


def test_health_and_nuxt_preflight():
    assert client.get("/healthz").json() == {"status": "ok"}
    origin = "http://localhost:3000"
    response = client.options(url, headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("question", [
    "In what year after 2020 was Dal Lake the driest?",
    "When was Dal Lake at its smallest?",
    "Which year since 2021 had the least surface water in Dal Lake?",
])
def test_globe_preview(model, question):
    scope, target, end = events(question)
    model.ainvoke.assert_awaited_once()
    assert model.ainvoke.await_args.args[0][-1] == ("human", question)
    assert scope["type"] == "scope_checked"
    assert scope["objective"] == "minimum_annual_visible_water_area"
    assert (scope["first_year"], scope["last_year"], scope["quarters"]) == (2021, 2025, 20)
    assert target == dict(type="location_resolved", name="Dal Lake, Srinagar",
                          latitude=34.09722, longitude=74.86278)
    assert end["type"] == "preview_complete"
    assert "limit" in events(question)[0]["message"]
    model.ainvoke.assert_awaited_once()


def test_driest_after_penultimate_year(model):
    model.ainvoke.return_value["parsed"].update(first_year=2024, last_year=2026)
    scope, target, _ = events("In what year after 2024 was Dal Lake the driest?")
    assert (scope["first_year"], scope["last_year"], scope["quarters"]) == (2025, 2025, 4)
    preflight.missing_quarters.assert_awaited_once_with(target["longitude"], target["latitude"], 2025, 2025)


def test_maximum_period(model):
    model.ainvoke.return_value["parsed"].update(location="bhatsa reservoir", first_year=2020)
    scope, target, _ = events("Which year was Bhatsa Reservoir driest after 2019?")
    assert scope["quarters"] == 24
    assert target["name"] == "Bhatsa Reservoir, Maharashtra"


@pytest.mark.parametrize("body", [{}, {"question": "  "}, {"question": "x" * 501},
                                  {"question": "test", "user_id": "123"}])
def test_invalid_body(body, model):
    assert client.post(url, json=body).status_code == 422
    model.ainvoke.assert_not_awaited()


@pytest.mark.parametrize("fields,reason", [
    (dict(location="Wular Lake"), "confirm the location"),
    (dict(location="Bhatsa Reservoir"), "confirm the location"),
    (dict(location=""), "confirm the location"),
    (dict(first_year=2019), "24 quarters"),
    (dict(first_year=2026), "24 quarters"),
    (dict(last_year=2026), "24 quarters"),
    (dict(objective="multiple_places"), "one place"),
    (dict(objective="ambiguous_place"), "city or state"),
    (dict(objective="water_level_or_volume"), "volume"),
    (dict(objective="cause_or_drought"), "drought"),
    (dict(objective="unsupported"), "annual visible water"),
    (dict(objective="invented"), "try again"),
    (dict(first_year="2021"), "try again"),
    (dict(latitude=0), "try again"),
])
def test_refusal_before_location(model, fields, reason):
    model.ainvoke.return_value["parsed"].update(fields)
    result, = events("When was Dal Lake driest?")
    assert result["type"] == "unsupported"
    assert reason in result["message"]


@pytest.mark.parametrize("setting", [None, "true", "typo"])
def test_india_policy_uses_registry(model, monkeypatch, setting):
    if setting:
        monkeypatch.setenv("INDIA_ONLY", setting)
    model.ainvoke.return_value["parsed"].update(location="Lake Tahoe")
    result, = events("When was Lake Tahoe driest?")
    assert "only locations in India" in result["message"]


def test_international_preview(model, monkeypatch):
    monkeypatch.setenv("INDIA_ONLY", "false")
    model.ainvoke.return_value["parsed"].update(location="Lake Tahoe")
    _, target, _ = events("When was Lake Tahoe driest?")
    assert target["name"] == "Lake Tahoe, USA"


def test_no_local_bypass(monkeypatch):
    monkeypatch.setattr(preflight, "API_KEY", None)
    result, = events("When was Dal Lake driest?")
    assert "API key" in result["message"]


def test_provider_failure_is_private(model):
    model.ainvoke.side_effect = TimeoutError("private error")
    result, = events("Which year had the least surface water in Dal Lake?")
    assert result["type"] == "unsupported"
    assert "try again" in result["message"]
    assert "private error" not in str(result)


def test_model_cannot_silently_drop_a_known_place():
    result, = events("When were Dal Lake and Bhatsa Reservoir driest?")
    assert "one place" in result["message"]


@pytest.fixture
def search(monkeypatch, model):
    import httpx
    from investigation.nominatim import Geocoder

    model.ainvoke.return_value["parsed"].update(location="Chilika Lake")
    monkeypatch.setattr(preflight, "geocoder", Geocoder("https://test.invalid/search"))
    model_pool.MODELS[0].rpm = 3
    get = AsyncMock()
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    return get


def response(rows, status=200):
    import httpx

    return httpx.Response(status, json=rows, request=httpx.Request("GET", "https://test.invalid"))


lake = dict(display_name="Chilika Lake, Odisha, India", lat="19.6853195", lon="85.2503699",
            category="water", type="lagoon", address={"country_code": "in"})
question = "When was Chilika Lake driest?"


@pytest.mark.parametrize("location", ["Kesar Lake", "Kesar Lake, Pune, Maharashtra", "Dal Lake, Dharamshala"])
def test_full_location_reaches_map_search(search, model, location):
    model.ainvoke.return_value["parsed"].update(location=location, first_year=2023, last_year=2023,
                                               objective="visible_water_area")
    search.return_value = response([dict(lake, display_name=location)])
    scope, target, _ = events(f"Water cover of {location} in 2023")
    assert search.await_args.kwargs["params"]["q"] == location.casefold()
    assert target["name"] == location
    assert (scope["first_year"], scope["last_year"], scope["quarters"]) == (2023, 2023, 4)


def test_dynamic_location_and_cache(search, model):
    model.ainvoke.return_value["parsed"].update(location="Chilika Lake, Odisha")
    search.return_value = response([lake, dict(lake, category="tourism")])
    for cached in [False, True]:
        _, location, end = events("When was Chilika Lake in Odisha driest?")
        assert location["name"] == lake["display_name"]
        assert location["latitude"] == float(lake["lat"])
        assert location["longitude"] == float(lake["lon"])
        assert location["cached"] is cached
        assert "OpenStreetMap" in location["attribution"] in end["message"]
    search.assert_awaited_once()
    args = search.await_args.kwargs
    assert args["params"]["q"] == "chilika lake, odisha"
    assert args["params"]["countrycodes"] == "in"
    assert "EarthWatch" in args["headers"]["User-Agent"]


@pytest.mark.parametrize("rows,reason", [
    ([], "couldn't find"),
    ([lake, dict(lake, display_name="Another lake")], "Several"),
    ([dict(lake, category="amenity")], "couldn't find"),
    ([dict(lake, address={})], "couldn't find"),
    ([dict(lake, address={"country_code": "us"})], "only locations in India"),
    ([dict(lake, lon="181")], "unavailable"),
    ([dict(lake, lat=None)], "unavailable"),
    ([{k: v for k, v in lake.items() if k != "lon"}], "unavailable"),
])
def test_bad_search_results(search, rows, reason):
    search.return_value = response(rows)
    result, = events(question)
    assert result["type"] == "unsupported"
    assert reason in result["message"]


def test_geocoder_failure_and_cooldown(search):
    search.side_effect = [TimeoutError(), response([], 429)]
    for _ in range(3):
        result, = events(question)
        assert "unavailable" in result["message"]
    assert search.await_count == 2


def test_geocoder_skipped_for_invalid_dates(search, model):
    model.ainvoke.return_value["parsed"].update(first_year=1900)
    events(question)
    search.assert_not_awaited()


@pytest.mark.parametrize("name,region,code,lat,lon", [
    ("São Paulo", "Brazil", "br", -23.5506507, -46.6333824),
    ("Auckland", "New Zealand", "nz", -36.852095, 174.7631803),
    ("Nairobi", "Kenya", "ke", -1.2864, 36.8172),
])
def test_worldwide_city_search(search, model, monkeypatch, name, region, code, lat, lon):
    monkeypatch.setenv("INDIA_ONLY", "false")
    model.ainvoke.return_value["parsed"].update(
        kind="city", location=f"{name}, {region}",
        objective="visible_water_area", observation="recent", first_year=0, last_year=0,
    )
    search.return_value = response([dict(
        display_name=f"{name}, {region}", lat=lat, lon=lon,
        category="place", type="city", address={"country_code": code},
    )])
    scope, target, _ = events(f"Water area in {name}, {region}")
    assert scope["observation"] == "recent"
    assert (target["latitude"], target["longitude"]) == (lat, lon)
    params = search.await_args.kwargs["params"]
    assert params["q"] == f"{name}, {region}".casefold()
    assert "countrycodes" not in params


def test_international_cache_separation_and_spacing(search, monkeypatch):
    import time

    starts = []

    def lookup(*args, **kwargs):
        starts.append(time.monotonic())
        return response([lake])

    search.side_effect = lookup
    events(question)
    monkeypatch.setenv("INDIA_ONLY", "false")
    events(question)
    assert "countrycodes" not in search.await_args.kwargs["params"]
    assert starts[1] - starts[0] >= 1


def test_concurrent_identical_queries_share_one_lookup(search):
    import asyncio

    async def lookup(*args, **kwargs):
        await asyncio.sleep(0)
        return response([lake])

    async def run():
        return await asyncio.gather(
            preflight.geocoder.search("Chilika Lake", True),
            preflight.geocoder.search("chilika lake", True),
        )

    search.side_effect = lookup
    first, second = asyncio.run(run())
    assert first[0] == second[0]
    assert (first[1], second[1]) == (False, True)
    search.assert_awaited_once()


def test_request_logs_isolate_streams_and_hide_inputs(model, caplog):
    caplog.set_level("INFO", logger="uvicorn.error.earthwatch")
    events("When was Dal Lake driest? private-question")
    events("When was Dal Lake driest?")
    records = [r for r in caplog.records if r.name == "uvicorn.error.earthwatch"]
    assert len({r.request_id for r in records}) == 2
    assert records[0].request_id != records[-1].request_id
    assert "event=preview_complete elapsed_ms=" in caplog.text
    assert "reason=local_quota" in caplog.text
    assert "private-question" not in caplog.text
    assert "Dal Lake" not in caplog.text
    assert "event=agent_output" not in caplog.text


def test_debug_agent_output(model, monkeypatch, caplog):
    caplog.set_level("DEBUG", logger="uvicorn.error.earthwatch")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-private-key")
    model.ainvoke.return_value["parsed"]["location"] = "Dal Lake, test-private-key"
    model.ainvoke.return_value["raw"].usage_metadata = {"input_tokens": 120, "output_tokens": 32}
    events("When was Dal Lake driest? private-question")
    record, = [r for r in caplog.records if "event=agent_output" in r.getMessage()]
    assert '"location":"Dal Lake, [redacted]"' in record.getMessage()
    assert "input_tokens=120 output_tokens=32" in record.getMessage()
    assert "private-question" not in caplog.text
    assert "test-private-key" not in caplog.text


def test_log_level_configuration(monkeypatch, caplog):
    caplog.set_level("INFO", logger="uvicorn.error.earthwatch")
    monkeypatch.setattr(preflight, "config", {"LOG_LEVEL": "debug"})
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    assert api.configure_logging().level == 10
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    assert api.configure_logging().level == 30
    monkeypatch.setenv("LOG_LEVEL", "invalid")
    with pytest.raises(ValueError, match="LOG_LEVEL must be"):
        api.configure_logging()


def test_provider_log_omits_exception_details(model, caplog):
    model.ainvoke.side_effect = TimeoutError("private-token")
    result, = events(question)
    assert "event=gemini_failed error=TimeoutError" in caplog.text
    assert "private-token" not in caplog.text + str(result)


def test_geocoder_logs_status_only(search, caplog):
    search.return_value = response([], 429)
    result, = events(question)
    assert "event=geocoder_failed error=HTTPStatusError status=429" in caplog.text
    assert "test.invalid" not in caplog.text + str(result)


def test_unexpected_error_ends_stream_safely(monkeypatch, caplog):
    async def broken(*args):
        raise RuntimeError("private-token")

    monkeypatch.setattr(preflight, "resolve_location", broken)
    result, = events("When was Dal Lake driest?")
    assert result["type"] == "unsupported"
    assert "event=failed error=RuntimeError function=broken" in caplog.text
    assert "private-token" not in caplog.text + str(result)


def test_cancelled_stream_propagates_cancellation(model, caplog):
    import asyncio

    caplog.set_level("INFO", logger="uvicorn.error.earthwatch")
    model.ainvoke.side_effect = asyncio.CancelledError()
    stream = api.investigate(api.Inquiry(question=question))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(stream)
    assert "event=cancelled" in caplog.text
    assert "event=failed" not in caplog.text


def test_google_server_error_logs_redacted_message(model, monkeypatch, caplog):
    from langchain_google_genai.chat_models import GoogleAPIError

    monkeypatch.setenv("GOOGLE_API_KEY", "test-private-key")
    model.ainvoke.side_effect = GoogleAPIError(503, {"error": {
        "status": "UNAVAILABLE",
        "message": f"Model overloaded.\nRetry later. {question} test-private-key "
                   "https://test.invalid/?key=secret-token Bearer private-token",
        "details": [{"debug": "raw-response"}],
    }})
    result, = events(question)
    record, = [r for r in caplog.records if "event=gemini_failed" in r.getMessage()]
    assert record.levelname == "ERROR"
    assert "error=GoogleAPIError" in record.getMessage()
    assert "http_status=503 status=UNAVAILABLE message=Model overloaded. Retry later." in record.getMessage()
    assert "\n" not in record.getMessage()
    for value in (question, "test-private-key", "test.invalid", "secret-token", "private-token", "raw-response"):
        assert value not in caplog.text
    assert result["type"] == "unsupported"
    assert "overloaded" not in str(result)


def test_wrapped_google_client_error_logs_provider_cause(model, caplog):
    from google.genai.errors import ClientError

    error = RuntimeError("private-wrapper")
    error.__cause__ = ClientError(429, {"error": {
        "status": "RESOURCE_EXHAUSTED", "message": "Quota exhausted.",
    }})
    model.ainvoke.side_effect = error
    events(question)
    assert "http_status=429 status=RESOURCE_EXHAUSTED message=Quota exhausted." in caplog.text
    assert "private-wrapper" not in caplog.text


@pytest.mark.parametrize("status", [429, 500, 503, 504])
def test_failover_skips_unhealthy_model(model, monkeypatch, status):
    from google.genai.errors import APIError

    primary, backup = [model_pool.Model(name, 15, 250_000, 500) for name in ("primary", "backup")]
    monkeypatch.setattr(model_pool, "MODELS", [primary, backup])
    model.ainvoke.return_value["raw"].usage_metadata = {"input_tokens": 450}
    model.ainvoke.side_effect = [APIError(status, {}), model.ainvoke.return_value, model.ainvoke.return_value]
    for _ in range(2):
        scope, _, end = events("When was Dal Lake driest?")
        assert scope["quarters"] == 20
        assert end["type"] == "preview_complete"
    assert (primary.used, backup.used) == (1, 2)
    assert backup.minute[0].tokens == 450


@pytest.mark.parametrize("status", [400, 401, 403])
def test_no_retry_for_bad_credentials_or_request(model, status):
    from google.genai.errors import APIError

    model_pool.MODELS.append(model_pool.Model("backup", 5, 250_000, 20))
    model.ainvoke.side_effect = APIError(status, {})
    result, = events(question)
    assert result["type"] == "unsupported"
    model.ainvoke.assert_awaited_once()


def test_distinct_attempts_are_bounded(model, monkeypatch):
    models = [model_pool.Model(str(i), 5, 250_000, 20) for i in range(5)]
    monkeypatch.setattr(model_pool, "MODELS", models)
    model.ainvoke.side_effect = TimeoutError()
    result, = events(question)
    assert result["type"] == "unsupported"
    assert [m.used for m in models] == [1, 1, 1, 0, 0]


def test_invalid_schema_retries_but_scope_rejection_does_not(model):
    model_pool.MODELS.append(model_pool.Model("backup", 5, 250_000, 20))
    model_pool.MODELS.append(model_pool.Model("spare", 5, 250_000, 20))
    result = model.ainvoke.return_value
    result["parsed"].update(objective="cause_or_drought")
    model.ainvoke.side_effect = [dict(result, parsed=None), result]
    refusal, = events("What caused drought at Dal Lake?")
    assert "drought" in refusal["message"]
    assert model.ainvoke.await_count == 2


@pytest.mark.parametrize("question,name,region,first,last", [
    ("surinsar lake jammu water cover area", "Surinsar Lake", "Jammu", 2025, 2025),
    ("Mansar Lake water cover in 2022", "Mansar Lake", "", 2022, 2022),
    ("Dal Lake Srinagar water cover in 2023", "Dal Lake", "Srinagar", 2023, 2023),
    ("Bhatsa Reservoir water spread 2024", "Bhatsa Reservoir", "", 2024, 2024),
    ("Surinsar Lake water extent 2021 to 2024", "Surinsar Lake", "", 2021, 2024),
])
def test_area_preview(model, question, name, region, first, last):
    model.ainvoke.return_value["parsed"].update(
        objective="visible_water_area", location=f"{name} {region}".strip(),
        first_year=first, last_year=last,
    )
    scope, target, _ = events(question)
    assert target["name"].startswith(name + ",")
    assert (scope["first_year"], scope["last_year"]) == (first, last)
    assert scope["quarters"] == 4 * (last - first + 1)


@pytest.mark.parametrize("rows,status", [
    ([], 422),
    ([lake, lake], 422),
    ([dict(lake, lon=None)], 503),
    ([dict(lake, lat="NaN")], 503),
])
def test_unresolved_target_never_returns_success(search, rows, status):
    search.return_value = response(rows)
    result = client.post(url, json={"question": question})
    assert result.status_code == status
    assert result.json()["type"] == "unsupported"


@pytest.mark.parametrize("name,kind,category,feature,address_type", [
    ("Bengaluru", "city", "boundary", "administrative", "city"),
    ("Jammu", "city", "place", "city", "city"),
    ("Mysuru District", "district", "boundary", "administrative", "state_district"),
    ("Bandipur National Park", "park", "boundary", "national_park", "national_park"),
    ("Bannerghatta Forest", "forest", "landuse", "forest", "forest"),
])
def test_green_cover(search, model, name, kind, category, feature, address_type):
    model.ainvoke.return_value["parsed"].update(
        kind=kind, objective="green_cover", location=name, first_year=2018, last_year=2019,
    )
    row = dict(lake, display_name=name, category=category, type=feature, addresstype=address_type)
    search.return_value = response([row, lake, dict(row, category="tourism", type="hotel")])
    scope, target, end = events(f"{name} green cover 2018 to 2019")
    assert "NDVI" in scope["metric"]
    assert target["name"] == name
    assert "Greenness" in end["message"]
    preflight.missing_quarters.assert_awaited_once_with(target["longitude"], target["latitude"], 2018, 2019)


def test_oversized_park(search, model):
    model.ainvoke.return_value["parsed"].update(kind="park", location="Example Park")
    search.return_value = response([dict(lake, category="boundary", type="national_park",
                                         boundingbox=[12, 14, 77, 78])])
    refusal, = events("Example Park water cover")
    assert "150 km" in refusal["message"]
    preflight.missing_quarters.assert_not_awaited()


@pytest.mark.parametrize("year", [2014, 2015, 2026, 2030])
def test_outside_complete_satellite_years(search, model, year):
    model.ainvoke.return_value["parsed"].update(first_year=year, last_year=year)
    refusal, = events(f"Chilika Lake water area {year}")
    assert "2016 through 2025" in refusal["message"]
    search.assert_not_awaited()
    preflight.missing_quarters.assert_not_awaited()


def test_model_cannot_clip_dates():
    refusal, = events("Dal Lake water area 2012 to 2025")
    assert "Sentinel-2" in refusal["message"]
    preflight.missing_quarters.assert_not_awaited()


def test_missing_scene_refuses_preview(caplog):
    caplog.set_level("INFO")
    preflight.missing_quarters.return_value = ["2021 Q2", "2024 Q4"]
    result = client.post(url, json={"question": "When was Dal Lake driest?"})
    assert result.status_code == 422
    assert "event=unsupported status=422" in caplog.text
    assert "2021 Q2, 2024 Q4" in result.json()["message"]


def test_catalogue_unavailable(caplog):
    caplog.set_level("INFO")
    preflight.missing_quarters.side_effect = TimeoutError("private")
    result = client.post(url, json={"question": "When was Dal Lake driest?"})
    assert result.status_code == 503
    assert "event=service_unavailable status=503" in caplog.text
    assert "event=unsupported" not in caplog.text
    assert "Sentinel-2" in result.json()["message"]
    assert "private" not in result.text


def test_inferred_state_is_not_sent_to_geocoder(search, model):
    model.ainvoke.return_value["parsed"].update(
        location="Bengaluru, Karnataka", kind="city", objective="visible_water_area",
        first_year=2024, last_year=2024,
    )
    search.return_value = response([dict(lake, display_name="Bengaluru", category="place", type="city")])
    _, target, _ = events("How much surface water was there across Bengaluru in 2024?")
    assert target["name"] == "Bengaluru"
    assert search.await_args.kwargs["params"]["q"] == "bengaluru"


def test_forest_uses_normal_extent_check(search, model):
    model.ainvoke.return_value["parsed"].update(
        location="Sundarbans", kind="forest", objective="green_cover",
    )
    search.return_value = response([dict(lake, display_name="Sundarbans", category="natural",
                                         type="wood", lat=22, lon=89, boundingbox=[21.7, 22.3, 88.7, 89.3])])
    region = region_events("Indian Sundarbans forest cover change from 2021 to 2025")
    assert 50_000 < region["side_meters"] < 100_000
    assert not region["requires_resize"]


@pytest.mark.parametrize("side, oversized", [(100_000, False), (100_001, False)])
def test_square_size_limit(side, oversized):
    # At the equator the padded longitude span determines the rounded side.
    half_width = (side - 0.5) / (2 * 1.2 * 111319.490793)
    region = preflight.square(0, 0, (-0.1, 0.1, -half_width, half_width))
    assert region["side_meters"] == side
    assert region["requires_resize"] is oversized


def region_events(question):
    result = client.post(url, json=dict(question=question, include_region=True))
    assert result.status_code == 200
    frames = [json.loads(line[5:]) for line in result.iter_lines() if line.startswith("data:")]
    assert [f["type"] for f in frames] == [
        "scope_checked", "location_resolved", "region_suggested", "preview_complete"]
    assert "boundingbox" not in frames[1]
    return frames[2]


def test_region_reuses_bounds(search):
    search.return_value = response([dict(lake, boundingbox=[19.6, 19.8, 85, 85.5])])
    for cached in (False, True):
        region = region_events(question)
        assert region["source"] == "nominatim"
        assert region["cached"] is cached
        assert region["latitude"] == pytest.approx(19.7)
        assert region["longitude"] == 85.25
        assert region["bounds"]["west"] == pytest.approx(84.95)
        assert 62000 < region["side_meters"] < 64000
        assert not region["requires_resize"]
    search.assert_awaited_once()


def test_registry_stream_before_lookup(search, model):
    import asyncio

    model.ainvoke.return_value["parsed"].update(location="Dal Lake")
    search.return_value = response([dict(lake, boundingbox=[34.06, 34.14, 74.85, 74.89])])

    async def read():
        response_stream = await api.investigate(api.Inquiry(question="Dal Lake", include_region=True))
        iterator = response_stream.body_iterator
        assert "scope_checked" in await anext(iterator)
        assert "location_resolved" in await anext(iterator)
        search.assert_not_awaited()
        region = json.loads((await anext(iterator))[5:])
        assert region["source"] == "nominatim"
        assert region["bounds"]["north"] == pytest.approx(34.148)
        assert not region["requires_resize"]
        assert "preview_complete" in await anext(iterator)

    asyncio.run(read())


@pytest.mark.parametrize("rows", [None, [], [dict(lake, boundingbox=[19, 20, 85, 86])]])
def test_manual_region_on_lookup_failure_or_mismatch(search, model, rows):
    model.ainvoke.return_value["parsed"].update(location="Dal Lake")
    if rows is None:
        search.side_effect = TimeoutError()
    else:
        search.return_value = response(rows)
    region = region_events("Dal Lake")
    assert region["source"] == "fallback"
    assert region["side_meters"] == 10000
    assert region["latitude"] == 34.09722


@pytest.mark.parametrize("extra", [
    {}, {"boundingbox": [19.6, 19.6, 85, 86]},
    {"osm_type": "node", "boundingbox": [19.6, 19.8, 85, 86]},
])
def test_point_only_extent_is_approximate(search, extra):
    search.return_value = response([dict(lake, **extra)])
    region = region_events(question)
    assert region["source"] == "fallback"
    assert region["longitude"] == float(lake["lon"])
    search.assert_awaited_once()


@pytest.mark.parametrize("question, observation", [
    ("Dal Lake water area", "recent"),
    ("Dal Lake water area on 14 May 2024", "2024-05-14"),
    ("Dal Lake water on 1 July 2026", "2026-07-01"),
])
def test_single_observation_skips_annual_preview(model, question, observation):
    model.ainvoke.return_value["parsed"].update(
        objective="visible_water_area", observation=observation, first_year=0, last_year=0,
    )
    scope, target, end = events(question)
    assert scope["observation"] == observation and "quarters" not in scope
    assert target["name"].startswith("Dal Lake") and "Confirm" in end["message"]
    preflight.missing_quarters.assert_not_called()


@pytest.mark.parametrize("observation", ["", "annual"])
def test_undated_water_query_defaults_to_recent(model, observation):
    model.ainvoke.return_value["parsed"].update(
        objective="visible_water_area", observation=observation, first_year=0, last_year=0,
    )
    scope, _, _ = events("Dal Lake water cover")
    assert scope["observation"] == "recent"
    preflight.missing_quarters.assert_not_called()


@pytest.mark.parametrize("question, observation", [
    ("Dal Lake water in 2024", "recent"),
    ("Dal Lake water on 31 February 2024", "2024-02-31"),
    ("Dal Lake water on 20 May 2023", "2024-05-20"),
])
def test_single_observation_preserves_explicit_period(model, question, observation):
    model.ainvoke.return_value["parsed"].update(objective="visible_water_area", observation=observation)
    refusal, = events(question)
    assert refusal["type"] == "unsupported"


@pytest.mark.parametrize("action, day, status", [
    ("mask", "", 200), ("date", "2024-05-14", 200), ("date", "2024-02-30", 422),
    ("date", "2099-01-01", 422), ("arbitrary", "", 503),
])
def test_follow_up_uses_bounded_context_and_typed_actions(model, action, day, status):
    model.ainvoke.return_value["parsed"] = dict(action=action, day=day)
    body = dict(question="Show that", place="Dal Lake", acquired="2024-05-14T05:00:00Z",
                history=["What is a mask?", "It highlights candidate water."])
    response = client.post("/api/v1/follow-ups", json=body)
    assert response.status_code == status
    assert json.loads(model.ainvoke.await_args.args[0][-1][1]) == body
    if status == 200:
        assert response.json() == dict(action=action, day=day)
    body["history"] *= 4
    assert client.post("/api/v1/follow-ups", json=body).status_code == 422


@pytest.mark.parametrize("objective,analysis", [
    ("green_cover", "vegetation"), ("water_and_vegetation", "combined"),
])
def test_observation_analysis(model, objective, analysis):
    model.ainvoke.return_value["parsed"].update(
        objective=objective, observation="recent", first_year=0, last_year=0,
    )
    scope, _, _ = events("Dal Lake green cover")
    assert scope["analysis"] == analysis
    assert scope["observation"] == "recent"
    preflight.missing_quarters.assert_not_awaited()


@pytest.mark.parametrize("phrase,latest", [
    ("2024 vs in 2020", 2024), ("2023 versus 2020", 2023),
    ("2020 vs.2024", 2024), ("2020vs2024", 2024), ("2020 compared to that in 2024", 2024),
    ("2020 compared with 2024", 2024), ("2020 vs. 2025", 2025),
])
def test_pair_checks_only_named_years(model, search, phrase, latest):
    model.ainvoke.return_value["parsed"].update(
        objective="green_cover", kind="city", location="Mumbai",
        first_year=latest, last_year=2020,
    )
    search.return_value = response([dict(lake, display_name="Mumbai", category="place",
                                         type="city", addresstype="city")])
    scope, _, _ = events(f"how much vegetation area in mumbai has changed in {phrase}")
    assert scope["endpoints_only"] and scope["quarters"] == 8
    assert (scope["first_year"], scope["last_year"]) == (2020, latest)
    assert [call.args[2:] for call in preflight.missing_quarters.await_args_list] == [
        (2020, 2020), (latest, latest),
    ]


@pytest.mark.parametrize("question", [
    "Compare green cover near Dal Lake from 2020 to 2024",
    "Water vs vegetation near Dal Lake from 2020 to 2024",
])
def test_inclusive_range_still_checks_every_year(model, question):
    model.ainvoke.return_value["parsed"].update(
        objective="green_cover", first_year=2020, last_year=2024,
    )
    scope, _, _ = events(question)
    assert not scope["endpoints_only"] and scope["quarters"] == 20
    assert preflight.missing_quarters.await_args.args[2:] == (2020, 2024)


@pytest.mark.parametrize("observation", ["2024-05-15", "annual", "2024-03-01"])
def test_explicit_iso_day_cannot_be_replaced(model, observation):
    model.ainvoke.return_value["parsed"].update(
        objective="visible_water_area", observation=observation, first_year=2024, last_year=2024,
    )
    refusal, = events("Dal Lake water on 2024-05-14")
    assert refusal["type"] == "unsupported"
    preflight.missing_quarters.assert_not_awaited()


def test_follow_up_preserves_explicit_day(model):
    model.ainvoke.return_value["parsed"] = dict(action="date", day="2024-05-15")
    body = dict(question="Show 2024-05-14", place="Dal Lake",
                acquired="2024-05-10T05:00:00Z", history=[])
    assert client.post("/api/v1/follow-ups", json=body).status_code == 422


def test_same_view_follow_ups_without_model(monkeypatch):
    monkeypatch.setattr(preflight, "API_KEY", "")
    for question, action in [("how much vegetation are there", "ndvi"), ("calculate ndvi too", "ndvi"),
                             ("how much vegitation are is there", "ndvi"), ("calcuate ndvi too", "ndvi"),
                             ("show water", "ndwi"), ("water to green ratio", "combined")]:
        response = client.post("/api/v1/follow-ups", json={
            "question": question, "place": "Bhatsa", "acquired": "2024-05-14T03:00:00Z"})
        assert response.json() == {"action": action, "day": ""}

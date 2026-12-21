import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import api
import model_pool
import preflight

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
        location="Dal Lake", region="", country="india", objective="minimum_annual_visible_water_area",
        first_year=2021, last_year=2025,
    ))
    monkeypatch.setattr(preflight, "date", FixedDate)
    monkeypatch.setattr(preflight, "API_KEY", "offline")
    monkeypatch.setattr(preflight, "build_parser", lambda name: parser)
    monkeypatch.setattr(model_pool, "MODELS", [model_pool.Model("fake", 1, 250_000, 20)])
    monkeypatch.setattr(preflight, "config", {})
    monkeypatch.delenv("INDIA_ONLY", raising=False)
    return parser


def events(question):
    response = client.post(url, json={"question": question})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]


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
    assert (scope["first_year"], scope["last_year"], scope["quarters"]) == (2021, 2025, 20)
    assert target == dict(type="location_resolved", name="Dal Lake, Srinagar",
                          latitude=34.09722, longitude=74.86278)
    assert end["type"] == "preview_complete"
    assert "limit" in events(question)[0]["message"]
    model.ainvoke.assert_awaited_once()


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
    (dict(location="Lake Victoria", country="outside_india"), "only locations in India"),
    (dict(location="Wular Lake"), "confirm the location"),
    (dict(location="Bhatsa Reservoir"), "confirm the location"),
    (dict(country="unknown"), "confirm the location"),
    (dict(first_year=2019), "24 quarters"),
    (dict(first_year=2026), "24 quarters"),
    (dict(last_year=2024), "ending in 2025"),
    (dict(objective="multiple_places"), "one lake"),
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


@pytest.mark.parametrize("setting,country", [
    (None, "outside_india"), ("true", "india"), ("typo", "outside_india"),
])
def test_india_policy_uses_registry(model, monkeypatch, setting, country):
    if setting:
        monkeypatch.setenv("INDIA_ONLY", setting)
    model.ainvoke.return_value["parsed"].update(location="Lake Tahoe", country=country)
    result, = events("When was Lake Tahoe driest?")
    assert "only locations in India" in result["message"]


def test_international_preview(model, monkeypatch):
    monkeypatch.setenv("INDIA_ONLY", "false")
    model.ainvoke.return_value["parsed"].update(location="Lake Tahoe", country="outside_india")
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
    assert "one lake" in result["message"]


@pytest.fixture
def search(monkeypatch, model):
    import httpx
    from nominatim import Geocoder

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


def test_dynamic_location_and_cache(search, model):
    model.ainvoke.return_value["parsed"].update(region="Odisha")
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


def test_geocoder_skipped_for_invalid_dates_and_foreign_queries(search, model):
    model.ainvoke.return_value["parsed"].update(first_year=1900)
    events(question)
    model.ainvoke.return_value["parsed"].update(first_year=2021, country="outside_india")
    events(question)
    search.assert_not_awaited()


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
        asyncio.run(anext(stream))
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

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api
import preflight

client = TestClient(api.app)
url = "/api/v1/investigations"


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


def test_globe_preview(monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 21)

    monkeypatch.setattr(preflight, "date", FixedDate)
    scope, target, end = events("In what year after 2020 was Dal Lake the driest?")
    assert scope["type"] == "scope_checked"
    assert (scope["first_year"], scope["last_year"], scope["quarters"]) == (2021, 2025, 20)
    assert target == dict(type="location_resolved", name="Dal Lake, Srinagar",
                          latitude=34.09722, longitude=74.86278)
    assert end["type"] == "preview_complete"
    assert events("When was Dal Lake at its smallest?")[1] == target
    assert events("Which year was Bhatsa Reservoir driest after 2019?")[0]["quarters"] == 24


@pytest.mark.parametrize("question", [
    "When was Lake Tahoe driest?", "When was Dal Lake driest after 1900?",
    "When was Dal Lake driest after 9999?", "What caused drought at Dal Lake?",
    "When was Dal Lake and Bhatsa Reservoir driest?",
])
def test_refusal_before_location(question):
    assert [event["type"] for event in events(question)] == ["unsupported"]


@pytest.mark.parametrize("body", [{}, {"question": "  "}, {"question": "x" * 501},
                                  {"question": "test", "user_id": "123"}])
def test_invalid_body(body):
    assert client.post(url, json=body).status_code == 422

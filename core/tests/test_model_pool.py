from datetime import date, timedelta

import httpx
from google.genai.errors import APIError

from investigation import model_pool
from investigation.model_pool import Model, Reservation, reserve


def test_rolling_windows_and_day_reset():
    model = Model("test", rpm=2, tpm=500, rpd=3)
    today = date(2026, 12, 21)
    assert model.available(0, today, 500)
    model.minute.append(Reservation(0, 300))
    assert not model.available(1, today, 201)
    assert model.available(1, today, 200)
    model.minute.append(Reservation(1, 100))
    assert not model.available(59, today, 1)
    assert model.available(60, today, 400)
    model.used = 3
    assert not model.available(61, today, 1)
    assert model.available(61, today + timedelta(days=1), 1)


def test_reserve_load_balances_and_protects_low_daily_pools(monkeypatch):
    models = [Model("lite", 1, 250_000, 500), Model("lite2", 1, 250_000, 500),
              Model("gemma", 30, 16_000, 14_400), Model("spare", 5, 250_000, 20)]
    monkeypatch.setattr(model_pool, "MODELS", models)
    assert reserve(set(), 100)[0].name == "lite"
    assert reserve(set(), 100)[0].name == "lite2"
    assert reserve(set(), 100)[0].name == "gemma"
    assert reserve({"gemma"}, 100)[0].name == "spare"
    assert reserve(set(), 250_001) is None


def test_provider_backoff_and_daily_exhaustion(monkeypatch):
    monkeypatch.setattr(model_pool, "monotonic", lambda: 100)
    model = Model("test", 5, 250_000, 20)
    today = date(2026, 12, 21)
    assert model.available(100, today, 500)
    response = httpx.Response(429, headers={"Retry-After": "180"})
    assert model.failover(APIError(429, {}, response))
    assert not model.available(279, today, 500)
    assert model.available(280, today, 500)
    assert model.failover(APIError(429, {"error": {"message": "RequestsPerDay limit"}}))
    assert not model.available(400, today, 500)
    assert model.available(400, today + timedelta(days=1), 500)

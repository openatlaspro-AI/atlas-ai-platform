from fastapi.testclient import TestClient

from atlas.apps.gateway.main import app
from atlas.apps.gateway.security import RateLimiter, TokenBucket, rbac_allows

client = TestClient(app)
KEY = "atlas-dev-key"


def test_healthz_open():
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_tasks_requires_api_key():
    r = client.post("/v1/tasks", json={"query": "on-time rate Toronto to Detroit"})
    assert r.status_code == 401


def test_tasks_runs_with_key():
    r = client.post(
        "/v1/tasks",
        json={"query": "Which carrier has the best on-time rate Toronto to Detroit?"},
        headers={"X-API-Key": KEY},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["trace_id"]
    assert body["route"] == "data"
    assert body["citations"]


def test_trace_retrievable():
    r = client.post(
        "/v1/tasks",
        json={"query": "What is the detention policy?"},
        headers={"X-API-Key": KEY},
    )
    tid = r.json()["trace_id"]
    r2 = client.get(f"/v1/traces/{tid}", headers={"X-API-Key": KEY})
    assert r2.status_code == 200
    assert r2.json()["spans"]


def test_metrics_prometheus_text():
    r = client.get("/metrics", headers={"X-API-Key": KEY})
    assert r.status_code == 200
    assert "atlas_tasks_total" in r.text


def test_missing_trace_404():
    r = client.get("/v1/traces/nope", headers={"X-API-Key": KEY})
    assert r.status_code == 404


# --- security units ---

def test_token_bucket_limits():
    b = TokenBucket(rate_per_min=60, capacity=2)
    assert b.allow()
    assert b.allow()
    assert not b.allow()  # capacity exhausted, no time elapsed


def test_rate_limiter_per_key():
    rl = RateLimiter(rate_per_min=1)
    # capacity == rate == 1, so second immediate call is denied
    assert rl.allow("k1")
    assert not rl.allow("k1")
    assert rl.allow("k2")  # different key has its own bucket


def test_rbac_prefix_match():
    assert rbac_allows(["/v1/tasks", "/healthz"], "/v1/tasks")
    assert not rbac_allows(["/v1/traces"], "/v1/tasks")

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.health import get_checks
from app.core.config import Settings
from app.core.health import Check
from app.main import app


def _ok(_: Settings) -> None:
    return None


def _fail(_: Settings) -> None:
    raise ConnectionError("password=segredo host=db.interno")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _use(checks: dict[str, Check]) -> None:
    app.dependency_overrides[get_checks] = lambda: checks


def test_health_ok_when_all_dependencies_respond(client: TestClient) -> None:
    _use({"database": _ok, "redis": _ok, "storage": _ok})
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body["checks"]) == {"database", "redis", "storage"}
    assert all(c["ok"] for c in body["checks"].values())


def test_health_503_and_degraded_when_one_dependency_fails(client: TestClient) -> None:
    _use({"database": _ok, "redis": _fail, "storage": _ok})
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"] == {
        "ok": False,
        "latency_ms": body["checks"]["redis"]["latency_ms"],
        "error": "ConnectionError",
    }


def test_health_never_leaks_error_messages(client: TestClient) -> None:
    _use({"database": _fail})
    resp = client.get("/health")
    assert "segredo" not in resp.text
    assert "db.interno" not in resp.text


def test_trace_id_is_returned_and_propagated(client: TestClient) -> None:
    _use({"database": _ok})
    generated = client.get("/health").headers["X-Trace-Id"]
    assert len(generated) == 32
    propagated = client.get("/health", headers={"X-Trace-Id": "abc123def456"})
    assert propagated.headers["X-Trace-Id"] == "abc123def456"
    rejected = client.get("/health", headers={"X-Trace-Id": "<script>"})
    assert rejected.headers["X-Trace-Id"] != "<script>"

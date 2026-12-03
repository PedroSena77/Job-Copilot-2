"""Importação manual de vagas (texto, arquivo, link), extração e edição, com Postgres real."""

import os
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.v1.resumes import _provider_or_none
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.storage import MemoryFileStore, get_file_store
from app.db.session import get_sessionmaker
from app.main import app
from app.models import AIRun
from app.services.fetch import Fetcher, get_fetcher
from app.services.jobs import process_job
from app.workers.dispatch import get_job_dispatcher
from tests.test_fake_job import SAMPLE_JOB
from tests.test_integration_resumes import (
    SpyProvider,
    _csrf,
    _db,
    _signup,
    _truncate,
    make_pdf,
    schema,  # noqa: F401  (fixture: aplica as migrações)
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

PAGE = "<html><body>" + "".join(f"<p>{ln}</p>" for ln in SAMPLE_JOB.splitlines()) + "</body></html>"


class Web:
    """Internet de mentira: guarda as requisições e responde com páginas fixas."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.ip = "93.184.215.14"

    def resolve(self, host: str, port: int) -> list[str]:
        return [self.ip]

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/vagas/42":
            return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)
        return httpx.Response(404)


@pytest.fixture
def web() -> Web:
    return Web()


@pytest.fixture
def spy() -> SpyProvider:
    return SpyProvider()


@pytest.fixture
def client(web: Web, spy: SpyProvider) -> Iterator[TestClient]:
    _truncate()
    store = MemoryFileStore()
    sent: list[OutgoingEmail] = []

    def run_now(job_id: Any) -> None:
        with get_sessionmaker()() as db:
            process_job(db, job_id, provider=spy)
            db.commit()

    app.dependency_overrides[get_email_sender] = lambda: type(
        "S", (), {"send": lambda self, m: sent.append(m)}
    )()
    app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_job_dispatcher] = lambda: run_now
    app.dependency_overrides[_provider_or_none] = lambda: spy
    app.dependency_overrides[get_fetcher] = lambda: Fetcher(
        resolve=web.resolve, transport=httpx.MockTransport(web.handle)
    )
    app.state.test_store = store
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate()


def _text(client: TestClient, text: str = SAMPLE_JOB, **extra: Any) -> httpx.Response:
    resp: httpx.Response = client.post(
        "/api/v1/jobs/text", json={"text": text, **extra}, headers=_csrf(client)
    )
    return resp


def _url(client: TestClient, url: str) -> httpx.Response:
    resp: httpx.Response = client.post("/api/v1/jobs/url", json={"url": url}, headers=_csrf(client))
    return resp


def test_pasted_text_is_extracted_with_evidence_and_masked_contacts(
    client: TestClient, spy: SpyProvider
) -> None:
    _signup(client)
    resp = _text(client, source_url="https://lumen.example/vagas/1?utm_source=linkedin")
    assert resp.status_code == 202
    job_id = resp.json()["id"]
    assert resp.json()["source"] == "manual_text"

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["extraction_status"] == "ready"
    assert (job["title"], job["company"], job["work_mode"]) == (
        "Desenvolvedor(a) Python Pleno",
        "Lumen Analytics",
        "hybrid",
    )
    assert job["salary"] == {"raw": "R$ 9.000 a R$ 12.000"}
    assert job["source_url"] == "https://lumen.example/vagas/1"
    assert job["requirements"][0]["priority"] == "mandatory"
    assert all(r["evidence"] for r in job["requirements"])
    assert any(k["term"] == "PostgreSQL" for k in job["ats_keywords"])
    assert job["responsibilities"] and job["ai_simulated"] is True
    assert "recrutamento@lumen.example" in job["description_raw"]  # original fica no app
    assert "recrutamento@lumen.example" not in spy.prompts[0]  # mas não vai para a IA
    assert "3456-7890" not in spy.prompts[0]
    with _db() as db:
        run = db.scalars(select(AIRun)).one()
        assert (run.purpose, run.entity_type, run.status) == ("extract_job", "job", "ok")


def test_import_requires_ai_consent_and_enough_text(client: TestClient) -> None:
    _signup(client, ai=False)
    assert _text(client).status_code == 403
    _signup(client, email="outra@example.com")
    assert _text(client, "curto demais").status_code == 422
    resp = _text(client, SAMPLE_JOB, source_url="ftp://x.example/1")
    assert resp.status_code == 400 and "http" in resp.json()["detail"]


def test_same_job_twice_points_to_the_existing_one(client: TestClient, web: Web) -> None:
    _signup(client)
    first = _text(client).json()["id"]
    again = _text(client)
    assert again.status_code == 409
    assert again.json()["detail"] == {"message": "Você já importou esta vaga.", "job_id": first}

    by_url = _url(client, "https://carreiras.example.com/vagas/42?utm_campaign=x").json()["id"]
    calls = len(web.requests)
    repeated = _url(client, "https://carreiras.example.com/vagas/42#detalhes")
    assert repeated.status_code == 409 and repeated.json()["detail"]["job_id"] == by_url
    assert len(web.requests) == calls  # vaga repetida nem abre o site de novo


def test_link_import_reads_one_page(client: TestClient, web: Web) -> None:
    _signup(client)
    resp = _url(client, "https://carreiras.example.com/vagas/42")
    assert resp.status_code == 202
    job = client.get(f"/api/v1/jobs/{resp.json()['id']}").json()
    assert job["source"] == "manual_url" and job["title"] == "Desenvolvedor(a) Python Pleno"
    assert [r.url.path for r in web.requests] == ["/robots.txt", "/vagas/42"]


def test_blocked_sites_and_internal_addresses_get_friendly_errors(
    client: TestClient, web: Web
) -> None:
    _signup(client)
    resp = _url(client, "https://www.linkedin.com/jobs/view/3912345678")
    assert resp.status_code == 400 and "Colar texto" in resp.json()["detail"]
    web.ip = "10.1.2.3"
    resp = _url(client, "https://intranet.example.com/vagas/42")
    assert resp.status_code == 400 and "endereço interno" in resp.json()["detail"]
    assert web.requests == []
    assert client.get("/api/v1/jobs").json() == []


def test_pdf_file_import(client: TestClient) -> None:
    _signup(client)
    lines = [ln.replace("ã", "a").replace("ç", "c") for ln in SAMPLE_JOB.splitlines()]
    resp = client.post(
        "/api/v1/jobs/file", files={"file": ("vaga.pdf", make_pdf(lines))}, headers=_csrf(client)
    )
    assert resp.status_code == 202
    job = client.get(f"/api/v1/jobs/{resp.json()['id']}").json()
    assert job["source"] == "manual_file" and job["extraction_status"] == "ready"
    store: MemoryFileStore = app.state.test_store
    assert next(iter(store.files)).endswith(f"/jobs/{job['id']}.pdf")

    bad = client.post("/api/v1/jobs/file", files={"file": ("x.txt", b"oi")}, headers=_csrf(client))
    assert bad.status_code == 400 and "arquivo da vaga" in bad.json()["detail"]

    client.delete(f"/api/v1/jobs/{job['id']}", headers=_csrf(client))
    assert store.files == {}


def test_user_edits_survive_a_new_extraction(client: TestClient) -> None:
    _signup(client)
    job_id = _text(client).json()["id"]
    h = _csrf(client)
    edited = client.patch(
        f"/api/v1/jobs/{job_id}",
        json={"company": "Lumen S.A.", "salary": {"raw": "R$ 10 mil"}},
        headers=h,
    ).json()
    assert edited["company"] == "Lumen S.A." and edited["user_edited"] is True

    reqs = edited["requirements"]
    mine = client.post(
        f"/api/v1/jobs/{job_id}/requirements",
        json={"requirement": "Morar em SP", "category": "location", "priority": "mandatory"},
        headers=h,
    ).json()
    changed = client.patch(
        f"/api/v1/job-requirements/{reqs[0]['id']}",
        json={"priority": "bonus", "is_eliminatory": True},
        headers=h,
    ).json()
    assert (changed["priority"], changed["user_edited"]) == ("bonus", True)
    client.delete(f"/api/v1/job-requirements/{reqs[1]['id']}", headers=h)

    assert client.post(f"/api/v1/jobs/{job_id}/extract", headers=h).status_code == 202
    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["company"] == "Lumen S.A." and job["salary"] == {"raw": "R$ 10 mil"}
    texts = [r["requirement"] for r in job["requirements"]]
    assert "Morar em SP" in texts
    assert texts.count(reqs[0]["requirement"]) == 1  # o editado não é duplicado
    assert next(r for r in job["requirements"] if r["id"] == reqs[0]["id"])["priority"] == "bonus"
    assert mine["id"] in {r["id"] for r in job["requirements"]}


def test_jobs_are_private(client: TestClient) -> None:
    _signup(client)
    job_id = _text(client).json()["id"]
    req_id = client.get(f"/api/v1/jobs/{job_id}").json()["requirements"][0]["id"]
    _signup(client, email="intrusa@example.com")
    assert client.get("/api/v1/jobs").json() == []
    assert client.get(f"/api/v1/jobs/{job_id}").status_code == 404
    h = _csrf(client)
    assert client.patch(f"/api/v1/jobs/{job_id}", json={"title": "x"}, headers=h).status_code == 404
    assert client.delete(f"/api/v1/job-requirements/{req_id}", headers=h).status_code == 404


def test_extraction_failure_is_reported(client: TestClient, spy: SpyProvider) -> None:
    from app.ai.provider import ProviderError

    def broken(system: str, prompt: str, *, max_tokens: int) -> Any:
        raise ProviderError("http_529")

    spy.complete = broken  # type: ignore[method-assign]
    _signup(client)
    job = client.get(f"/api/v1/jobs/{_text(client).json()['id']}").json()
    assert job["extraction_status"] == "failed"
    assert job["error"] == "A IA não conseguiu ler a vaga agora. Tente novamente."

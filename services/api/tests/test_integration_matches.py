"""Análise de aderência ponta a ponta: currículo confirmado + vaga + perfil → score explicado."""

import json
import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api.v1.resumes import _provider_or_none
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.storage import MemoryFileStore, get_file_store
from app.db.session import get_sessionmaker
from app.main import app
from app.models import AIRun, Match
from app.services.jobs import process_job
from app.services.resumes import process_resume
from app.workers.dispatch import get_job_dispatcher, get_resume_dispatcher
from tests.test_ai_layer import SAMPLE_CV
from tests.test_fake_job import SAMPLE_JOB
from tests.test_integration_resumes import (
    ScriptedProvider,
    SpyProvider,
    _csrf,
    _db,
    _signup,
    _truncate,
    _upload,
    make_docx,
    schema,  # noqa: F401  (fixture: aplica as migrações)
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]


class Holder:
    """Permite trocar a IA no meio do teste (a simulada lê CV e vaga; o roteiro testa a análise)."""

    def __init__(self) -> None:
        self.provider: Any = SpyProvider()


@pytest.fixture
def ai() -> Holder:
    return Holder()


@pytest.fixture
def client(ai: Holder) -> Iterator[TestClient]:
    _truncate()
    store = MemoryFileStore()
    sent: list[OutgoingEmail] = []

    def run_resume(resume_id: Any) -> None:
        with get_sessionmaker()() as db:
            process_resume(db, resume_id, provider=ai.provider, store=store)
            db.commit()

    def run_job(job_id: Any) -> None:
        with get_sessionmaker()() as db:
            process_job(db, job_id, provider=ai.provider)
            db.commit()

    app.dependency_overrides[get_email_sender] = lambda: type(
        "S", (), {"send": lambda self, m: sent.append(m)}
    )()
    app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_resume_dispatcher] = lambda: run_resume
    app.dependency_overrides[get_job_dispatcher] = lambda: run_job
    app.dependency_overrides[_provider_or_none] = lambda: ai.provider
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate()


def _setup(client: TestClient, *, confirm: bool = True) -> tuple[str, str]:
    """Cria conta, perfil, currículo confirmado e uma vaga lida. Devolve (resume_id, job_id)."""
    _signup(client)
    h = _csrf(client)
    client.put(
        "/api/v1/profile",
        json={"seniority": "mid", "work_modes": ["hybrid", "remote"], "locations": ["São Paulo"]},
        headers=h,
    )
    resume_id = _upload(client, make_docx(SAMPLE_CV)).json()["id"]
    if confirm:
        client.post(f"/api/v1/resumes/{resume_id}/confirm", headers=h)
    job_id = client.post("/api/v1/jobs/text", json={"text": SAMPLE_JOB}, headers=h).json()["id"]
    return resume_id, job_id


def _match(client: TestClient, job_id: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/api/v1/jobs/{job_id}/match", json=body, headers=_csrf(client))


def test_full_analysis_is_explained_and_traceable(client: TestClient, ai: Holder) -> None:
    resume_id, job_id = _setup(client)
    resp = _match(client, job_id)
    assert resp.status_code == 201, resp.text
    m = resp.json()

    assert isinstance(m["overall_score"], int) and 0 <= m["overall_score"] <= 100
    assert m["resume_id"] == resume_id and m["scoring_version"] == "v1"
    assert m["ai_simulated"] is True and m["stale"] is False

    dims = {d["key"]: d for d in m["dimensions"]}
    assert list(dims) == ["skills", "experience", "seniority", "location", "language", "sector"]
    assert sum(d["weight"] for d in dims.values()) == pytest.approx(1.0, abs=1e-3)
    assert dims["seniority"]["score"] == 100  # pleno x pleno
    assert dims["location"]["score"] == 100  # híbrido aceito, São Paulo
    assert dims["sector"]["score"] is None and dims["sector"]["weight"] == 0
    assert any("Setor: não avaliável" in line for line in m["limitations"])

    reqs = {r["requirement"]: r for r in m["requirements"]}
    pg = reqs["Conhecimento em PostgreSQL e Docker"]
    assert pg["status"] == "evidenced" and pg["sources"]
    assert all(s["label"] for s in pg["sources"])
    assert reqs["Inglês avançado obrigatório"]["status"] == "evidenced"
    education = reqs["Formação superior em Computação ou áreas afins"]
    assert education["status"] in {"missing", "partial"}
    assert reqs["Kafka"]["status"] == "missing" and reqs["Kafka"]["sources"] == []

    gaps = [g["requirement"] for g in m["critical_gaps"]]
    missing_mandatory = [
        r for r in m["requirements"] if r["priority"] == "mandatory" and r["status"] == "missing"
    ]
    assert len(gaps) == len(missing_mandatory)
    assert m["penalty"] == min(15 * len(gaps), 45)
    assert m["overall_score"] == max(0, min(100, int(m["base_score"] - m["penalty"] + 0.5)))
    assert m["strengths"] and all(s["sources"] for s in m["strengths"])

    prompt = ai.provider.prompts[-1]
    assert "ana.souza@example.com" not in prompt and "98765-4321" not in prompt
    with _db() as db:
        run = db.scalars(select(AIRun).where(AIRun.purpose == "match")).one()
        assert run.entity_type == "job" and run.status == "ok"

    assert client.get(f"/api/v1/jobs/{job_id}/match").json()["id"] == m["id"]
    listed = client.get("/api/v1/jobs").json()
    assert listed[0]["match_score"] == m["overall_score"]


def test_invented_ids_are_discarded(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    reqs = client.get(f"/api/v1/jobs/{job_id}").json()["requirements"]
    answer = {
        "requirement_assessments": [
            # fonte inventada: "atende" sem fonte válida vira "não atende"
            {
                "job_requirement_id": "req-1",
                "status": "evidenced",
                "source_resume_item_ids": ["cv-999"],
            },
            {
                "job_requirement_id": "req-2",
                "status": "partial",
                "source_resume_item_ids": ["cv-1", "x"],
            },
            {
                "job_requirement_id": "req-404",
                "status": "evidenced",
                "source_resume_item_ids": ["cv-1"],
            },
            {
                "job_requirement_id": "req-3",
                "status": "missing",
                "source_resume_item_ids": ["cv-1"],
            },
        ],
        "sector_match": "same",
        "strengths": [
            {"summary": "Inventado", "source_resume_item_ids": ["cv-777"]},
            {"summary": "Real", "source_resume_item_ids": ["cv-1"]},
        ],
        "explanation": "ok",
    }
    ai.provider = ScriptedProvider([json.dumps(answer)])
    m = _match(client, job_id).json()

    by_id = {r["job_requirement_id"]: r for r in m["requirements"]}
    first, second, third = (by_id[r["id"]] for r in reqs[:3])
    assert first["status"] == "missing" and "Sem evidência válida" in first["rationale"]
    assert second["status"] == "partial" and len(second["sources"]) == 1
    assert third["status"] == "missing" and third["sources"] == []
    others = [by_id[r["id"]] for r in reqs[3:]]
    assert all(r["status"] == "not_assessable" for r in others)  # a IA não avaliou
    assert [s["summary"] for s in m["strengths"]] == ["Real"]
    assert len(m["requirements"]) == len(reqs)  # o requisito inventado não aparece
    assert "req-404" not in json.dumps(m)


def test_eliminatory_gap_caps_the_score(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    h = _csrf(client)
    req = client.post(
        f"/api/v1/jobs/{job_id}/requirements",
        json={
            "requirement": "Certificação CPA-20",
            "category": "certification",
            "priority": "mandatory",
            "is_eliminatory": True,
        },
        headers=h,
    ).json()
    m = _match(client, job_id).json()
    assert (
        next(r for r in m["requirements"] if r["job_requirement_id"] == req["id"])["status"]
        == "missing"
    )
    assert m["eliminatory_cap"] is True and m["overall_score"] <= 40
    gap = next(g for g in m["critical_gaps"] if g["job_requirement_id"] == req["id"])
    assert gap["is_eliminatory"] is True


def test_analysis_needs_confirmed_items_requirements_and_consent(client: TestClient) -> None:
    _, job_id = _setup(client, confirm=False)
    resp = _match(client, job_id)
    assert resp.status_code == 400 and "Confirme os itens" in resp.json()["detail"]

    h = _csrf(client)
    for r in client.get(f"/api/v1/jobs/{job_id}").json()["requirements"]:
        client.delete(f"/api/v1/job-requirements/{r['id']}", headers=h)
    resume_id = client.get("/api/v1/resumes").json()[0]["id"]
    client.post(f"/api/v1/resumes/{resume_id}/confirm", headers=h)
    resp = _match(client, job_id)
    assert resp.status_code == 400 and "requisitos" in resp.json()["detail"]

    _signup(client, email="sem-ia@example.com", ai=False)
    other = client.post(
        "/api/v1/jobs/text", json={"text": SAMPLE_JOB}, headers=_csrf(client)
    ).status_code
    assert other == 403
    assert _match(client, job_id).status_code == 403  # consentimento vem antes de tudo

    _signup(client, email="sem-cv@example.com")
    new_job = client.post("/api/v1/jobs/text", json={"text": SAMPLE_JOB}, headers=_csrf(client))
    resp = _match(client, new_job.json()["id"])
    assert resp.status_code == 400 and "currículo" in resp.json()["detail"]


def test_new_analysis_replaces_old_and_edits_mark_it_stale(client: TestClient) -> None:
    _, job_id = _setup(client)
    first = _match(client, job_id).json()
    req = client.get(f"/api/v1/jobs/{job_id}").json()["requirements"][0]
    client.patch(
        f"/api/v1/job-requirements/{req['id']}", json={"priority": "bonus"}, headers=_csrf(client)
    )
    assert client.get(f"/api/v1/jobs/{job_id}/match").json()["stale"] is True

    second = _match(client, job_id).json()
    assert second["id"] != first["id"] and second["stale"] is False
    with _db() as db:
        assert db.scalar(select(func.count()).select_from(Match)) == 1


def test_deleting_a_cited_item_removes_the_analysis(client: TestClient) -> None:
    resume_id, job_id = _setup(client)
    m = _match(client, job_id).json()
    cited = next(s["id"] for r in m["requirements"] for s in r["sources"])
    resp = client.delete(f"/api/v1/resume-items/{cited}", headers=_csrf(client))
    assert resp.status_code == 200 and "refaça a análise" in resp.json()["message"]
    assert client.get(f"/api/v1/jobs/{job_id}/match").status_code == 404
    assert client.delete(f"/api/v1/resumes/{resume_id}", headers=_csrf(client)).status_code == 200


def test_analyses_are_private(client: TestClient) -> None:
    _, job_id = _setup(client)
    _match(client, job_id)
    _signup(client, email="intrusa@example.com")
    assert client.get(f"/api/v1/jobs/{job_id}/match").status_code == 404
    assert _match(client, job_id).status_code == 404

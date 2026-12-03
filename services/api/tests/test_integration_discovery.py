"""Descoberta ponta a ponta: catálogo, coleta, pré-filtro, buscas salvas, importação."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.api.v1.resumes import _provider_or_none
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.storage import MemoryFileStore, get_file_store
from app.db.session import get_sessionmaker
from app.main import app
from app.models import BoardJob, CompanyBoard, ConnectorRun, DiscoveredJob
from app.models.enums import BoardDiscoveredVia
from app.services.discovery import catalog
from app.services.discovery.ats_clients import AtsClient, BoardFetchFailed, BoardNotFound, RawJob
from app.services.discovery.service import expire_old
from app.services.jobs import process_job
from app.workers import tasks
from app.workers.dispatch import get_job_dispatcher
from tests.test_fake_job import SAMPLE_JOB
from tests.test_integration_resumes import (
    PASSWORD,
    SpyProvider,
    _csrf,
    _db,
    _truncate,
    schema,  # noqa: F401
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)


def raw(ext: str, title: str, location: str | None, mode: str | None, text: str = "") -> RawJob:
    return RawJob(
        external_id=ext,
        title=title,
        url=f"https://job-boards.greenhouse.io/lumen/jobs/{ext}",
        location=location,
        work_mode=mode,
        department="Engenharia",
        description=text or f"{title}\n\n{SAMPLE_JOB}",
        posted_at=NOW,
    )


class FakeAts(AtsClient):
    """Internet de mentira: quadros fixos por token."""

    def __init__(self) -> None:
        super().__init__()
        self.boards: dict[str, Any] = {
            "lumen": (
                "Lumen Analytics",
                [
                    raw("1", "Desenvolvedor Python Pleno", "Remote - Brazil", "remote"),
                    raw(
                        "2",
                        "Engenheira de Dados Sênior",
                        "São Paulo, SP",
                        "hybrid",
                        "Spark e Python",
                    ),
                    raw("3", "Desenvolvedor Python", "Recife, PE", "onsite"),
                    raw("4", "Designer de Produto", "Remote", "remote", "Figma"),
                ],
            ),
        }
        self.calls: list[str] = []

    def greenhouse(self, token: str) -> tuple[str | None, list[RawJob]]:
        self.calls.append(token)
        value = self.boards.get(token)
        if value is None:
            raise BoardNotFound(token)
        if value == "falha":
            raise BoardFetchFailed("http_503")
        return value  # type: ignore[no-any-return]

    def lever(self, site: str, *, eu: bool = False) -> tuple[str | None, list[RawJob]]:
        return self.greenhouse(site)


@pytest.fixture
def ats() -> FakeAts:
    return FakeAts()


@pytest.fixture
def client(ats: FakeAts, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    _truncate()
    with _db() as db:
        db.execute(delete(CompanyBoard))  # catálogo é global: começa vazio no teste
        db.commit()
    spy = SpyProvider()
    sent: list[OutgoingEmail] = []

    def run_job(job_id: Any) -> None:
        with get_sessionmaker()() as db:
            process_job(db, job_id, provider=spy)
            db.commit()

    app.dependency_overrides[get_email_sender] = lambda: type(
        "S", (), {"send": lambda self, m: sent.append(m)}
    )()
    app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
    app.dependency_overrides[get_file_store] = MemoryFileStore
    app.dependency_overrides[get_job_dispatcher] = lambda: run_job
    app.dependency_overrides[_provider_or_none] = lambda: spy
    monkeypatch.setattr(tasks, "get_ats_client", lambda: ats)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate()
    with _db() as db:
        db.execute(delete(CompanyBoard))
        db.commit()


def _signup(
    client: TestClient, email: str = "pessoa@example.com", *, discovery: bool = True
) -> None:
    client.cookies.clear()
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    items = [
        {"purpose": "terms", "granted": True},
        {"purpose": "ai_processing", "granted": True},
        {"purpose": "job_discovery", "granted": discovery},
    ]
    client.put("/api/v1/consents", json={"items": items}, headers=_csrf(client))
    client.put(
        "/api/v1/profile",
        json={"seniority": "mid", "work_modes": ["remote", "hybrid"], "locations": ["São Paulo"]},
        headers=_csrf(client),
    )


def _collect() -> dict[str, int]:
    result: dict[str, int] = tasks.collect_boards()
    return result


def _add_board(board: str = "lumen") -> None:
    with _db() as db:
        catalog.register_board(db, "greenhouse", board, BoardDiscoveredVia.MANUAL_URL)
        db.commit()


SEARCH = {"name": "Python", "keywords": ["python"], "seniority": ["mid"]}


def test_seed_is_idempotent_and_collection_tracks_board_health(
    client: TestClient, ats: FakeAts
) -> None:
    with _db() as db:
        first = catalog.seed_catalog(db)
        assert first >= 4 and catalog.seed_catalog(db) == 0
        db.commit()
    ats.boards["nubank"] = "falha"  # demais quadros da semente não existem no teste → inválidos
    _add_board()
    summary = _collect()
    assert summary["new_jobs"] == 4
    with _db() as db:
        boards = {b.board_token: b for b in db.scalars(select(CompanyBoard))}
        assert boards["lumen"].company_name == "Lumen Analytics"
        assert boards["lumen"].last_job_count == 4
        assert boards["bees"].status == "invalid"
        assert boards["nubank"].consecutive_failures == 1 and boards["nubank"].status == "active"
        runs = db.scalars(select(ConnectorRun).where(ConnectorRun.status == "ok")).all()
        assert [r.items_new for r in runs] == [4]

    # coleta seguinte no mesmo dia não consulta de novo (uma vez por dia)
    calls = len(ats.calls)
    _collect()
    assert len(ats.calls) == calls

    # um dia depois: a vaga 4 sumiu do quadro → fechada
    ats.boards["lumen"] = ("Lumen Analytics", ats.boards["lumen"][1][:3])
    with _db() as db:
        db.execute(update(CompanyBoard).values(last_checked_at=NOW - timedelta(days=2)))
        db.commit()
    _collect()
    with _db() as db:
        closed = db.scalars(select(BoardJob).where(BoardJob.closed_at.is_not(None))).all()
        assert [j.external_id for j in closed] == ["4"]
        db.execute(update(CompanyBoard).values(last_checked_at=None))
        db.execute(
            update(CompanyBoard)
            .where(CompanyBoard.board_token == "nubank")
            .values(consecutive_failures=4)
        )
        db.commit()
    _collect()
    with _db() as db:
        nubank = db.scalars(select(CompanyBoard).where(CompanyBoard.board_token == "nubank")).one()
        assert nubank.status == "inactive"


def test_saved_search_finds_catalog_jobs_with_reasons(client: TestClient, ats: FakeAts) -> None:
    _add_board()
    _collect()
    _signup(client)
    resp = client.post("/api/v1/saved-searches", json=SEARCH, headers=_csrf(client))
    assert resp.status_code == 201, resp.text
    assert resp.json()["new_discoveries"] == 2

    items = client.get("/api/v1/discovered-jobs").json()
    titles = [i["title"] for i in items]
    assert titles == [
        "Desenvolvedor Python Pleno",
        "Engenheira de Dados Sênior",
    ]  # ordem por pré-relevância
    top = items[0]
    assert top["prefilter_score"] == 95 and top["company"] == "Lumen Analytics"
    assert "Palavra-chave no título: python" in top["prefilter_reasons"]
    assert top["search_name"] == "Python" and top["source"] == "greenhouse"
    # Recife presencial ficou de fora (modelo e local), Designer não tem a palavra-chave
    assert "Desenvolvedor Python" not in titles

    status = client.get("/api/v1/discovery/status").json()
    assert status["consent"] is True and status["searches"] == 1
    assert status["companies_in_catalog"] == 1 and status["open_jobs_in_catalog"] == 4

    # nova vaga no quadro → entra sozinha na próxima coleta
    company, jobs = ats.boards["lumen"]
    ats.boards["lumen"] = (
        company,
        [*jobs, raw("5", "Python Developer", "Remote", "remote")],
    )
    with _db() as db:
        db.execute(update(CompanyBoard).values(last_checked_at=None))
        db.commit()
    assert _collect()["discovered"] == 1
    assert len(client.get("/api/v1/discovered-jobs").json()) == 3


def test_discovery_needs_its_own_consent(client: TestClient) -> None:
    _add_board()
    _collect()
    _signup(client, discovery=False)
    resp = client.post("/api/v1/saved-searches", json=SEARCH, headers=_csrf(client))
    assert resp.status_code == 403
    assert client.get("/api/v1/discovery/status").json()["consent"] is False
    with _db() as db:  # mesmo com busca no banco, sem consentimento nada é descoberto
        from app.models import SavedSearch, User

        user = db.scalars(select(User)).one()
        db.add(SavedSearch(user_id=user.id, name="x", keywords=["python"]))
        db.commit()
    with _db() as db:
        db.execute(update(CompanyBoard).values(last_checked_at=None))
        db.commit()
    assert _collect()["discovered"] == 0


def test_follow_company_import_and_dismiss(client: TestClient, ats: FakeAts) -> None:
    _signup(client)
    h = _csrf(client)
    bad = client.post(
        "/api/v1/company-follows", json={"url": "https://www.linkedin.com/company/x"}, headers=h
    )
    assert bad.status_code == 400 and "Greenhouse ou Lever" in bad.json()["detail"]
    follow = client.post(
        "/api/v1/company-follows",
        json={"url": "https://job-boards.greenhouse.io/lumen/jobs/1"},
        headers=h,
    ).json()
    assert follow["board_token"] == "lumen" and follow["status"] == "active"
    _collect()
    assert client.get("/api/v1/company-follows").json()[0]["open_jobs"] == 4

    client.post("/api/v1/saved-searches", json=SEARCH, headers=h)
    items = client.get("/api/v1/discovered-jobs").json()
    assert all("Empresa que você segue" in i["prefilter_reasons"] for i in items)

    first, second = items[0], items[1]
    imported = client.post(f"/api/v1/discovered-jobs/{first['id']}/import", headers=h)
    assert imported.status_code == 200 and imported.json()["created"] is True
    job = client.get(f"/api/v1/jobs/{imported.json()['job_id']}").json()
    assert job["source"] == "greenhouse" and job["external_id"] == "1"
    assert job["source_url"] == "https://job-boards.greenhouse.io/lumen/jobs/1"
    assert job["extraction_status"] == "ready" and job["requirements"]
    again = client.post(f"/api/v1/discovered-jobs/{first['id']}/import", headers=h).json()
    assert again == {"job_id": job["id"], "created": False}

    client.post(f"/api/v1/discovered-jobs/{second['id']}/dismiss", headers=h)
    assert client.get("/api/v1/discovered-jobs").json() == []
    assert len(client.get("/api/v1/discovered-jobs?status=imported").json()) == 1
    assert len(client.get("/api/v1/discovered-jobs?status=dismissed").json()) == 1


def test_manual_greenhouse_link_grows_the_catalog(client: TestClient) -> None:
    _signup(client)
    client.post(
        "/api/v1/jobs/text",
        json={"text": SAMPLE_JOB, "source_url": "https://boards.greenhouse.io/novaempresa/jobs/77"},
        headers=_csrf(client),
    )
    with _db() as db:
        board = db.scalars(select(CompanyBoard)).one()
        assert (board.board_token, board.discovered_via) == ("novaempresa", "manual_url")


def test_old_discoveries_expire_and_are_private(client: TestClient) -> None:
    _add_board()
    _collect()
    _signup(client)
    client.post("/api/v1/saved-searches", json=SEARCH, headers=_csrf(client))
    item = client.get("/api/v1/discovered-jobs").json()[0]
    with _db() as db:
        db.execute(
            update(DiscoveredJob).values(first_seen_at=datetime.now(UTC) - timedelta(days=31))
        )
        assert expire_old(db) == 2
        db.commit()
    assert client.get("/api/v1/discovered-jobs").json() == []

    _signup(client, email="intrusa@example.com")
    h = _csrf(client)
    assert (
        client.post(f"/api/v1/discovered-jobs/{item['id']}/dismiss", headers=h).status_code == 404
    )
    assert client.get("/api/v1/discovered-jobs?status=expired").json() == []


def test_search_limit_and_crud(client: TestClient) -> None:
    _signup(client)
    h = _csrf(client)
    ids = [
        client.post("/api/v1/saved-searches", json={**SEARCH, "name": f"b{i}"}, headers=h).json()[
            "search"
        ]["id"]
        for i in range(10)
    ]
    over = client.post("/api/v1/saved-searches", json=SEARCH, headers=h)
    assert over.status_code == 400 and "10 buscas" in over.json()["detail"]
    upd = client.put(
        f"/api/v1/saved-searches/{ids[0]}",
        json={**SEARCH, "name": "Novo nome", "active": False},
        headers=h,
    ).json()
    assert upd["search"]["name"] == "Novo nome" and upd["search"]["active"] is False
    assert client.delete(f"/api/v1/saved-searches/{ids[0]}", headers=h).status_code == 200
    assert len(client.get("/api/v1/saved-searches").json()) == 9

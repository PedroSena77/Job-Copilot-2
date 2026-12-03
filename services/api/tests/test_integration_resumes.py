"""Upload, leitura com IA (simulada), registro em ai_runs e revisão do CV, com Postgres real."""

import io
import json
import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.ai.fake import FakeProvider
from app.ai.provider import Completion, ProviderError
from app.ai.runner import AIOutputError, BudgetExceededError, run_structured
from app.ai.schemas.extract_resume import ExtractResumeOutput
from app.api.v1.resumes import _provider_or_none
from app.core.email import OutgoingEmail, get_email_sender
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.storage import MemoryFileStore, get_file_store
from app.db.session import get_sessionmaker
from app.main import app
from app.models import AIRun, TailoredChangeSource, User
from app.models.enums import AIPurpose
from app.services.resumes import process_resume
from app.workers.dispatch import get_resume_dispatcher
from tests.test_ai_layer import SAMPLE_CV

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

API_DIR = Path(__file__).resolve().parents[1]
PASSWORD = "senha-forte-123"


# --- arquivos de teste ---


def make_docx(text: str) -> bytes:
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def make_pdf(lines: list[str]) -> bytes:
    """PDF mínimo com texto selecionável (fonte Helvetica, codificação latin-1)."""
    ops = ["BT", "/F1 11 Tf", "14 TL", "50 800 Td"]
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"({safe}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


class SpyProvider(FakeProvider):
    """IA simulada que guarda o que recebeu (para provar o mascaramento)."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion:
        self.prompts.append(prompt)
        return super().complete(system, prompt, max_tokens=max_tokens)


class ScriptedProvider:
    name = "scripted"
    model = "claude-haiku-5-5"

    def __init__(self, answers: list[str | Exception]) -> None:
        self.answers = answers
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion:
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return Completion(text=answer, tokens_in=10_000, tokens_out=2_000, latency_ms=5)


# --- fixtures ---


@pytest.fixture(scope="module", autouse=True)
def schema() -> None:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    command.upgrade(cfg, "head")


def _truncate() -> None:
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, account_deletions CASCADE"))
    engine.dispose()


def _db() -> Session:
    return Session(create_engine(os.environ["DATABASE_URL"]))


@pytest.fixture
def store() -> MemoryFileStore:
    return MemoryFileStore()


@pytest.fixture
def spy() -> SpyProvider:
    return SpyProvider()


@pytest.fixture
def client(store: MemoryFileStore, spy: SpyProvider) -> Iterator[TestClient]:
    _truncate()
    sent: list[OutgoingEmail] = []

    def run_now(resume_id: Any) -> None:  # a "fila" roda na hora, como o worker faria
        with get_sessionmaker()() as db:
            process_resume(db, resume_id, provider=spy, store=store)
            db.commit()

    app.dependency_overrides[get_email_sender] = lambda: type(
        "S", (), {"send": lambda self, m: sent.append(m)}
    )()
    app.dependency_overrides[get_rate_limiter] = MemoryRateLimiter
    app.dependency_overrides[get_file_store] = lambda: store
    app.dependency_overrides[get_resume_dispatcher] = lambda: run_now
    app.dependency_overrides[_provider_or_none] = lambda: spy
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    _truncate()


def _signup(client: TestClient, email: str = "pessoa@example.com", ai: bool = True) -> None:
    client.cookies.clear()
    client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    items = [{"purpose": "terms", "granted": True}, {"purpose": "ai_processing", "granted": ai}]
    client.put("/api/v1/consents", json={"items": items}, headers=_csrf(client))


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("jc_csrf") or ""}


def _upload(client: TestClient, data: bytes, name: str = "cv.docx") -> Any:
    return client.post("/api/v1/resumes", files={"file": (name, data)}, headers=_csrf(client))


# --- runner ---


def _user(db: Session) -> User:
    user = User(email="runner@example.com", ai_monthly_budget_usd=Decimal("1"))
    db.add(user)
    db.flush()
    return user


def test_runner_retries_once_with_the_validation_error() -> None:
    _truncate()
    valid = json.dumps({"skills": ["Python"]})
    provider = ScriptedProvider(['{"skills": "não é lista"}', valid])
    with _db() as db:
        user = _user(db)
        result = run_structured(
            db,
            user=user,
            purpose=AIPurpose.EXTRACT_RESUME,
            prompt_name="extract-resume",
            variables={"RESUME_TEXT_REDACTED": "texto"},
            schema=ExtractResumeOutput,
            provider=provider,
        )
        db.commit()
        assert result.output.skills == ["Python"]
        runs = db.scalars(select(AIRun).order_by(AIRun.attempt)).all()
        assert [(r.attempt, r.status) for r in runs] == [(1, "invalid_output"), (2, "ok")]
        assert all(r.prompt_version == "v1" and len(r.input_hash) == 64 for r in runs)
        assert runs[1].cost_estimate_usd == Decimal("0.002")  # 10k a 0,10 + 2k a 0,50 por milhão
        assert "<previous_error>" in provider.prompts[1]
        assert "texto" not in runs[0].input_hash


def test_runner_gives_up_after_two_invalid_answers() -> None:
    _truncate()
    with _db() as db:
        user = _user(db)
        with pytest.raises(AIOutputError):
            run_structured(
                db,
                user=user,
                purpose=AIPurpose.EXTRACT_RESUME,
                prompt_name="extract-resume",
                variables={"RESUME_TEXT_REDACTED": "x"},
                schema=ExtractResumeOutput,
                provider=ScriptedProvider(["nada", "ainda nada"]),
            )


def test_runner_respects_monthly_budget_and_logs_provider_errors() -> None:
    _truncate()
    with _db() as db:
        user = _user(db)
        db.add(
            AIRun(
                user_id=user.id,
                purpose="match",
                provider="x",
                model="x",
                prompt_name="x",
                prompt_version="v1",
                input_hash="0" * 64,
                status="ok",
                cost_estimate_usd=Decimal("1.00"),
            )
        )
        db.flush()
        never_called = ScriptedProvider([])
        with pytest.raises(BudgetExceededError):
            run_structured(
                db,
                user=user,
                purpose=AIPurpose.EXTRACT_RESUME,
                prompt_name="extract-resume",
                variables={"RESUME_TEXT_REDACTED": "x"},
                schema=ExtractResumeOutput,
                provider=never_called,
            )
        assert never_called.prompts == []
        assert db.scalar(select(func.count()).where(AIRun.status == "budget_exceeded")) == 1

        user.ai_monthly_budget_usd = Decimal("50")
        with pytest.raises(ProviderError):
            run_structured(
                db,
                user=user,
                purpose=AIPurpose.EXTRACT_RESUME,
                prompt_name="extract-resume",
                variables={"RESUME_TEXT_REDACTED": "x"},
                schema=ExtractResumeOutput,
                provider=ScriptedProvider([ProviderError("http_529")]),
            )
        assert (
            db.scalar(select(AIRun.error_code).where(AIRun.status == "provider_error"))
            == "http_529"
        )


# --- upload e extração ---


def test_upload_requires_ai_consent(client: TestClient) -> None:
    _signup(client, ai=False)
    resp = _upload(client, make_docx(SAMPLE_CV))
    assert resp.status_code == 403
    assert "Privacidade" in resp.json()["detail"]


def test_docx_upload_is_read_with_personal_data_masked(
    client: TestClient, store: MemoryFileStore, spy: SpyProvider
) -> None:
    _signup(client)
    resp = _upload(client, make_docx(SAMPLE_CV), "Ana Souza - CV.docx")
    assert resp.status_code == 202
    resume_id = resp.json()["id"]
    assert resp.json()["is_base"] is True
    assert resp.json()["title"] == "Ana Souza - CV"
    assert list(store.files) == [
        f"users/{client.get('/api/v1/me').json()['id']}/resumes/{resume_id}.docx"
    ]

    detail = client.get(f"/api/v1/resumes/{resume_id}").json()
    assert detail["status"] == "needs_review"
    assert detail["ai_simulated"] is True
    types = [i["type"] for i in detail["items"]]
    assert types.count("experience") == 2 and "education" in types and "skill" in types
    exp = next(i for i in detail["items"] if i["type"] == "experience")
    assert exp["company"] == "Lumen Analytics" and exp["is_current"] is True
    assert exp["start_date"] == "2021-03-01"
    assert exp["bullets"][0]["id"] == "b1" and exp["user_verified"] is False
    assert "raw_text" not in detail

    sent = spy.prompts[0]
    for secret in ("ana.souza@example.com", "98765-4321", "123.456.789-09", "Rua das Flores"):
        assert secret not in sent
    with _db() as db:
        run = db.scalars(select(AIRun)).one()
        assert (run.purpose, run.status, run.entity_type) == ("extract_resume", "ok", "resume")


def test_pdf_upload_works(client: TestClient) -> None:
    _signup(client)
    lines = [line for line in SAMPLE_CV.replace("ã", "a").replace("ç", "c").splitlines()]
    resp = _upload(client, make_pdf(lines), "cv.pdf")
    assert resp.status_code == 202
    detail = client.get(f"/api/v1/resumes/{resp.json()['id']}").json()
    assert detail["status"] == "needs_review", detail["error"]
    assert detail["mime_type"] == "application/pdf"


def test_bad_files_are_rejected_with_clear_messages(client: TestClient) -> None:
    _signup(client)
    assert "PDF ou DOCX" in _upload(client, b"isto nao e um curriculo", "cv.txt").json()["detail"]
    big = b"%PDF-1.4" + b"0" * (5 * 1024 * 1024 + 10)
    assert "MB" in _upload(client, big, "grande.pdf").json()["detail"]
    scanned = _upload(client, make_pdf(["   "]), "scan.pdf").json()
    detail = client.get(f"/api/v1/resumes/{scanned['id']}").json()
    assert detail["status"] == "failed"
    assert "escaneado" in detail["error"]


def test_without_ai_configured_the_reading_fails_gracefully(
    client: TestClient, store: MemoryFileStore
) -> None:
    def no_ai(resume_id: Any) -> None:
        with get_sessionmaker()() as db:
            process_resume(db, resume_id, provider=None, store=store)
            db.commit()

    app.dependency_overrides[get_resume_dispatcher] = lambda: no_ai
    app.dependency_overrides[_provider_or_none] = lambda: None
    _signup(client)
    assert client.get("/api/v1/ai/status").json() == {
        "configured": False,
        "provider": None,
        "simulated": False,
    }
    resp = _upload(client, make_docx(SAMPLE_CV))
    detail = client.get(f"/api/v1/resumes/{resp.json()['id']}").json()
    assert detail["status"] == "failed" and "não está configurada" in detail["error"]


# --- revisão ---


def test_review_edit_add_confirm(client: TestClient) -> None:
    _signup(client)
    resume_id = _upload(client, make_docx(SAMPLE_CV)).json()["id"]
    items = client.get(f"/api/v1/resumes/{resume_id}").json()["items"]
    exp = next(i for i in items if i["type"] == "experience")

    edited = client.patch(
        f"/api/v1/resume-items/{exp['id']}",
        json={"role": "Desenvolvedora Back-end Pleno", "user_verified": True},
        headers=_csrf(client),
    ).json()
    assert edited["role"] == "Desenvolvedora Back-end Pleno"
    assert edited["user_verified"] is True and edited["company"] == "Lumen Analytics"

    bad = client.patch(
        f"/api/v1/resume-items/{exp['id']}",
        json={"start_date": "2024-01-01", "end_date": "2023-01-01"},
        headers=_csrf(client),
    )
    assert bad.status_code == 422

    added = client.post(
        f"/api/v1/resumes/{resume_id}/items",
        json={
            "type": "certification",
            "role": "AWS Cloud Practitioner",
            "start_date": "2024-05-01",
        },
        headers=_csrf(client),
    ).json()
    assert added["origin"] == "user" and added["user_verified"] is True

    done = client.post(f"/api/v1/resumes/{resume_id}/confirm", headers=_csrf(client)).json()
    assert done["status"] == "ready"
    assert all(i["user_verified"] for i in done["items"])


def test_reextraction_keeps_confirmed_and_manual_items(client: TestClient) -> None:
    _signup(client)
    resume_id = _upload(client, make_docx(SAMPLE_CV)).json()["id"]
    items = client.get(f"/api/v1/resumes/{resume_id}").json()["items"]
    keep = items[0]["id"]
    client.patch(
        f"/api/v1/resume-items/{keep}", json={"user_verified": True}, headers=_csrf(client)
    )
    client.post(
        f"/api/v1/resumes/{resume_id}/items",
        json={"type": "skill", "skills": ["Kafka"]},
        headers=_csrf(client),
    )
    client.post(f"/api/v1/resumes/{resume_id}/extract", headers=_csrf(client))
    after = client.get(f"/api/v1/resumes/{resume_id}").json()["items"]
    ids = [i["id"] for i in after]
    assert keep in ids
    assert any(i["skills"] == ["Kafka"] for i in after)
    assert len(after) == len(items) + 1  # os não confirmados foram trocados, não duplicados


def test_item_used_as_source_cannot_be_deleted(client: TestClient) -> None:
    _signup(client)
    resume_id = _upload(client, make_docx(SAMPLE_CV)).json()["id"]
    item_id = client.get(f"/api/v1/resumes/{resume_id}").json()["items"][0]["id"]
    with _db() as db:  # simula uma frase de CV direcionado apoiada neste item
        from app.models import Job, TailoredResume, TailoredResumeChange

        user = db.scalars(select(User)).one()
        job = Job(user_id=user.id, source="manual_text", description_raw="vaga")
        db.add(job)
        db.flush()
        tr = TailoredResume(
            user_id=user.id,
            base_resume_id=resume_id,
            job_id=job.id,
            generated_content={},
            prompt_version="v2",
        )
        db.add(tr)
        db.flush()
        change = TailoredResumeChange(
            tailored_resume_id=tr.id, section="summary", change_type="rewrite"
        )
        db.add(change)
        db.flush()
        db.add(TailoredChangeSource(change_id=change.id, resume_item_id=item_id))
        db.commit()
    resp = client.delete(f"/api/v1/resume-items/{item_id}", headers=_csrf(client))
    assert resp.status_code == 409
    assert client.delete(f"/api/v1/resumes/{resume_id}", headers=_csrf(client)).status_code == 409


def test_resumes_are_private(client: TestClient) -> None:
    _signup(client)
    resume_id = _upload(client, make_docx(SAMPLE_CV)).json()["id"]
    item_id = client.get(f"/api/v1/resumes/{resume_id}").json()["items"][0]["id"]
    _signup(client, "outra@example.com")
    assert client.get("/api/v1/resumes").json() == []
    assert client.get(f"/api/v1/resumes/{resume_id}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/resume-items/{item_id}", json={"role": "x"}, headers=_csrf(client)
        ).status_code
        == 404
    )


def test_delete_resume_removes_file_and_promotes_new_base(
    client: TestClient, store: MemoryFileStore
) -> None:
    _signup(client)
    first = _upload(client, make_docx(SAMPLE_CV), "a.docx").json()
    second = _upload(client, make_docx(SAMPLE_CV), "b.docx").json()
    assert (first["is_base"], second["is_base"]) == (True, False)
    assert client.delete(f"/api/v1/resumes/{first['id']}", headers=_csrf(client)).status_code == 200
    assert len(store.files) == 1
    remaining = client.get("/api/v1/resumes").json()
    assert [(r["id"], r["is_base"]) for r in remaining] == [(second["id"], True)]


def test_export_includes_resume_items(client: TestClient) -> None:
    _signup(client)
    _upload(client, make_docx(SAMPLE_CV))
    data = client.get("/api/v1/me/export").json()
    assert data["resume_items"] and data["ai_runs"]
    assert "input_hash" not in data["ai_runs"][0]

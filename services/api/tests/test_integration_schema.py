"""Esquema real no Postgres: migração, constraints, cascata e rastreabilidade.

Rodam com `make test-api-integration` e no CI (precisam de DATABASE_URL).
"""

import os
import uuid
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.models import (
    GLOBAL_TABLES,
    AIRun,
    AlertInbox,
    Application,
    ApplicationEvent,
    AuthSession,
    BoardJob,
    CompanyBoard,
    CompanyFollow,
    ConnectorRun,
    Consent,
    CoverLetter,
    CVContact,
    DiscoveredJob,
    EmailToken,
    Export,
    InboundAlertMessage,
    Job,
    JobRequirement,
    Match,
    MatchAssessmentSource,
    MatchRequirementAssessment,
    Notification,
    OAuthAccount,
    Profile,
    Resume,
    ResumeItem,
    SavedSearch,
    TailoredChangeSource,
    TailoredResume,
    TailoredResumeChange,
    User,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

API_DIR = Path(__file__).resolve().parents[1]


def _alembic() -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "alembic"))
    return cfg


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    cfg = _alembic()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    eng = create_engine(os.environ["DATABASE_URL"])
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session
        session.rollback()
    with engine.begin() as conn:
        tables = conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        ).scalars()
        names = [t for t in tables if t != "alembic_version"]
        conn.execute(text(f"TRUNCATE {', '.join(names)} CASCADE"))


def _user(db: Session, email: str = "pessoa@example.com") -> User:
    user = User(email=email, password_hash="hash")
    db.add(user)
    db.flush()
    return user


def _full_graph(db: Session) -> tuple[User, ResumeItem, CompanyBoard]:
    """Um usuário com pelo menos uma linha em cada tabela pessoal."""
    user = _user(db)
    db.add_all(
        [
            OAuthAccount(user_id=user.id, provider="google", provider_account_id="g-1"),
            Consent(user_id=user.id, purpose="ai_processing", policy_version="v1", granted=True),
            Profile(user_id=user.id, seniority="mid", work_modes=["remote"]),
            CVContact(user_id=user.id, full_name="Pessoa Teste", email="pessoa@example.com"),
            Notification(user_id=user.id, type="follow_up_due", channel="in_app"),
            AuthSession(user_id=user.id, refresh_token_hash="r" * 64, expires_at=func.now()),
            EmailToken(
                user_id=user.id,
                purpose="verify_email",
                token_hash="t" * 64,
                expires_at=func.now(),
            ),
        ]
    )
    resume = Resume(user_id=user.id, title="CV base", status="ready", is_base=True)
    db.add(resume)
    db.flush()
    item = ResumeItem(resume_id=resume.id, type="experience", company="Lumen", user_verified=True)
    job = Job(user_id=user.id, source="manual_text", description_raw="Vaga de back-end")
    db.add_all([item, job])
    db.flush()
    req = JobRequirement(
        job_id=job.id, requirement="Python", category="skill", priority="mandatory"
    )
    run = AIRun(
        user_id=user.id,
        purpose="match",
        provider="fake",
        model="fake-1",
        prompt_name="match-job-resume",
        prompt_version="v1",
        input_hash="0" * 64,
        status="ok",
        cost_estimate_usd=Decimal("0.001"),
    )
    db.add_all([req, run])
    db.flush()
    match = Match(
        user_id=user.id,
        job_id=job.id,
        resume_id=resume.id,
        ai_run_id=run.id,
        overall_score=63,
        score_breakdown={},
        prompt_version="v1",
        scoring_version="v1",
    )
    db.add(match)
    db.flush()
    assessment = MatchRequirementAssessment(
        match_id=match.id, job_requirement_id=req.id, status="evidenced"
    )
    tailored = TailoredResume(
        user_id=user.id,
        base_resume_id=resume.id,
        job_id=job.id,
        match_id=match.id,
        generated_content={},
        prompt_version="v2",
    )
    letter = CoverLetter(
        user_id=user.id, job_id=job.id, match_id=match.id, generated_content=[], prompt_version="v1"
    )
    db.add_all([assessment, tailored, letter])
    db.flush()
    change = TailoredResumeChange(
        tailored_resume_id=tailored.id,
        section="experience",
        change_type="rewrite",
        generated_text="Desenvolveu a API de conciliação.",
    )
    db.add(change)
    db.flush()
    application = Application(user_id=user.id, job_id=job.id, tailored_resume_id=tailored.id)
    db.add_all(
        [
            MatchAssessmentSource(assessment_id=assessment.id, resume_item_id=item.id),
            TailoredChangeSource(change_id=change.id, resume_item_id=item.id),
            Export(user_id=user.id, tailored_resume_id=tailored.id, format="pdf", file_key="k"),
            application,
        ]
    )
    db.flush()
    db.add(ApplicationEvent(application_id=application.id, event_type="status_changed"))

    board = CompanyBoard(ats="greenhouse", board_token="orbita", discovered_via="seed")
    search = SavedSearch(user_id=user.id, name="Back-end", keywords=["python"])
    inbox = AlertInbox(user_id=user.id, address_token=uuid.uuid4().hex, status="active")
    db.add_all([board, search, inbox])
    db.flush()
    board_job = BoardJob(company_board_id=board.id, external_id="1", title="Dev", url="https://x/1")
    follow = CompanyFollow(user_id=user.id, company_board_id=board.id)
    message = InboundAlertMessage(
        alert_inbox_id=inbox.id,
        received_at=func.now(),
        sender_domain="linkedin.com",
        auth_result="pass",
        status="parsed",
    )
    db.add_all([board_job, follow, message])
    db.flush()
    db.add_all(
        [
            DiscoveredJob(
                user_id=user.id,
                saved_search_id=search.id,
                board_job_id=board_job.id,
                inbound_alert_message_id=message.id,
                job_id=job.id,
                source="greenhouse",
                canonical_url="https://x/1",
                dedupe_hash="h1",
                title="Dev",
            ),
            ConnectorRun(user_id=user.id, source="jooble", status="ok"),
            ConnectorRun(company_board_id=board.id, source="greenhouse", status="ok"),
        ]
    )
    db.flush()
    return user, item, board


def _count(db: Session, table: str) -> int:
    return int(db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())  # noqa: S608


def test_migration_matches_models(engine: Engine) -> None:
    command.check(_alembic())


def test_deleting_user_removes_all_personal_data_and_keeps_global(db: Session) -> None:
    user, _, _ = _full_graph(db)
    db.commit()
    personal = [
        t
        for t in db.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        ).scalars()
        if t not in GLOBAL_TABLES and t != "alembic_version"
    ]
    # Garante que o teste cobre de fato todas as tabelas pessoais.
    empty = [t for t in personal if _count(db, t) == 0]
    assert empty == [], f"o grafo de teste não cobre: {empty}"

    db.delete(db.get(User, user.id))
    db.commit()

    remaining = {t: _count(db, t) for t in personal if t != "connector_runs"}
    assert all(n == 0 for n in remaining.values()), remaining
    # A coleta global (sem usuário) continua; a do usuário sumiu.
    assert db.scalars(select(ConnectorRun.source)).all() == ["greenhouse"]
    assert _count(db, "company_boards") == 1
    assert _count(db, "board_jobs") == 1


def test_resume_item_used_as_source_cannot_be_deleted(db: Session) -> None:
    _, item, _ = _full_graph(db)
    db.commit()
    db.delete(db.get(ResumeItem, item.id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_invalid_enum_value_is_rejected(db: Session) -> None:
    user = _user(db)
    db.add(Job(user_id=user.id, source="linkedin_scraper", description_raw="x"))
    with pytest.raises(IntegrityError, match="ck_jobs_source_values"):
        db.flush()


def test_email_is_unique_case_insensitive(db: Session) -> None:
    _user(db, "Pessoa@Example.com")
    db.add(User(email="pessoa@example.COM"))
    with pytest.raises(IntegrityError, match="uq_users_email_lower"):
        db.flush()


def test_only_one_base_resume_per_user(db: Session) -> None:
    user = _user(db)
    db.add(Resume(user_id=user.id, title="A", is_base=True))
    db.flush()
    db.add(Resume(user_id=user.id, title="B", is_base=False))
    db.flush()
    db.add(Resume(user_id=user.id, title="C", is_base=True))
    with pytest.raises(IntegrityError, match="uq_resumes_one_base_per_user"):
        db.flush()


def test_match_score_must_be_between_0_and_100(db: Session) -> None:
    user = _user(db)
    resume = Resume(user_id=user.id, title="A")
    job = Job(user_id=user.id, source="manual_text", description_raw="x")
    db.add_all([resume, job])
    db.flush()
    db.add(
        Match(
            user_id=user.id,
            job_id=job.id,
            resume_id=resume.id,
            overall_score=120,
            score_breakdown={},
            prompt_version="v1",
            scoring_version="v1",
        )
    )
    with pytest.raises(IntegrityError, match="overall_score_range"):
        db.flush()


def test_export_points_to_exactly_one_document(db: Session) -> None:
    user = _user(db)
    db.add(Export(user_id=user.id, format="pdf", file_key="k"))
    with pytest.raises(IntegrityError, match="exactly_one_target"):
        db.flush()


def test_discovered_job_is_deduplicated_per_user(db: Session) -> None:
    user = _user(db)
    other = _user(db, "outra@example.com")
    base = {"source": "jooble", "canonical_url": "https://x", "dedupe_hash": "h", "title": "T"}
    db.add_all([DiscoveredJob(user_id=user.id, **base), DiscoveredJob(user_id=other.id, **base)])
    db.flush()
    db.add(DiscoveredJob(user_id=user.id, **base))
    with pytest.raises(IntegrityError):
        db.flush()

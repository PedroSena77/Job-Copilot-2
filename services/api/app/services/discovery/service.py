"""Descobertas de cada pessoa: buscas salvas, empresas seguidas, importar e descartar."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    BoardJob,
    CompanyBoard,
    CompanyFollow,
    DiscoveredJob,
    Job,
    SavedSearch,
    User,
)
from app.models.enums import BoardDiscoveredVia, BoardStatus, DiscoveredJobStatus
from app.services import jobs as job_svc
from app.services.discovery.catalog import parse_board_url, register_board
from app.services.fetch import FetchedJob, canonical_url

log = get_logger(__name__)

MAX_SEARCHES = 10
MAX_FOLLOWS = 50
EXPIRE_DAYS = 30


class DiscoveryError(Exception):
    """Mensagem pronta para a pessoa."""


def owned_search(db: Session, user: User, search_id: uuid.UUID) -> SavedSearch | None:
    return db.scalar(
        select(SavedSearch).where(SavedSearch.id == search_id, SavedSearch.user_id == user.id)
    )


def check_search_limit(db: Session, user: User) -> None:
    count = db.scalar(select(func.count()).where(SavedSearch.user_id == user.id)) or 0
    if count >= MAX_SEARCHES:
        raise DiscoveryError(
            f"Você já tem {MAX_SEARCHES} buscas salvas. Exclua uma para criar outra."
        )


def follow_company(db: Session, user: User, url: str) -> tuple[CompanyFollow, CompanyBoard]:
    parsed = parse_board_url(url)
    if parsed is None:
        raise DiscoveryError(
            "Por enquanto só dá para seguir empresas que usam Greenhouse ou Lever "
            "(links como boards.greenhouse.io/empresa ou jobs.lever.co/empresa)."
        )
    count = db.scalar(select(func.count()).where(CompanyFollow.user_id == user.id)) or 0
    if count >= MAX_FOLLOWS:
        raise DiscoveryError(f"Você já segue {MAX_FOLLOWS} empresas.")
    board = register_board(db, parsed[0], parsed[1], BoardDiscoveredVia.USER_FOLLOW)
    if board.status == BoardStatus.INVALID.value:
        raise DiscoveryError("Esse quadro de vagas não existe mais. Confira o link.")
    follow = db.scalar(
        select(CompanyFollow).where(
            CompanyFollow.user_id == user.id, CompanyFollow.company_board_id == board.id
        )
    )
    if follow is None:
        follow = CompanyFollow(user_id=user.id, company_board_id=board.id)
        db.add(follow)
        db.flush()
    return follow, board


def list_discovered(
    db: Session, user: User, *, status: str = DiscoveredJobStatus.NEW.value, limit: int = 100
) -> list[DiscoveredJob]:
    return list(
        db.scalars(
            select(DiscoveredJob)
            .where(DiscoveredJob.user_id == user.id, DiscoveredJob.status == status)
            .order_by(
                DiscoveredJob.prefilter_score.desc().nulls_last(),
                DiscoveredJob.posted_at.desc().nulls_last(),
            )
            .limit(limit)
        )
    )


def owned_discovered(db: Session, user: User, item_id: uuid.UUID) -> DiscoveredJob | None:
    return db.scalar(
        select(DiscoveredJob).where(DiscoveredJob.id == item_id, DiscoveredJob.user_id == user.id)
    )


def import_discovered(db: Session, user: User, item: DiscoveredJob) -> tuple[Job, bool]:
    """Leva a vaga para Oportunidades. Devolve (vaga, criada_agora)."""
    if item.job_id is not None:
        job = db.get(Job, item.job_id)
        if job is not None:
            return job, False
    board_job = db.get(BoardJob, item.board_job_id) if item.board_job_id else None
    text = (board_job.description if board_job else None) or item.snippet or ""
    fetched = FetchedJob(
        url=canonical_url(item.canonical_url),
        text=text,
        source=item.source if item.source in {"greenhouse", "lever"} else "manual_url",
        external_id=item.external_id,
    )
    try:
        job = job_svc.create_from_fetched(db, user, fetched)
        created = True
    except job_svc.DuplicateJobError as exc:
        job, created = exc.job, False
    except job_svc.JobError as exc:
        raise DiscoveryError(str(exc)) from None
    item.job_id = job.id
    item.status = DiscoveredJobStatus.IMPORTED.value
    db.flush()
    return job, created


def expire_old(db: Session, now: datetime | None = None) -> int:
    """Descobertas não tratadas somem depois de 30 dias."""
    limit = (now or datetime.now(UTC)) - timedelta(days=EXPIRE_DAYS)
    result = db.execute(
        update(DiscoveredJob)
        .where(
            DiscoveredJob.status == DiscoveredJobStatus.NEW.value,
            DiscoveredJob.first_seen_at < limit,
        )
        .values(status=DiscoveredJobStatus.EXPIRED.value)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


@dataclass(frozen=True)
class CatalogStats:
    companies: int
    open_jobs: int
    last_collected_at: datetime | None


def catalog_stats(db: Session) -> CatalogStats:
    boards = db.scalar(
        select(func.count()).where(
            CompanyBoard.status.in_([BoardStatus.ACTIVE.value, BoardStatus.LOW_FREQUENCY.value])
        )
    )
    open_jobs = db.scalar(select(func.count()).where(BoardJob.closed_at.is_(None)))
    last = db.scalar(select(func.max(CompanyBoard.last_checked_at)))
    return CatalogStats(companies=boards or 0, open_jobs=open_jobs or 0, last_collected_at=last)

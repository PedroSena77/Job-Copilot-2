"""Pré-filtro SEM IA (docs/job-sources.md, "Deduplicação e pré-filtro").

Cruza vagas do catálogo com as buscas salvas e dá uma PRÉ-RELEVÂNCIA de 0 a 100 com os
motivos. Não é a nota de aderência (essa vem da análise completa, com o currículo).

Regras v1 (só texto; similaridade semântica pode entrar depois):
- palavra-chave no título: 60; só na descrição: 35; sem palavra-chave: fica de fora.
  +5 por palavra-chave a mais encontrada (até +10).
- modelo de trabalho da vaga fora dos aceitos: fora. Dentro: +15. Desconhecido: baixa confiança.
- local: vaga remota +10; local compatível +15; incompatível (e não remota): fora.
- senioridade: igual +10; vizinha +3; dois ou mais níveis de distância -15.
- empresa seguida: +10.
Só entram vagas com pré-relevância de pelo menos 40.
"""

import hashlib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    BoardJob,
    CompanyBoard,
    CompanyFollow,
    DiscoveredJob,
    Profile,
    SavedSearch,
)
from app.models.enums import ConsentPurpose, DiscoveredJobStatus
from app.services.discovery.text import fold, infer_seniority, phrase_in
from app.services.matching.scoring import SENIORITY_RANK, location_compatible
from app.services.privacy import has_consent

log = get_logger(__name__)

PREFILTER_VERSION = "v1"
MIN_SCORE = 40
LOOKBACK_DAYS = 30
WORK_MODE_LABELS = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial"}


@dataclass
class Criteria:
    keywords: Sequence[str]
    locations: Sequence[str] = ()
    work_modes: Sequence[str] = ()
    seniority: Sequence[str] = ()
    followed: bool = False


@dataclass
class Result:
    score: int
    reasons: list[str] = field(default_factory=list)
    low_confidence: bool = False


def evaluate(
    c: Criteria,
    *,
    title: str,
    description: str | None,
    location: str | None,
    work_mode: str | None,
) -> Result | None:
    """Pré-relevância de UMA vaga para UMA busca. None = não entra."""
    reasons: list[str] = []
    low_confidence = False
    in_title = [k for k in c.keywords if phrase_in(k, title)]
    in_text = [k for k in c.keywords if k not in in_title and phrase_in(k, description or "")]
    if in_title:
        score = 60
        reasons.append(f"Palavra-chave no título: {', '.join(in_title)}")
    elif in_text:
        score = 35
        reasons.append(f"Palavra-chave na descrição: {', '.join(in_text)}")
    else:
        return None
    score += min(5 * (len(in_title) + len(in_text) - 1), 10)

    if c.work_modes:
        if work_mode is None:
            low_confidence = True
        elif work_mode not in c.work_modes:
            return None
        else:
            score += 15
            reasons.append(f"Modelo de trabalho: {WORK_MODE_LABELS.get(work_mode, work_mode)}")

    if work_mode == "remote":
        score += 10
        if "Modelo de trabalho: remoto" not in reasons:
            reasons.append("Vaga remota")
    elif c.locations:
        if not location:
            low_confidence = True
        elif location_compatible(location, c.locations):
            score += 15
            reasons.append(f"Local compatível: {location}")
        else:
            return None

    level = infer_seniority(title)
    if c.seniority and level in SENIORITY_RANK:
        distance = min(abs(SENIORITY_RANK[level] - SENIORITY_RANK[s]) for s in c.seniority)
        if distance == 0:
            score += 10
            reasons.append("Senioridade compatível")
        elif distance == 1:
            score += 3
        else:
            score -= 15
            reasons.append("Senioridade diferente da procurada")

    if c.followed:
        score += 10
        reasons.append("Empresa que você segue")
    score = max(0, min(100, score))
    if score < MIN_SCORE:
        return None
    return Result(score=score, reasons=reasons, low_confidence=low_confidence)


def dedupe_hash(company: str | None, title: str, location: str | None) -> str:
    key = "|".join(fold(x or "") for x in (company, title, location))
    return hashlib.sha256(key.encode()).hexdigest()


def _criteria(search: SavedSearch, profile: Profile | None, followed: bool) -> Criteria:
    """Busca salva tem prioridade; o que ela não diz vem do perfil."""
    return Criteria(
        keywords=list(search.keywords),
        locations=list(search.locations) or (list(profile.locations) if profile else []),
        work_modes=list(search.work_modes) or (list(profile.work_modes) if profile else []),
        seniority=list(search.seniority)
        or ([profile.seniority] if profile and profile.seniority else []),
        followed=followed,
    )


def _upsert(
    db: Session,
    *,
    user_id: uuid.UUID,
    search: SavedSearch,
    job: BoardJob,
    board: CompanyBoard,
    result: Result,
    follow_id: uuid.UUID | None,
) -> bool:
    """Grava a descoberta. Devolve True se for nova para a pessoa."""
    company = board.company_name or board.board_token
    stmt = (
        insert(DiscoveredJob)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            saved_search_id=search.id,
            company_follow_id=follow_id,
            board_job_id=job.id,
            source=board.ats,
            origin_site=board.ats,
            external_id=job.external_id,
            canonical_url=job.url,
            dedupe_hash=dedupe_hash(company, job.title, job.location),
            title=job.title,
            company=company,
            location=job.location,
            work_mode=job.work_mode,
            snippet=(job.description or "")[:600] or None,
            posted_at=job.posted_at,
            prefilter_score=Decimal(result.score),
            prefilter_reasons=result.reasons,
            low_confidence=result.low_confidence,
            status=DiscoveredJobStatus.NEW.value,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "dedupe_hash"])
        .returning(DiscoveredJob.id)
    )
    return db.execute(stmt).first() is not None


def match_jobs(
    db: Session, board_job_ids: Sequence[uuid.UUID], *, only_search: SavedSearch | None = None
) -> int:
    """Cruza vagas com as buscas ativas de quem autorizou a descoberta. Devolve quantas novas."""
    if not board_job_ids:
        return 0
    pairs = list(
        db.execute(
            select(BoardJob, CompanyBoard)
            .join(CompanyBoard, CompanyBoard.id == BoardJob.company_board_id)
            .where(BoardJob.id.in_(board_job_ids), BoardJob.closed_at.is_(None))
        )
    )
    searches = (
        [only_search]
        if only_search is not None
        else list(db.scalars(select(SavedSearch).where(SavedSearch.active.is_(True))))
    )
    created = 0
    consent: dict[uuid.UUID, bool] = {}
    for search in searches:
        if search.user_id not in consent:
            consent[search.user_id] = has_consent(db, search.user_id, ConsentPurpose.JOB_DISCOVERY)
        if not consent[search.user_id]:
            continue
        profile = db.scalar(select(Profile).where(Profile.user_id == search.user_id))
        follows = {
            f.company_board_id: f.id
            for f in db.scalars(
                select(CompanyFollow).where(CompanyFollow.user_id == search.user_id)
            )
        }
        for job, board in pairs:
            follow_id = follows.get(board.id)
            result = evaluate(
                _criteria(search, profile, follow_id is not None),
                title=job.title,
                description=job.description,
                location=job.location,
                work_mode=job.work_mode,
            )
            if result is not None and _upsert(
                db,
                user_id=search.user_id,
                search=search,
                job=job,
                board=board,
                result=result,
                follow_id=follow_id,
            ):
                created += 1
        search.last_run_at = datetime.now(UTC)
    db.flush()
    log.info("prefilter_done", jobs=len(pairs), searches=len(searches), new=created)
    return created


def run_search_now(db: Session, search: SavedSearch) -> int:
    """Roda uma busca contra as vagas abertas do catálogo dos últimos 30 dias (sem rede)."""
    since = datetime.now(UTC) - timedelta(days=LOOKBACK_DAYS)
    ids = list(
        db.scalars(
            select(BoardJob.id).where(BoardJob.closed_at.is_(None), BoardJob.last_seen_at >= since)
        )
    )
    return match_jobs(db, ids, only_search=search)

"""Catálogo global de quadros de vagas (Greenhouse e Lever) e a coleta diária.

O catálogo é compartilhado: uma consulta por quadro serve a todos os usuários.
Cresce sozinho com links que passam pelo app (importação manual, agregadores, alertas)
e com a semente versionada em `seed_boards.json`.
"""

import json
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import BoardJob, CompanyBoard, ConnectorRun
from app.models.enums import (
    ATS,
    BoardDiscoveredVia,
    BoardStatus,
    ConnectorRunStatus,
    SearchFrequency,
)
from app.services.discovery.ats_clients import AtsClient, BoardFetchFailed, BoardNotFound

log = get_logger(__name__)

SEED_FILE = Path(__file__).with_name("seed_boards.json")
MAX_FAILURES = 5
QUIET_DAYS = 30  # sem vagas por 30 dias → consulta semanal
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,199}$")
_GREENHOUSE_HOSTS = re.compile(r"^(?:job-)?boards(?:\.eu)?\.greenhouse\.io$")
_LEVER_HOSTS = re.compile(r"^jobs(\.eu)?\.lever\.co$")


def parse_board_url(url: str) -> tuple[str, str] | None:
    """Link de vaga ou de quadro → (ats, token). Só lê o TEXTO do link; nada é aberto."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    segments = [s for s in parts.path.split("/") if s]
    if not segments or not _TOKEN.match(segments[0]):
        return None
    if _GREENHOUSE_HOSTS.match(host) and segments[0] not in {"embed", "v1"}:
        return ATS.GREENHOUSE.value, segments[0].lower()
    if _LEVER_HOSTS.match(host):
        return ATS.LEVER.value, segments[0].lower()
    return None


def register_board(
    db: Session,
    ats: str,
    token: str,
    via: BoardDiscoveredVia,
    *,
    company_name: str | None = None,
) -> CompanyBoard:
    board = db.scalar(
        select(CompanyBoard).where(CompanyBoard.ats == ats, CompanyBoard.board_token == token)
    )
    if board is None:
        board = CompanyBoard(
            id=uuid.uuid4(),
            ats=ats,
            board_token=token,
            company_name=company_name,
            discovered_via=via.value,
            status=BoardStatus.ACTIVE.value,
            check_frequency=SearchFrequency.DAILY.value,
        )
        db.add(board)
        db.flush()
        log.info("board_registered", ats=ats, token=token, via=via.value)
    elif company_name and not board.company_name:
        board.company_name = company_name
    return board


def register_from_url(db: Session, url: str | None, via: BoardDiscoveredVia) -> CompanyBoard | None:
    parsed = parse_board_url(url or "")
    if parsed is None:
        return None
    return register_board(db, parsed[0], parsed[1], via)


def seed_catalog(db: Session) -> int:
    """Carrega a semente (idempotente). Devolve quantos quadros novos entraram."""
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    before = db.scalar(select(CompanyBoard.id).limit(1)) is not None
    count = 0
    for b in data["boards"]:
        exists = db.scalar(
            select(CompanyBoard.id).where(
                CompanyBoard.ats == b["ats"], CompanyBoard.board_token == b["token"]
            )
        )
        if exists is None:
            register_board(
                db, b["ats"], b["token"], BoardDiscoveredVia.SEED, company_name=b["company"]
            )
            count += 1
    log.info("catalog_seeded", new=count, catalog_had_boards=before)
    return count


def due_boards(db: Session, now: datetime, *, limit: int = 50) -> list[CompanyBoard]:
    """Quadros a consultar agora: diários a cada ~20 h, semanais a cada ~7 dias."""
    daily = now - timedelta(hours=20)
    weekly = now - timedelta(days=7)
    boards = db.scalars(
        select(CompanyBoard)
        .where(CompanyBoard.status.in_([BoardStatus.ACTIVE.value, BoardStatus.LOW_FREQUENCY.value]))
        .order_by(CompanyBoard.last_checked_at.asc().nulls_first())
    )
    out = []
    for b in boards:
        limit_at = weekly if b.check_frequency == SearchFrequency.WEEKLY.value else daily
        if b.last_checked_at is None or b.last_checked_at <= limit_at:
            out.append(b)
        if len(out) >= limit:
            break
    return out


def collect_board(db: Session, board: CompanyBoard, client: AtsClient) -> list[uuid.UUID]:
    """Consulta um quadro, atualiza `board_jobs` e devolve os ids das vagas NOVAS."""
    started = time.monotonic()
    now = datetime.now(UTC)
    run = ConnectorRun(
        company_board_id=board.id, source=board.ats, status=ConnectorRunStatus.OK.value
    )
    try:
        if board.ats == ATS.GREENHOUSE.value:
            company, raw = client.greenhouse(board.board_token)
        else:
            company, raw = client.lever(board.board_token)
    except BoardNotFound:
        board.status = BoardStatus.INVALID.value
        board.last_checked_at = now
        run.status, run.error_code = ConnectorRunStatus.ERROR.value, "not_found"
        db.add(run)
        db.flush()
        log.info("board_invalid", ats=board.ats, token=board.board_token)
        return []
    except BoardFetchFailed as exc:
        board.consecutive_failures += 1
        board.last_checked_at = now
        if board.consecutive_failures >= MAX_FAILURES:
            board.status = BoardStatus.INACTIVE.value
        run.status, run.error_code = ConnectorRunStatus.ERROR.value, str(exc)[:100]
        db.add(run)
        db.flush()
        log.warning("board_fetch_failed", ats=board.ats, token=board.board_token, error=str(exc))
        return []

    if company and not board.company_name:
        board.company_name = company
    existing = {
        j.external_id: j
        for j in db.scalars(select(BoardJob).where(BoardJob.company_board_id == board.id))
    }
    seen: set[str] = set()
    new_ids: list[uuid.UUID] = []
    for r in raw:
        if not r.title or not r.url or r.external_id in seen:
            continue
        seen.add(r.external_id)
        job = existing.get(r.external_id)
        if job is None:
            job = BoardJob(
                id=uuid.uuid4(),
                company_board_id=board.id,
                external_id=r.external_id,
                title=r.title[:300],
                location=(r.location or None) and r.location[:300],
                work_mode=r.work_mode,
                department=(r.department or None) and r.department[:200],
                url=r.url,
                description=r.description,
                posted_at=r.posted_at,
            )
            db.add(job)
            new_ids.append(job.id)
        else:
            job.title = r.title[:300]
            job.location = (r.location or None) and r.location[:300]
            job.work_mode = r.work_mode
            job.description = r.description
            job.last_seen_at = now
            job.closed_at = None
    gone = [jid for ext, jid in ((e, j.id) for e, j in existing.items()) if ext not in seen]
    if gone:
        db.execute(
            update(BoardJob)
            .where(BoardJob.id.in_(gone), BoardJob.closed_at.is_(None))
            .values(closed_at=now)
        )

    board.last_checked_at = now
    board.last_job_count = len(seen)
    board.consecutive_failures = 0
    last_seen = db.scalar(
        select(func.max(BoardJob.last_seen_at)).where(BoardJob.company_board_id == board.id)
    )
    quiet_since = last_seen or board.created_at or now
    if seen:
        board.status = BoardStatus.ACTIVE.value
        board.check_frequency = SearchFrequency.DAILY.value
    elif now - quiet_since > timedelta(days=QUIET_DAYS):
        board.status = BoardStatus.LOW_FREQUENCY.value
        board.check_frequency = SearchFrequency.WEEKLY.value
    run.items_found = len(seen)
    run.items_new = len(new_ids)
    run.latency_ms = int((time.monotonic() - started) * 1000)
    db.add(run)
    db.flush()
    log.info(
        "board_collected", ats=board.ats, token=board.board_token, found=len(seen), new=len(new_ids)
    )
    return new_ids

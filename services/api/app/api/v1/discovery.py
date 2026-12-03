"""Descoberta automática (fase 8a): buscas salvas, empresas seguidas e descobertas."""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, require_consent, require_csrf
from app.models import BoardJob, CompanyBoard, CompanyFollow, DiscoveredJob, SavedSearch
from app.models.enums import ConsentPurpose, DiscoveredJobStatus
from app.schemas.auth import MessageOut
from app.schemas.discovery import (
    CompanyFollowIn,
    CompanyFollowOut,
    DiscoveredJobOut,
    DiscoveryStatusOut,
    ImportOut,
    SavedSearchIn,
    SavedSearchOut,
    SavedSearchRunOut,
)
from app.services.discovery import prefilter
from app.services.discovery import service as svc
from app.services.privacy import has_consent
from app.workers.dispatch import Dispatch, get_job_dispatcher

router = APIRouter(tags=["discovery"])

NEEDS_DISCOVERY = [
    Depends(require_csrf),
    Depends(require_consent(ConsentPurpose.JOB_DISCOVERY)),
]
NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]
Dispatcher = Annotated[Dispatch, Depends(get_job_dispatcher)]
NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")


def _bad(exc: svc.DiscoveryError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/discovery/status", response_model=DiscoveryStatusOut)
def discovery_status(user: CurrentUser, db: DbSession) -> DiscoveryStatusOut:
    stats = svc.catalog_stats(db)
    return DiscoveryStatusOut(
        consent=has_consent(db, user.id, ConsentPurpose.JOB_DISCOVERY),
        searches=db.scalar(select(func.count()).where(SavedSearch.user_id == user.id)) or 0,
        follows=db.scalar(select(func.count()).where(CompanyFollow.user_id == user.id)) or 0,
        companies_in_catalog=stats.companies,
        open_jobs_in_catalog=stats.open_jobs,
        last_collected_at=stats.last_collected_at,
    )


# --- Buscas salvas ---


@router.get("/saved-searches", response_model=list[SavedSearchOut])
def list_searches(user: CurrentUser, db: DbSession) -> list[SavedSearchOut]:
    rows = db.scalars(
        select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.created_at)
    )
    return [SavedSearchOut.model_validate(s) for s in rows]


@router.post(
    "/saved-searches",
    status_code=status.HTTP_201_CREATED,
    response_model=SavedSearchRunOut,
    dependencies=NEEDS_DISCOVERY,
)
def create_search(data: SavedSearchIn, user: CurrentUser, db: DbSession) -> SavedSearchRunOut:
    try:
        svc.check_search_limit(db, user)
    except svc.DiscoveryError as exc:
        raise _bad(exc) from None
    search = SavedSearch(user_id=user.id, **data.model_dump(mode="json"))
    db.add(search)
    db.flush()
    found = prefilter.run_search_now(db, search) if search.active else 0
    db.refresh(search)
    return SavedSearchRunOut(search=SavedSearchOut.model_validate(search), new_discoveries=found)


@router.put(
    "/saved-searches/{search_id}", response_model=SavedSearchRunOut, dependencies=NEEDS_DISCOVERY
)
def update_search(
    search_id: uuid.UUID, data: SavedSearchIn, user: CurrentUser, db: DbSession
) -> SavedSearchRunOut:
    search = svc.owned_search(db, user, search_id)
    if search is None:
        raise NOT_FOUND
    for field, value in data.model_dump(mode="json").items():
        setattr(search, field, value)
    db.flush()
    found = prefilter.run_search_now(db, search) if search.active else 0
    db.refresh(search)
    return SavedSearchRunOut(search=SavedSearchOut.model_validate(search), new_discoveries=found)


@router.post(
    "/saved-searches/{search_id}/run",
    response_model=SavedSearchRunOut,
    dependencies=NEEDS_DISCOVERY,
)
def run_search(search_id: uuid.UUID, user: CurrentUser, db: DbSession) -> SavedSearchRunOut:
    search = svc.owned_search(db, user, search_id)
    if search is None:
        raise NOT_FOUND
    found = prefilter.run_search_now(db, search)
    db.refresh(search)
    return SavedSearchRunOut(search=SavedSearchOut.model_validate(search), new_discoveries=found)


@router.delete(
    "/saved-searches/{search_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_search(search_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    search = svc.owned_search(db, user, search_id)
    if search is None:
        raise NOT_FOUND
    db.delete(search)
    db.flush()
    return MessageOut(message="Busca excluída. As vagas já descobertas continuam na lista.")


# --- Empresas seguidas ---


def _follow_out(db: DbSession, follow: CompanyFollow, board: CompanyBoard) -> CompanyFollowOut:
    open_jobs = db.scalar(
        select(func.count()).where(
            BoardJob.company_board_id == board.id, BoardJob.closed_at.is_(None)
        )
    )
    return CompanyFollowOut(
        id=follow.id,
        ats=board.ats,
        board_token=board.board_token,
        company_name=board.company_name,
        status=board.status,
        open_jobs=open_jobs or 0,
    )


@router.get("/company-follows", response_model=list[CompanyFollowOut])
def list_follows(user: CurrentUser, db: DbSession) -> list[CompanyFollowOut]:
    rows = db.execute(
        select(CompanyFollow, CompanyBoard)
        .join(CompanyBoard, CompanyBoard.id == CompanyFollow.company_board_id)
        .where(CompanyFollow.user_id == user.id)
        .order_by(CompanyFollow.created_at)
    )
    return [_follow_out(db, f, b) for f, b in rows]


@router.post(
    "/company-follows",
    status_code=status.HTTP_201_CREATED,
    response_model=CompanyFollowOut,
    dependencies=NEEDS_DISCOVERY,
)
def follow(data: CompanyFollowIn, user: CurrentUser, db: DbSession) -> CompanyFollowOut:
    try:
        follow_row, board = svc.follow_company(db, user, data.url)
    except svc.DiscoveryError as exc:
        raise _bad(exc) from None
    return _follow_out(db, follow_row, board)


@router.delete(
    "/company-follows/{follow_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def unfollow(follow_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    row = db.scalar(
        select(CompanyFollow).where(CompanyFollow.id == follow_id, CompanyFollow.user_id == user.id)
    )
    if row is None:
        raise NOT_FOUND
    db.delete(row)
    db.flush()
    return MessageOut(message="Você deixou de seguir a empresa.")


# --- Descobertas ---


@router.get("/discovered-jobs", response_model=list[DiscoveredJobOut])
def list_discovered(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[DiscoveredJobStatus, Query(alias="status")] = DiscoveredJobStatus.NEW,
) -> list[DiscoveredJobOut]:
    names = {
        s.id: s.name for s in db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id))
    }
    out = []
    for item in svc.list_discovered(db, user, status=status_filter.value):
        row = DiscoveredJobOut.model_validate(item)
        row.search_name = names.get(item.saved_search_id) if item.saved_search_id else None
        out.append(row)
    return out


def _item(db: DbSession, user: CurrentUser, item_id: uuid.UUID) -> DiscoveredJob:
    item = svc.owned_discovered(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    return item


@router.post(
    "/discovered-jobs/{item_id}/import",
    response_model=ImportOut,
    dependencies=NEEDS_AI,
)
def import_item(
    item_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    dispatch: Dispatcher,
    background: BackgroundTasks,
) -> ImportOut:
    try:
        job, created = svc.import_discovered(db, user, _item(db, user, item_id))
    except svc.DiscoveryError as exc:
        raise _bad(exc) from None
    db.commit()
    if created:
        background.add_task(dispatch, job.id)
    return ImportOut(job_id=job.id, created=created)


@router.post(
    "/discovered-jobs/{item_id}/dismiss",
    response_model=MessageOut,
    dependencies=[Depends(require_csrf)],
)
def dismiss(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    item = _item(db, user, item_id)
    item.status = DiscoveredJobStatus.DISMISSED.value
    db.flush()
    return MessageOut(message="Vaga descartada.")

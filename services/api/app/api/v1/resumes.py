import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)

from app.ai.provider import LLMProvider, NotConfiguredError, get_llm_provider
from app.api.deps import AppSettings, CurrentUser, DbSession, require_consent, require_csrf
from app.core.storage import FileStore, get_file_store
from app.models import Resume, ResumeItem
from app.models.enums import ConsentPurpose, ResumeItemOrigin, ResumeStatus
from app.schemas.auth import MessageOut
from app.schemas.resumes import (
    AIStatusOut,
    ResumeDetailOut,
    ResumeItemCreate,
    ResumeItemOut,
    ResumeItemUpdate,
    ResumeOut,
    ResumeUpdate,
)
from app.services import resumes as svc
from app.workers.dispatch import Dispatch, get_resume_dispatcher

router = APIRouter(tags=["resumes"])

Store = Annotated[FileStore, Depends(get_file_store)]
Dispatcher = Annotated[Dispatch, Depends(get_resume_dispatcher)]
NEEDS_AI = [Depends(require_csrf), Depends(require_consent(ConsentPurpose.AI_PROCESSING))]

NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Não encontrado.")
IN_USE = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="Este item é a fonte de um CV direcionado. "
    "Exclua esse CV antes, para não perder a rastreabilidade.",
)


def _provider_or_none() -> LLMProvider | None:
    try:
        return get_llm_provider()
    except NotConfiguredError:
        return None


Provider = Annotated[LLMProvider | None, Depends(_provider_or_none)]


def _resume(db: DbSession, user: CurrentUser, resume_id: uuid.UUID) -> Resume:
    resume = svc.owned_resume(db, user, resume_id)
    if resume is None:
        raise NOT_FOUND
    return resume


def _item(db: DbSession, user: CurrentUser, item_id: uuid.UUID) -> ResumeItem:
    item = svc.owned_item(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    return item


def _detail(db: DbSession, resume: Resume) -> ResumeDetailOut:
    parsed = resume.parsed or {}
    output = parsed.get("output") or {}
    return ResumeDetailOut(
        **ResumeOut.model_validate(resume).model_dump(),
        items=[ResumeItemOut.model_validate(i) for i in svc.items_of(db, resume)],
        review_notes=list(output.get("missing_or_unclear", [])),
        error=parsed.get("error"),
        ai_simulated=parsed.get("provider") == "fake",
        ai_model=parsed.get("model"),
    )


@router.get("/ai/status", response_model=AIStatusOut)
def ai_status(provider: Provider) -> AIStatusOut:
    return AIStatusOut(
        configured=provider is not None,
        provider=provider.name if provider else None,
        simulated=bool(provider and provider.name == "fake"),
    )


@router.get("/resumes", response_model=list[ResumeOut])
def list_resumes(user: CurrentUser, db: DbSession) -> list[ResumeOut]:
    rows = db.query(Resume).filter(Resume.user_id == user.id).order_by(Resume.created_at.desc())
    return [ResumeOut.model_validate(r) for r in rows]


@router.post(
    "/resumes",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ResumeOut,
    dependencies=NEEDS_AI,
)
async def upload_resume(
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    store: Store,
    dispatch: Dispatcher,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="PDF ou DOCX")],
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> ResumeOut:
    data = await file.read(settings.resume_max_bytes + 1)
    try:
        resume = svc.create_resume(
            db,
            user,
            filename=file.filename or "",
            data=data,
            title=title,
            store=store,
            settings=settings,
        )
    except svc.ResumeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    # Grava antes de enfileirar: a tarefa precisa encontrar o currículo no banco.
    db.commit()
    background.add_task(dispatch, resume.id)
    return ResumeOut.model_validate(resume)


@router.get("/resumes/{resume_id}", response_model=ResumeDetailOut)
def get_resume(resume_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ResumeDetailOut:
    return _detail(db, _resume(db, user, resume_id))


@router.patch(
    "/resumes/{resume_id}", response_model=ResumeOut, dependencies=[Depends(require_csrf)]
)
def update_resume(
    resume_id: uuid.UUID, data: ResumeUpdate, user: CurrentUser, db: DbSession
) -> ResumeOut:
    resume = _resume(db, user, resume_id)
    if data.title:
        resume.title = data.title
    if data.is_base:
        svc.set_base(db, user, resume)
    db.flush()
    return ResumeOut.model_validate(resume)


@router.post(
    "/resumes/{resume_id}/extract",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ResumeOut,
    dependencies=NEEDS_AI,
)
def reextract(
    resume_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    dispatch: Dispatcher,
    background: BackgroundTasks,
) -> ResumeOut:
    resume = _resume(db, user, resume_id)
    if resume.status == ResumeStatus.PARSING.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="A leitura já está em andamento."
        )
    resume.status = ResumeStatus.UPLOADED.value
    db.commit()
    background.add_task(dispatch, resume.id)
    return ResumeOut.model_validate(resume)


@router.post(
    "/resumes/{resume_id}/confirm",
    response_model=ResumeDetailOut,
    dependencies=[Depends(require_csrf)],
)
def confirm_resume(resume_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ResumeDetailOut:
    resume = _resume(db, user, resume_id)
    if resume.status in {ResumeStatus.UPLOADED.value, ResumeStatus.PARSING.value}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Aguarde a leitura terminar."
        )
    svc.confirm_all(db, resume)
    return _detail(db, resume)


@router.delete(
    "/resumes/{resume_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_resume(
    resume_id: uuid.UUID, user: CurrentUser, db: DbSession, store: Store
) -> MessageOut:
    try:
        svc.delete_resume(db, user, _resume(db, user, resume_id), store)
    except svc.InUseError:
        raise IN_USE from None
    return MessageOut(message="Currículo excluído.")


@router.post(
    "/resumes/{resume_id}/items",
    status_code=status.HTTP_201_CREATED,
    response_model=ResumeItemOut,
    dependencies=[Depends(require_csrf)],
)
def add_item(
    resume_id: uuid.UUID, data: ResumeItemCreate, user: CurrentUser, db: DbSession
) -> ResumeItemOut:
    resume = _resume(db, user, resume_id)
    last = max((i.order_index for i in svc.items_of(db, resume)), default=-1)
    item = ResumeItem(
        resume_id=resume.id,
        origin=ResumeItemOrigin.USER.value,
        user_verified=True,
        order_index=last + 1,
        **data.model_dump(mode="json"),
    )
    item.start_date, item.end_date = data.start_date, data.end_date
    db.add(item)
    db.flush()
    return ResumeItemOut.model_validate(item)


@router.patch(
    "/resume-items/{item_id}", response_model=ResumeItemOut, dependencies=[Depends(require_csrf)]
)
def update_item(
    item_id: uuid.UUID, data: ResumeItemUpdate, user: CurrentUser, db: DbSession
) -> ResumeItemOut:
    item = _item(db, user, item_id)
    changes = data.model_dump(mode="json", exclude_unset=True)
    for field in ("start_date", "end_date"):
        if field in changes:
            changes[field] = getattr(data, field)
    for field, value in changes.items():
        setattr(item, field, value)
    db.flush()
    db.refresh(item)
    return ResumeItemOut.model_validate(item)


@router.delete(
    "/resume-items/{item_id}", response_model=MessageOut, dependencies=[Depends(require_csrf)]
)
def delete_item(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MessageOut:
    try:
        dropped = svc.delete_item(db, _item(db, user, item_id))
    except svc.InUseError:
        raise IN_USE from None
    if dropped:
        return MessageOut(
            message="Item excluído. As análises de aderência que usavam este item foram "
            "removidas; refaça a análise das vagas."
        )
    return MessageOut(message="Item excluído.")

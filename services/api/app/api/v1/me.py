import json
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status

from app.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    clear_session_cookies,
    require_csrf,
)
from app.core.storage import StorageCleaner, get_storage_cleaner, user_prefix
from app.schemas.auth import MessageOut
from app.schemas.identity import DeleteAccountIn, UserOut, UserUpdate
from app.services import privacy

router = APIRouter(tags=["me"])

Cleaner = Annotated[StorageCleaner, Depends(get_storage_cleaner)]


@router.get("/me", response_model=UserOut, responses={401: {"description": "Não logado"}})
def me(user: CurrentUser, db: DbSession) -> UserOut:
    return privacy.user_out(db, user)


@router.patch("/me", response_model=UserOut, dependencies=[Depends(require_csrf)])
def update_me(data: UserUpdate, user: CurrentUser, db: DbSession) -> UserOut:
    user.full_name = data.full_name or None
    db.flush()
    return privacy.user_out(db, user)


@router.get(
    "/me/export",
    response_class=Response,
    responses={200: {"content": {"application/json": {}}, "description": "Arquivo JSON"}},
)
def export_my_data(user: CurrentUser, db: DbSession, settings: AppSettings) -> Response:
    """Todos os dados pessoais da conta, para download (direito de acesso e portabilidade)."""
    data = privacy.export_user_data(db, user, settings)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    return Response(
        content=json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="job-copilot-meus-dados-{stamp}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.delete(
    "/me",
    response_model=MessageOut,
    dependencies=[Depends(require_csrf)],
    responses={403: {"description": "Confirmação inválida"}},
)
def delete_me(
    data: DeleteAccountIn,
    response: Response,
    background: BackgroundTasks,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
    cleaner: Cleaner,
) -> MessageOut:
    try:
        privacy.check_reauth(user, data.password, data.confirm_email)
    except privacy.ReauthError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    user_id = privacy.delete_account(db, user, settings)
    background.add_task(cleaner, user_prefix(user_id))
    clear_session_cookies(response, settings)
    return MessageOut(message="Sua conta e todos os seus dados foram excluídos.")

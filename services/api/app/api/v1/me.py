from fastapi import APIRouter

from app.api.deps import CurrentUser
from app.schemas.identity import UserOut

router = APIRouter(tags=["me"])


@router.get("/me", response_model=UserOut, responses={401: {"description": "Não logado"}})
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AppSettings, CurrentUser, DbSession, require_csrf
from app.models import Profile
from app.schemas.identity import ConsentStateOut, ConsentUpdateIn, ProfileOut, ProfileUpdate
from app.services import privacy

router = APIRouter(tags=["privacy"])


@router.get("/consents", response_model=ConsentStateOut)
def get_consents(user: CurrentUser, db: DbSession, settings: AppSettings) -> ConsentStateOut:
    return privacy.consent_state(db, user, settings)


@router.put("/consents", response_model=ConsentStateOut, dependencies=[Depends(require_csrf)])
def put_consents(
    data: ConsentUpdateIn, user: CurrentUser, db: DbSession, settings: AppSettings
) -> ConsentStateOut:
    try:
        privacy.update_consents(db, user, data.items, settings)
    except privacy.ConsentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    return privacy.consent_state(db, user, settings)


def _profile(db: DbSession, user: CurrentUser) -> Profile:
    profile = db.query(Profile).filter(Profile.user_id == user.id).one_or_none()
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)
        db.flush()
        db.refresh(profile)
    return profile


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: CurrentUser, db: DbSession) -> ProfileOut:
    return ProfileOut.model_validate(_profile(db, user))


@router.put("/profile", response_model=ProfileOut, dependencies=[Depends(require_csrf)])
def put_profile(data: ProfileUpdate, user: CurrentUser, db: DbSession) -> ProfileOut:
    profile = _profile(db, user)
    for field, value in data.model_dump(mode="json").items():
        setattr(profile, field, value)
    db.flush()
    db.refresh(profile)
    return ProfileOut.model_validate(profile)

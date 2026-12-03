from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import AppSettings, CurrentUser, DbSession, require_csrf
from app.models import CVContact, Profile
from app.schemas.identity import (
    ConsentStateOut,
    ConsentUpdateIn,
    ContactIn,
    ContactOut,
    ProfileOut,
    ProfileUpdate,
)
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


@router.get("/profile/contact", response_model=ContactOut | None)
def get_contact(user: CurrentUser, db: DbSession) -> ContactOut | None:
    contact = db.scalar(select(CVContact).where(CVContact.user_id == user.id))
    return ContactOut.model_validate(contact) if contact else None


@router.put("/profile/contact", response_model=ContactOut, dependencies=[Depends(require_csrf)])
def put_contact(data: ContactIn, user: CurrentUser, db: DbSession) -> ContactOut:
    contact = db.scalar(select(CVContact).where(CVContact.user_id == user.id))
    if contact is None:
        contact = CVContact(user_id=user.id, full_name=data.full_name)
        db.add(contact)
    for field, value in data.model_dump(mode="json").items():
        if field != "full_name" and not value:
            value = None  # campo vazio no formulário = apagar
        setattr(contact, field, value)
    db.flush()
    db.refresh(contact)
    return ContactOut.model_validate(contact)

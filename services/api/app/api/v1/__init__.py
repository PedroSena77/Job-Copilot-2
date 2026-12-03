from fastapi import APIRouter

from app.api.v1 import auth, me, privacy

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(me.router)
router.include_router(privacy.router)

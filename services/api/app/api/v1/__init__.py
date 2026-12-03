from fastapi import APIRouter

from app.api.v1 import (
    auth,
    cover_letters,
    discovery,
    jobs,
    matches,
    me,
    privacy,
    resumes,
    tailoring,
)

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(me.router)
router.include_router(privacy.router)
router.include_router(resumes.router)
router.include_router(jobs.router)
router.include_router(matches.router)
router.include_router(tailoring.router)
router.include_router(cover_letters.router)
router.include_router(discovery.router)

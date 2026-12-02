from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.health import DEFAULT_CHECKS, Check, run_checks
from app.core.logging import get_logger

router = APIRouter(tags=["health"])
log = get_logger(__name__)


class DependencyStatus(BaseModel):
    ok: bool
    latency_ms: int
    error: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, DependencyStatus]


def get_checks() -> dict[str, Check]:
    return DEFAULT_CHECKS


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "Alguma dependência indisponível"}},
)
def health(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    checks: Annotated[dict[str, Check], Depends(get_checks)],
) -> HealthResponse:
    results = run_checks(settings, checks)
    all_ok = all(r.ok for r in results.values())
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        failed = [name for name, r in results.items() if not r.ok]
        log.warning("health_degraded", failed=failed)
    return HealthResponse(
        status="ok" if all_ok else "degraded",
        checks={
            name: DependencyStatus(ok=r.ok, latency_ms=r.latency_ms, error=r.error)
            for name, r in results.items()
        },
    )

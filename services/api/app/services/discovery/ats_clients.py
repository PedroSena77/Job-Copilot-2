"""Leitura das APIs públicas de Greenhouse e Lever (docs/job-sources.md, Camada 2).

Só endpoints de LEITURA. Nunca o de candidatura. Hosts fixos, sem seguir links das vagas.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import httpx

from app.services.discovery.text import infer_work_mode
from app.services.fetch import USER_AGENT, greenhouse_text, html_to_text, lever_text

TIMEOUT_S = 20.0
_WORKPLACE = {"remote": "remote", "hybrid": "hybrid", "on-site": "onsite", "onsite": "onsite"}


class BoardNotFound(Exception):
    """O quadro não existe (404): o token vira inválido."""


class BoardFetchFailed(Exception):
    """Falha temporária (rede, 5xx, resposta estranha)."""


@dataclass(frozen=True)
class RawJob:
    external_id: str
    title: str
    url: str
    location: str | None
    work_mode: str | None
    department: str | None
    description: str
    posted_at: datetime | None


class AtsClient:
    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def _get(self, url: str) -> Any:
        try:
            with httpx.Client(
                transport=self.transport,
                timeout=TIMEOUT_S,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                follow_redirects=False,
            ) as client:
                resp = client.get(url)
        except httpx.HTTPError as exc:
            raise BoardFetchFailed(type(exc).__name__) from None
        if resp.status_code == 404:
            raise BoardNotFound(url)
        if resp.status_code != 200:
            raise BoardFetchFailed(f"http_{resp.status_code}")
        try:
            return resp.json()
        except ValueError:
            raise BoardFetchFailed("invalid_json") from None

    def greenhouse(self, token: str) -> tuple[str | None, list[RawJob]]:
        base = f"https://boards-api.greenhouse.io/v1/boards/{token}"
        data = self._get(f"{base}/jobs?content=true")
        try:
            company = self._get(base).get("name")
        except BoardFetchFailed:
            company = None
        jobs = []
        for j in data.get("jobs", []):
            location = (j.get("location") or {}).get("name")
            jobs.append(
                RawJob(
                    external_id=str(j["id"]),
                    title=str(j.get("title") or "").strip(),
                    url=str(j.get("absolute_url") or ""),
                    location=location,
                    work_mode=infer_work_mode(location, j.get("title")),
                    department=next(
                        (d.get("name") for d in j.get("departments") or [] if d.get("name")), None
                    ),
                    description=greenhouse_text({**j, "company_name": company}),
                    posted_at=_iso(j.get("updated_at") or j.get("first_published")),
                )
            )
        return company, jobs

    def lever(self, site: str, *, eu: bool = False) -> tuple[str | None, list[RawJob]]:
        host = "api.eu.lever.co" if eu else "api.lever.co"
        data = self._get(f"https://{host}/v0/postings/{site}?mode=json")
        if not isinstance(data, list):
            raise BoardFetchFailed("invalid_payload")
        jobs = []
        for j in data:
            categories = j.get("categories") or {}
            location = categories.get("location")
            jobs.append(
                RawJob(
                    external_id=str(j["id"]),
                    title=str(j.get("text") or "").strip(),
                    url=str(j.get("hostedUrl") or ""),
                    location=location,
                    work_mode=_WORKPLACE.get(str(j.get("workplaceType") or "").lower())
                    or infer_work_mode(location, j.get("text")),
                    department=categories.get("team"),
                    description=lever_text(j) or html_to_text(j.get("description") or ""),
                    posted_at=_millis(j.get("createdAt")),
                )
            )
        return None, jobs


def _iso(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _millis(value: Any) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=UTC)
    except (TypeError, ValueError):
        return None


@lru_cache
def get_ats_client() -> AtsClient:
    return AtsClient()

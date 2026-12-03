"""Descoberta sem banco: links de catálogo, leitura das APIs públicas e pré-filtro."""

import httpx
import pytest

from app.services.discovery.ats_clients import AtsClient, BoardFetchFailed, BoardNotFound
from app.services.discovery.catalog import parse_board_url
from app.services.discovery.prefilter import Criteria, dedupe_hash, evaluate
from app.services.discovery.text import infer_seniority, infer_work_mode


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://boards.greenhouse.io/Nubank/jobs/123", ("greenhouse", "nubank")),
        ("https://job-boards.greenhouse.io/bees", ("greenhouse", "bees")),
        (
            "https://jobs.lever.co/cloudwalk/5ac21346-8e0c-4494-8e7a-3eb92ff77902",
            ("lever", "cloudwalk"),
        ),
        ("https://jobs.eu.lever.co/empresa", ("lever", "empresa")),
        ("https://boards.greenhouse.io/embed/job_board?for=x", None),
        ("https://www.linkedin.com/jobs/view/1", None),
        ("https://greenhouse.io.evil.com/x", None),
        ("nada", None),
    ],
)
def test_board_links_are_read_from_the_text_only(
    url: str, expected: tuple[str, str] | None
) -> None:
    assert parse_board_url(url) == expected


def _client(routes: dict[str, httpx.Response]) -> AtsClient:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"  # nunca o endpoint de candidatura
        return routes.get(str(request.url), httpx.Response(404))

    return AtsClient(transport=httpx.MockTransport(handle))


def test_greenhouse_board_is_parsed() -> None:
    base = "https://boards-api.greenhouse.io/v1/boards/lumen"
    jobs = {
        "jobs": [
            {
                "id": 11,
                "title": "Senior Backend Engineer",
                "absolute_url": "https://job-boards.greenhouse.io/lumen/jobs/11",
                "location": {"name": "Remote - Brazil"},
                "updated_at": "2026-12-01T10:00:00-03:00",
                "departments": [{"name": "Engineering"}],
                "content": "&lt;p&gt;Python e PostgreSQL&lt;/p&gt;",
            }
        ]
    }
    client = _client(
        {
            f"{base}/jobs?content=true": httpx.Response(200, json=jobs),
            base: httpx.Response(200, json={"name": "Lumen Analytics"}),
        }
    )
    company, raw = client.greenhouse("lumen")
    assert company == "Lumen Analytics"
    job = raw[0]
    assert (job.external_id, job.work_mode, job.department) == ("11", "remote", "Engineering")
    assert "Python e PostgreSQL" in job.description and job.posted_at is not None


def test_lever_board_is_parsed() -> None:
    url = "https://api.lever.co/v0/postings/lumen?mode=json"
    payload = [
        {
            "id": "abc",
            "text": "Analista de Dados Pleno",
            "hostedUrl": "https://jobs.lever.co/lumen/abc",
            "categories": {"location": "São Paulo", "team": "Dados"},
            "workplaceType": "hybrid",
            "descriptionPlain": "Vaga de dados.",
            "lists": [{"text": "Requisitos", "content": "<li>SQL</li>"}],
            "createdAt": 1764000000000,
        }
    ]
    _, raw = _client({url: httpx.Response(200, json=payload)}).lever("lumen")
    assert (raw[0].work_mode, raw[0].location) == ("hybrid", "São Paulo")
    assert "- SQL" in raw[0].description


def test_missing_board_and_failures_are_distinguished() -> None:
    with pytest.raises(BoardNotFound):
        _client({}).lever("nao-existe")
    broken = _client({"https://api.lever.co/v0/postings/x?mode=json": httpx.Response(503)})
    with pytest.raises(BoardFetchFailed, match="http_503"):
        broken.lever("x")


def test_inferences() -> None:
    assert infer_work_mode("Remote - Brazil") == "remote"
    assert infer_work_mode("São Paulo (Híbrido)") == "hybrid"
    assert infer_work_mode("São Paulo") is None
    assert infer_seniority("Senior Backend Engineer") == "senior"
    assert infer_seniority("Desenvolvedor Pleno") == "mid"
    assert infer_seniority("Estágio em Dados") == "internship"


SEARCH = Criteria(
    keywords=["python", "backend"],
    locations=["São Paulo"],
    work_modes=["remote", "hybrid"],
    seniority=["mid"],
)


def test_title_match_remote_and_seniority_add_up() -> None:
    r = evaluate(
        SEARCH,
        title="Desenvolvedor Python Pleno",
        description="",
        location="Remote",
        work_mode="remote",
    )
    assert r is not None
    # título 60 + modelo 15 + remota 10 + senioridade 10 = 95
    assert r.score == 95 and "Palavra-chave no título: python" in r.reasons


def test_description_only_match_scores_lower() -> None:
    r = evaluate(
        SEARCH,
        title="Engenheira de Software",
        description="Usamos Python no backend",
        location="São Paulo, SP",
        work_mode="hybrid",
    )
    assert r is not None
    # descrição 35 + 1 palavra a mais 5 + modelo 15 + local 15 = 70
    assert r.score == 70 and any("Local compatível" in x for x in r.reasons)


def test_hard_filters_exclude() -> None:
    assert (
        evaluate(
            SEARCH,
            title="Java Developer",
            description="Java",
            location="Remote",
            work_mode="remote",
        )
        is None
    )
    assert (
        evaluate(SEARCH, title="Python Dev", description="", location="Recife", work_mode="hybrid")
        is None
    )
    assert (
        evaluate(
            SEARCH, title="Python Dev", description="", location="São Paulo", work_mode="onsite"
        )
        is None
    )


def test_unknown_mode_is_low_confidence_and_far_seniority_costs() -> None:
    r = evaluate(
        SEARCH,
        title="Head of Python Engineering",
        description="",
        location="São Paulo",
        work_mode=None,
    )
    assert r is not None and r.low_confidence
    assert "Senioridade diferente da procurada" in r.reasons
    # título 60 + local 15 - senioridade 15 = 60
    assert r.score == 60


def test_followed_company_gets_a_boost_and_low_scores_are_dropped() -> None:
    weak = Criteria(keywords=["python"])
    assert (
        evaluate(weak, title="Analista", description="python", location=None, work_mode=None)
        is None
    )  # 35 < 40
    followed = Criteria(keywords=["python"], followed=True)
    r = evaluate(followed, title="Analista", description="python", location=None, work_mode=None)
    assert r is not None and r.score == 45 and "Empresa que você segue" in r.reasons


def test_dedupe_ignores_case_and_accents() -> None:
    assert dedupe_hash("Lumen", "Engenheira de Dados", "São Paulo") == dedupe_hash(
        "LUMEN", "engenheira  de dados", "Sao Paulo"
    )

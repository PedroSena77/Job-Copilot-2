"""Leitura de uma vaga por link: domínios proibidos, SSRF, robots.txt, limites e formatos."""

import html
import json
from collections.abc import Callable

import httpx
import pytest

from app.services.fetch import (
    MAX_BYTES,
    USER_AGENT,
    Fetcher,
    FetchError,
    ats_api_url,
    canonical_url,
    check_url,
    page_text,
)
from tests.test_fake_job import SAMPLE_JOB

PUBLIC_IP = "93.184.215.14"
JOB_HTML = (
    "<html><head><title>x</title><script>var a=1</script></head><body><nav>Menu</nav>"
    + "".join(f"<p>{line}</p>" for line in SAMPLE_JOB.splitlines())
    + "</body></html>"
)


def public(host: str, port: int) -> list[str]:
    return [PUBLIC_IP]


Handler = Callable[[httpx.Request], httpx.Response]


def fetcher(handler: Handler, resolve: Callable[[str, int], list[str]] = public) -> Fetcher:
    return Fetcher(resolve=resolve, transport=httpx.MockTransport(handler))


def site(pages: dict[str, httpx.Response], seen: list[httpx.Request] | None = None) -> Handler:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        key = f"{request.headers['host']}{request.url.raw_path.decode()}"
        return pages.get(key, httpx.Response(404))

    return handle


def html_page(body: str) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)


def never(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"nenhuma requisição deveria ser feita: {request.url}")


# --- URL ---


def test_canonical_url_drops_tracking_and_fragment() -> None:
    url = "HTTPS://Careers.Example.com/vagas/123?utm_source=x&gh_src=1&id=9&fbclid=abc#topo"
    assert canonical_url(url) == "https://careers.example.com/vagas/123?gh_src=1&id=9"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.linkedin.com/jobs/view/123",
        "https://br.linkedin.com/jobs/view/123",
        "https://lnkd.in/abc",
        "https://empresa.gupy.io/jobs/123",
        "https://br.indeed.com/viewjob?jk=1",
        "https://www.indeed.com.br/viewjob?jk=1",
        "https://www.glassdoor.com.br/vaga/1",
        "https://www.catho.com.br/vagas/1",
        "https://www.infojobs.com.br/vaga-1",
        "https://www.vagas.com.br/vagas/v1",
    ],
)
def test_job_boards_without_public_api_are_refused(url: str) -> None:
    with pytest.raises(FetchError, match="Colar texto"):
        fetcher(never).fetch_job(url)


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("ftp://example.com/vaga", "http"),
        ("javascript:alert(1)", "http"),
        ("https://user:senha@example.com/vaga", "usuário e senha"),
        ("https://example.com:8443/vaga", "portas padrão"),
        ("http://[::1", "válido"),
    ],
)
def test_bad_urls_are_refused(url: str, message: str) -> None:
    with pytest.raises(FetchError, match=message):
        check_url(canonical_url(url))


# --- SSRF ---


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.0.10", "169.254.169.254", "::1", "fd00::1",
     "::ffff:127.0.0.1", "0.0.0.0", "100.64.0.1"]  # noqa: S104,
)  # fmt: skip
def test_internal_addresses_are_refused_before_connecting(ip: str) -> None:
    with pytest.raises(FetchError, match="endereço interno"):
        fetcher(never, resolve=lambda h, p: [ip]).fetch_job("https://vagas.example.com/1")


def test_one_internal_address_among_public_ones_is_enough_to_refuse() -> None:
    with pytest.raises(FetchError, match="endereço interno"):
        fetcher(never, resolve=lambda h, p: [PUBLIC_IP, "10.0.0.1"]).fetch_job(
            "https://vagas.example.com/1"
        )


def test_ip_literal_in_the_link_is_checked() -> None:
    with pytest.raises(FetchError, match="endereço interno"):
        fetcher(never).fetch_job("http://169.254.169.254/latest/meta-data")


def test_redirect_to_internal_address_is_refused() -> None:
    def resolve(host: str, port: int) -> list[str]:
        return ["127.0.0.1"] if host == "interno.example.com" else [PUBLIC_IP]

    pages = {
        "vagas.example.com/1": httpx.Response(
            302, headers={"location": "http://interno.example.com/admin"}
        ),
    }
    with pytest.raises(FetchError, match="endereço interno"):
        fetcher(site(pages), resolve).fetch_job("https://vagas.example.com/1")


def test_redirect_to_blocked_site_and_too_many_redirects_are_refused() -> None:
    pages = {
        "a.example.com/1": httpx.Response(
            301, headers={"location": "https://www.linkedin.com/jobs/1"}
        )
    }
    with pytest.raises(FetchError, match="Colar texto"):
        fetcher(site(pages)).fetch_job("https://a.example.com/1")

    loop = {
        f"a.example.com/{i}": httpx.Response(302, headers={"location": f"/{i + 1}"})
        for i in range(10)
    }
    with pytest.raises(FetchError, match="vezes demais"):
        fetcher(site(loop)).fetch_job("https://a.example.com/0")


def test_connection_goes_to_the_validated_ip_with_original_host() -> None:
    seen: list[httpx.Request] = []
    pages = {"vagas.example.com/vaga/1": html_page(JOB_HTML)}
    job = fetcher(site(pages, seen)).fetch_job("https://vagas.example.com/vaga/1?utm_medium=x")
    page_request = seen[-1]
    assert page_request.url.host == PUBLIC_IP
    assert page_request.headers["host"] == "vagas.example.com"
    assert page_request.headers["user-agent"] == USER_AGENT
    assert page_request.extensions["sni_hostname"] == "vagas.example.com"
    assert job.url == "https://vagas.example.com/vaga/1"
    assert job.source == "manual_url"


# --- robots.txt, limites e formatos ---


def test_robots_txt_is_respected() -> None:
    robots = httpx.Response(200, text="User-agent: *\nDisallow: /vagas/\n")
    pages = {
        "x.example.com/robots.txt": robots,
        "x.example.com/vagas/1": html_page(JOB_HTML),
        "x.example.com/carreiras/1": html_page(JOB_HTML),
    }
    with pytest.raises(FetchError, match="não ser lido"):
        fetcher(site(pages)).fetch_job("https://x.example.com/vagas/1")
    assert "Requisitos" in fetcher(site(pages)).fetch_job("https://x.example.com/carreiras/1").text


def test_big_pages_and_other_formats_are_refused() -> None:
    big = httpx.Response(
        200, headers={"content-type": "text/html"}, content=b"a" * (MAX_BYTES + 10)
    )
    with pytest.raises(FetchError, match="grande demais"):
        fetcher(site({"x.example.com/1": big})).fetch_job("https://x.example.com/1")
    image = httpx.Response(200, headers={"content-type": "image/png"}, content=b"\x89PNG")
    with pytest.raises(FetchError, match="nem um PDF"):
        fetcher(site({"x.example.com/1": image})).fetch_job("https://x.example.com/1")
    with pytest.raises(FetchError, match="erro \\(404\\)"):
        fetcher(site({})).fetch_job("https://x.example.com/1")


def test_page_that_needs_javascript_asks_to_paste() -> None:
    empty = html_page("<html><body><div id='root'></div><script>app()</script></body></html>")
    with pytest.raises(FetchError, match="JavaScript"):
        fetcher(site({"x.example.com/1": empty})).fetch_job("https://x.example.com/1")


def test_html_text_skips_scripts_and_menus() -> None:
    job = fetcher(site({"x.example.com/1": html_page(JOB_HTML)})).fetch_job(
        "https://x.example.com/1"
    )
    assert "var a" not in job.text and "Menu" not in job.text
    assert "Requisitos" in job.text and "- Conhecimento em PostgreSQL e Docker" in job.text


def test_structured_job_posting_data_is_preferred() -> None:
    posting = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Organization", "name": "Outra"},
            {
                "@type": "JobPosting",
                "title": "Engenheira de Dados",
                "hiringOrganization": {"@type": "Organization", "name": "Lumen"},
                "jobLocation": {
                    "@type": "Place",
                    "address": {"addressLocality": "Recife", "addressRegion": "PE"},
                },
                "jobLocationType": "TELECOMMUTE",
                "description": html.escape("<p>Requisitos</p><ul><li>Spark</li></ul>") * 10,
            },
        ],
    }
    markup = f'<script type="application/ld+json">{json.dumps(posting)}</script><p>Cookies</p>'
    text = page_text(markup)
    assert text.startswith("Cargo: Engenheira de Dados\nEmpresa: Lumen\nLocal: Recife, PE")
    assert "Modelo de trabalho: remoto" in text and "- Spark" in text and "Cookies" not in text


# --- Greenhouse e Lever ---


def test_ats_links_map_to_public_apis() -> None:
    assert ats_api_url("https://boards.greenhouse.io/lumen/jobs/4012345") == (
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/lumen/jobs/4012345",
        "4012345",
    )
    new_board = ats_api_url("https://job-boards.greenhouse.io/lumen/jobs/77")
    assert new_board is not None and new_board[1].endswith("/lumen/jobs/77")
    lever_id = "5ac21346-8e0c-4494-8e7a-3eb92ff77902"
    assert ats_api_url(f"https://jobs.lever.co/lumen/{lever_id}/apply") == (
        "lever",
        f"https://api.lever.co/v0/postings/lumen/{lever_id}",
        lever_id,
    )
    eu = ats_api_url(f"https://jobs.eu.lever.co/lumen/{lever_id}")
    assert eu is not None and eu[1].startswith("https://api.eu.lever.co")
    assert ats_api_url("https://lumen.com/careers/123") is None


def test_greenhouse_job_is_read_from_the_api_without_robots() -> None:
    seen: list[httpx.Request] = []
    api = {
        "title": "Desenvolvedora Back-end",
        "company_name": "Lumen",
        "location": {"name": "Remoto - Brasil"},
        "content": html.escape("<h3>Requisitos</h3><ul><li>Python</li></ul>"),
    }
    pages = {"boards-api.greenhouse.io/v1/boards/lumen/jobs/42": httpx.Response(200, json=api)}
    job = fetcher(site(pages, seen)).fetch_job(
        "https://boards.greenhouse.io/lumen/jobs/42?gh_src=x"
    )
    assert (job.source, job.external_id) == ("greenhouse", "42")
    assert job.text.startswith(
        "Cargo: Desenvolvedora Back-end\nEmpresa: Lumen\nLocal: Remoto - Brasil"
    )
    assert "- Python" in job.text
    assert [r.headers["host"] for r in seen] == ["boards-api.greenhouse.io"]


def test_lever_job_is_read_from_the_api() -> None:
    lever_id = "5ac21346-8e0c-4494-8e7a-3eb92ff77902"
    api = {
        "text": "Analista de Dados",
        "categories": {"location": "São Paulo", "commitment": "CLT"},
        "workplaceType": "hybrid",
        "descriptionPlain": "Vaga para o time de dados.",
        "lists": [{"text": "Requisitos", "content": "<li>SQL</li><li>Power BI</li>"}],
    }
    pages = {f"api.lever.co/v0/postings/lumen/{lever_id}": httpx.Response(200, json=api)}
    job = fetcher(site(pages)).fetch_job(f"https://jobs.lever.co/lumen/{lever_id}")
    assert job.source == "lever"
    assert "Cargo: Analista de Dados" in job.text and "Requisitos\n- SQL\n- Power BI" in job.text

    with pytest.raises(FetchError, match="não está mais disponível"):
        fetcher(site({})).fetch_job(f"https://jobs.lever.co/lumen/{lever_id}")

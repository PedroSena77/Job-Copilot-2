"""Leitura de UMA página de vaga a pedido do usuário (docs/job-sources.md, "Entrada manual").

Regras: só http/https nas portas padrão; domínios de sites de emprego sem API pública são
recusados; DNS resolvido aqui e todos os IPs precisam ser públicos (proteção SSRF); a conexão
é feita no IP já validado (evita troca de DNS no meio); no máximo 3 redirecionamentos,
cada um validado de novo; respeita robots.txt; 10 s; 2 MB; só HTML, PDF (e JSON das APIs
públicas de Greenhouse e Lever). Nenhum link da página é seguido.
"""

import html
import ipaddress
import json
import re
import socket
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from app.core.logging import get_logger
from app.services.documents import DocumentError, extract_text

log = get_logger(__name__)

USER_AGENT = "JobCopilot/0.1 (leitura de uma vaga a pedido do usuario; sem coleta automatica)"
TIMEOUT_S = 10.0
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
MIN_TEXT = 200

# Sites de emprego sem API pública para este uso (docs/job-sources.md, "Fontes proibidas").
BLOCKED_SUFFIXES = (
    "linkedin.com",
    "lnkd.in",
    "gupy.io",
    "catho.com.br",
    "infojobs.com.br",
    "vagas.com.br",
    "vagas.com",
)
BLOCKED_LABELS = {"linkedin", "indeed", "glassdoor"}  # qualquer TLD (indeed.com.br, ...)

_TRACKING = re.compile(
    r"^(utm_.*|fbclid|gclid|msclkid|mc_[ce]id|_hs.*|trk.*|trackingid|refid|ref|source|src|"
    r"origin|lipi|recommendedflavor|ebp|cmp|campaign.*)$",
    re.IGNORECASE,
)


class FetchError(Exception):
    """Mensagem pronta para a pessoa."""


PASTE_HINT = "Abra a vaga no navegador, copie o texto e use a opção Colar texto."


@dataclass(frozen=True)
class FetchedJob:
    url: str  # link canônico (sem rastreamento)
    text: str
    source: str  # manual_url | greenhouse | lever
    external_id: str | None = None


# --- URL ---


def canonical_url(url: str) -> str:
    """Remove fragmento e parâmetros de rastreamento; mantém o resto como está."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        raise FetchError("Esse link não parece válido.") from None
    query = [
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING.match(k)
    ]
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path or "/", urlencode(query), "")
    )


def is_blocked_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    if any(host == s or host.endswith("." + s) for s in BLOCKED_SUFFIXES):
        return True
    return any(label in BLOCKED_LABELS for label in host.split("."))


def check_url(url: str) -> tuple[str, str, int]:
    """Valida esquema, porta e domínio. Devolve (esquema, host, porta)."""
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except ValueError:
        raise FetchError("Esse link não parece válido.") from None
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise FetchError("Use um link que comece com http:// ou https://.")
    if parts.username or parts.password:
        raise FetchError("Links com usuário e senha não são aceitos.")
    default = 443 if parts.scheme == "https" else 80
    if port not in (None, default):
        raise FetchError("Só aceitamos links nas portas padrão da web.")
    host = parts.hostname.lower()
    if is_blocked_host(host):
        raise FetchError(
            f"Não lemos páginas desse site (ele não permite leitura automática). {PASTE_HINT}"
        )
    return parts.scheme, host, default


# --- Greenhouse e Lever (APIs públicas) ---

_GREENHOUSE = re.compile(r"^(?:job-)?boards(?:\.eu)?\.greenhouse\.io$")
_LEVER = re.compile(r"^jobs(\.eu)?\.lever\.co$")


def ats_api_url(url: str) -> tuple[str, str, str] | None:
    """Link de vaga do Greenhouse/Lever → (fonte, URL da API pública, id externo)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    segments = [s for s in parts.path.split("/") if s]
    if _GREENHOUSE.match(host) and len(segments) >= 3 and segments[1] == "jobs":
        token, job_id = segments[0], segments[2]
        if re.fullmatch(r"\d+", job_id):
            return (
                "greenhouse",
                f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{job_id}",
                job_id,
            )
    m = _LEVER.match(host)
    if m and len(segments) >= 2 and re.fullmatch(r"[0-9a-f-]{36}", segments[1]):
        api_host = "api.eu.lever.co" if m.group(1) else "api.lever.co"
        return (
            "lever",
            f"https://{api_host}/v0/postings/{segments[0]}/{segments[1]}",
            segments[1],
        )
    return None


def greenhouse_text(data: dict[str, Any]) -> str:
    head = [
        f"Cargo: {data.get('title') or ''}",
        f"Empresa: {data['company_name']}" if data.get("company_name") else "",
        f"Local: {(data.get('location') or {}).get('name') or ''}",
    ]
    return (
        "\n".join(h for h in head if h.split(": ", 1)[1])
        + "\n\n"
        + html_to_text(html.unescape(data.get("content") or ""))
    )


def lever_text(data: dict[str, Any]) -> str:
    categories = data.get("categories") or {}
    head = [
        f"Cargo: {data.get('text') or ''}",
        f"Local: {categories.get('location') or ''}",
        f"Modelo de trabalho: {data.get('workplaceType') or ''}",
        f"Contratação: {categories.get('commitment') or ''}",
    ]
    body = [data.get("descriptionPlain") or html_to_text(data.get("description") or "")]
    for block in data.get("lists") or []:
        body.append(f"{block.get('text', '')}\n{html_to_text(block.get('content') or '')}")
    body.append(data.get("additionalPlain") or "")
    return (
        "\n".join(h for h in head if h.split(": ", 1)[1])
        + "\n\n"
        + "\n\n".join(b for b in body if b)
    )


# --- HTML → texto ---

_BLOCK = {
    "p", "div", "section", "article", "header", "footer", "br", "li", "ul", "ol", "tr",
    "h1", "h2", "h3", "h4", "h5", "h6", "table", "main", "aside", "dd", "dt",
}  # fmt: skip
_SKIP = {"script", "style", "noscript", "svg", "template", "head", "nav", "form", "iframe"}


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.json_ld: list[str] = []
        self._in_json_ld = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and ("type", "application/ld+json") in attrs:
            self._in_json_ld = True
            self.json_ld.append("")
            return
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if self._in_json_ld and tag == "script":
            self._in_json_ld = False
        elif tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK and tag != "li":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self.json_ld[-1] += data
        elif not self.skip:
            self.parts.append(data)


def _tidy(text: str) -> str:
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln in {"", "-"}:
            if out and out[-1] != "":
                out.append("")
        else:
            out.append(ln)
    return "\n".join(out).strip()


def html_to_text(markup: str) -> str:
    parser = _TextParser()
    parser.feed(markup)
    return _tidy("".join(parser.parts))


def _job_posting(node: Any) -> dict[str, Any] | None:
    if isinstance(node, list):
        for child in node:
            found = _job_posting(child)
            if found:
                return found
    elif isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            return node
        return _job_posting(node.get("@graph"))
    return None


def page_text(markup: str) -> str:
    """Prefere os dados estruturados schema.org/JobPosting; senão, o texto visível da página."""
    parser = _TextParser()
    parser.feed(markup)
    for raw in parser.json_ld:
        try:
            posting = _job_posting(json.loads(raw))
        except ValueError:
            continue
        if not posting:
            continue
        org = posting.get("hiringOrganization") or {}
        places = posting.get("jobLocation") or []
        place = places[0] if isinstance(places, list) and places else places
        address = (place or {}).get("address") or {} if isinstance(place, dict) else {}
        city = (
            ", ".join(
                str(address[k]) for k in ("addressLocality", "addressRegion") if address.get(k)
            )
            if isinstance(address, dict)
            else ""
        )
        head = [
            f"Cargo: {posting.get('title') or ''}",
            f"Empresa: {org.get('name') if isinstance(org, dict) else org or ''}",
            f"Local: {city}",
            "Modelo de trabalho: remoto" if posting.get("jobLocationType") == "TELECOMMUTE" else "",
        ]
        description = html_to_text(html.unescape(str(posting.get("description") or "")))
        if len(description) >= MIN_TEXT // 2:
            header = "\n".join(h for h in head if h and h.split(": ", 1)[1].strip())
            return f"{header}\n\n{description}"
    return _tidy("".join(parser.parts))


# --- Rede ---

Resolver = Callable[[str, int], list[str]]


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise FetchError("Não encontramos esse site. Confira o link.") from None
    return sorted({str(info[4][0]) for info in infos})


def _public_ip(host: str, port: int, resolve: Resolver) -> str:
    try:
        literal = ipaddress.ip_address(host)
        candidates = [str(literal)]
    except ValueError:
        candidates = resolve(host, port)
    if not candidates:
        raise FetchError("Não encontramos esse site. Confira o link.")
    for candidate in candidates:
        ip = ipaddress.ip_address(candidate)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            log.warning("fetch_blocked_ip", host=host)
            raise FetchError("Esse link aponta para um endereço interno e não pode ser lido.")
    return candidates[0]


@dataclass(frozen=True)
class _Response:
    url: str
    status: int
    content_type: str
    body: bytes


class Fetcher:
    def __init__(
        self,
        *,
        resolve: Resolver = system_resolver,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.resolve = resolve
        self.transport = transport

    def _get(self, url: str, *, accept: str, limit: int = MAX_BYTES) -> _Response:
        """GET seguro, com cada redirecionamento validado de novo."""
        with httpx.Client(
            transport=self.transport, timeout=TIMEOUT_S, follow_redirects=False
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                scheme, host, port = check_url(url)
                ip = _public_ip(host, port, self.resolve)
                parts = urlsplit(url)
                ip_host = f"[{ip}]" if ":" in ip else ip
                pinned = urlunsplit((scheme, ip_host, parts.path or "/", parts.query, ""))
                headers = {"Host": host, "User-Agent": USER_AGENT, "Accept": accept}
                extensions = {"sni_hostname": host} if scheme == "https" else {}
                try:
                    with client.stream(
                        "GET", pinned, headers=headers, extensions=extensions
                    ) as response:
                        if response.is_redirect:
                            location = response.headers.get("location")
                            if not location:
                                raise FetchError("A página respondeu de um jeito inesperado.")
                            url = urljoin(url, location)
                            continue
                        content_type = response.headers.get("content-type", "").lower()
                        declared = response.headers.get("content-length")
                        if declared and declared.isdigit() and int(declared) > limit:
                            raise FetchError("A página é grande demais para ler. " + PASTE_HINT)
                        body = bytearray()
                        for chunk in response.iter_bytes():
                            body.extend(chunk)
                            if len(body) > limit:
                                raise FetchError("A página é grande demais para ler. " + PASTE_HINT)
                        return _Response(url, response.status_code, content_type, bytes(body))
                except httpx.TimeoutException:
                    raise FetchError(
                        "O site demorou demais para responder. " + PASTE_HINT
                    ) from None
                except httpx.HTTPError:
                    raise FetchError("Não conseguimos acessar esse site. " + PASTE_HINT) from None
        raise FetchError("A página redirecionou vezes demais. " + PASTE_HINT)

    def _allowed_by_robots(self, url: str) -> bool:
        parts = urlsplit(url)
        robots_url = urlunsplit((parts.scheme, parts.netloc, "/robots.txt", "", ""))
        try:
            robots = self._get(robots_url, accept="text/plain", limit=256 * 1024)
        except FetchError:
            return True  # sem robots.txt acessível = sem restrição declarada
        if robots.status != 200:  # 4xx/5xx: trata como ausente
            return True
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(robots.body.decode("utf-8", errors="replace").splitlines())
        return parser.can_fetch(USER_AGENT, url)

    def fetch_job(self, url: str) -> FetchedJob:
        url = canonical_url(url)
        check_url(url)

        ats = ats_api_url(url)
        if ats:
            source, api_url, external_id = ats
            api = self._get(api_url, accept="application/json")
            if api.status != 200 or "json" not in api.content_type:
                raise FetchError("Essa vaga não está mais disponível no site da empresa.")
            data = json.loads(api.body)
            text = greenhouse_text(data) if source == "greenhouse" else lever_text(data)
            return FetchedJob(url=url, text=text, source=source, external_id=external_id)

        if not self._allowed_by_robots(url):
            raise FetchError("Esse site pede para não ser lido por programas. " + PASTE_HINT)
        page = self._get(url, accept="text/html,application/xhtml+xml,application/pdf")
        content_type, body = page.content_type, page.body
        if page.status != 200:
            raise FetchError(
                f"A página respondeu com erro ({page.status}). Confira o link. " + PASTE_HINT
            )
        if "pdf" in content_type:
            try:
                text = extract_text(body, "pdf")
            except DocumentError as exc:
                raise FetchError(str(exc)) from None
        elif "html" in content_type:
            charset = re.search(r"charset=([\w-]+)", content_type)
            try:
                markup = body.decode(charset.group(1) if charset else "utf-8", errors="replace")
            except LookupError:
                markup = body.decode("utf-8", errors="replace")
            text = page_text(markup)
        else:
            raise FetchError("Esse link não é uma página nem um PDF. " + PASTE_HINT)
        if len(text) < MIN_TEXT:
            raise FetchError(
                "Não encontramos o texto da vaga nessa página (ela pode depender de JavaScript ou "
                "de login). " + PASTE_HINT
            )
        log.info("job_url_fetched", host=urlsplit(page.url).hostname, size=len(body))
        return FetchedJob(url=canonical_url(page.url), text=text, source="manual_url")


@lru_cache
def get_fetcher() -> Fetcher:
    return Fetcher()

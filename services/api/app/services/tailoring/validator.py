"""Verificador determinístico das frases do CV direcionado (docs/ai-rules.md, "Validador").

Roda sobre TODA frase gerada antes de salvar. Duas saídas possíveis:
- rejeição: a frase não entra (fonte inválida, data ou empresa diferente da fonte);
- alertas: a frase entra com confiança baixa e destaque na revisão (número novo,
  ferramenta não declarada, afirmação de senioridade/liderança, palavra-chave sem evidência).
Nenhuma frase com alerta é aprovada automaticamente.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from app.models import ResumeItem
from app.services.tailoring.dictionary import KNOWN_TERMS

FLAG_LABELS = {
    "new_number": "Número que não aparece nas fontes",
    "undeclared_tool": "Ferramenta ou tecnologia que não está nas fontes",
    "seniority_claim": "Afirma liderança ou senioridade que as fontes não mostram",
    "unsupported_keyword": "Palavra-chave da vaga sem evidência no seu CV",
}
REJECT_LABELS = {
    "invalid_source": "sem fonte válida no seu currículo confirmado",
    "date_mismatch": "traz uma data diferente das fontes",
    "company_mismatch": "cita uma empresa que não é a da fonte",
    "empty": "texto vazio",
    "wrong_parent": "não pertence à experiência ou projeto em que foi colocada",
}

_TOOL_CATEGORIES = {"tool", "technology", "certification"}
_SENIORITY = re.compile(
    r"\b(lidere[il]|liderou|liderando|liderança|lider|líder|gerenciei|gerenciou|gerente|"
    r"coordenei|coordenou|coordenador[a]?|chefiei|chefe|head|diretor[a]?|gestor[a]?|"
    r"gestão de (?:equipe|time|pessoas)|s[êe]nior|especialista|principal|staff|"
    r"led|managed|manager)\b",
    re.IGNORECASE,
)
_NUMBER = re.compile(r"(?<![\w])(?:R\$\s?)?\d[\d.,]*\s?%?")
_YEAR = re.compile(r"\b(19[5-9]\d|20\d\d)\b")


def fold(text: str) -> str:
    """minúsculas, sem acento, espaços simples."""
    clean = "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", clean).strip()


def term_in(term: str, text: str) -> bool:
    t = re.escape(fold(term))
    return re.search(rf"(?<![\w.#+/-]){t}(?![\w#+/-])", fold(text)) is not None


def item_text(item: ResumeItem) -> str:
    """Todo o texto de um item, inclusive datas, para comparar com a frase gerada."""
    parts: list[str] = [
        item.role or "",
        item.company or "",
        item.institution or "",
        item.location or "",
        item.description or "",
        " ".join(str(b.get("text", "")) for b in item.bullets or []),
        " ".join(item.skills or []),
        " ".join(str(m) for m in item.measurable_results or []),
    ]
    for d in (item.start_date, item.end_date):
        if isinstance(d, date):
            parts.append(f"{d.year} {d.month:02d}/{d.year}")
    return "\n".join(p for p in parts if p)


def _numbers(text: str) -> set[str]:
    """Números normalizados: "R$ 9.000" → "9000", "30%" → "30", "3,5" → "35"."""
    out = set()
    for raw in _NUMBER.findall(text):
        digits = re.sub(r"\D", "", raw)
        if digits:
            out.add(digits.lstrip("0") or "0")
    return out


@dataclass
class Verdict:
    ok: bool
    flags: list[str] = field(default_factory=list)
    reason: str | None = None  # código de rejeição

    @property
    def confidence_cap(self) -> str | None:
        return "low" if self.flags else None


@dataclass
class Context:
    """Tudo o que o verificador precisa saber sobre o currículo da pessoa."""

    items: dict[str, ResumeItem]  # id (str) → item verificado do próprio usuário
    unsupported_keywords: Sequence[str] = ()  # termos de ATS "not_evidenced"

    def __post_init__(self) -> None:
        self.companies = {
            fold(i.company): str(i.id)
            for i in self.items.values()
            if i.company and len(i.company) > 2
        }
        self.all_skills = {s for i in self.items.values() for s in (i.skills or [])}


def check(text: str, source_ids: Iterable[str], ctx: Context, *, extra_text: str = "") -> Verdict:
    """extra_text: texto que também pode ser citado sem ser fato do CV (ex.: a própria vaga,
    numa frase de ligação da carta)."""
    text = (text or "").strip()
    if not text:
        return Verdict(False, reason="empty")
    sources = [ctx.items[s] for s in dict.fromkeys(source_ids) if s in ctx.items]
    if not sources:
        return Verdict(False, reason="invalid_source")
    source_text = "\n".join([*(item_text(i) for i in sources), extra_text])
    source_ids_set = {str(i.id) for i in sources}

    # Rejeições: datas e empresas precisam ser as da fonte.
    years_in_sources = set(_YEAR.findall(source_text))
    if any(y not in years_in_sources for y in _YEAR.findall(text)):
        return Verdict(False, reason="date_mismatch")
    folded = fold(text)
    for company, owner in ctx.companies.items():
        if owner not in source_ids_set and re.search(rf"\b{re.escape(company)}\b", folded):
            return Verdict(False, reason="company_mismatch")

    flags: list[str] = []
    source_numbers = _numbers(source_text)
    text_numbers = _numbers(_YEAR.sub(" ", text))
    if any(n not in source_numbers for n in text_numbers):
        flags.append("new_number")

    tools = {t for t, c in KNOWN_TERMS.items() if c in _TOOL_CATEGORIES} | ctx.all_skills
    if any(term_in(t, text) and not term_in(t, source_text) for t in tools):
        flags.append("undeclared_tool")

    source_seniority = {fold(m) for m in _SENIORITY.findall(source_text)}
    if any(fold(m) not in source_seniority for m in _SENIORITY.findall(text)):
        flags.append("seniority_claim")

    if any(term_in(k, text) for k in ctx.unsupported_keywords):
        flags.append("unsupported_keyword")
    return Verdict(True, flags=flags)

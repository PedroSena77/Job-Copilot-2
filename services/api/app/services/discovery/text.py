"""Normalização de texto e inferências simples (sem IA) usadas no pré-filtro."""

import re
import unicodedata

_REMOTE = re.compile(r"\b(remot[oa]|remote|home ?office|anywhere|100% remoto)\b", re.I)
_HYBRID = re.compile(r"\b(h[íi]brid[oa]|hybrid)\b", re.I)
_ONSITE = re.compile(r"\b(presencial|on[- ]?site|in[- ]office)\b", re.I)

_SENIORITY = [
    ("internship", re.compile(r"\b(est[áa]gi[oa]|estagi[áa]ri[oa]|intern(ship)?|trainee)\b", re.I)),
    (
        "leadership",
        re.compile(r"\b(head|director|diretor[a]?|gerente|manager|coordenador[a]?|lead)\b", re.I),
    ),
    ("specialist", re.compile(r"\b(especialista|specialist|principal|staff)\b", re.I)),
    ("senior", re.compile(r"\b(s[êe]nior|sr\.?)\b", re.I)),
    ("mid", re.compile(r"\b(pleno|pl\.?|mid[- ]?level|mid)\b", re.I)),
    ("junior", re.compile(r"\b(j[úu]nior|jr\.?|entry[- ]level)\b", re.I)),
]


def fold(text: str) -> str:
    """minúsculas, sem acento, espaços simples."""
    clean = "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", clean).strip()


def phrase_in(phrase: str, text: str) -> bool:
    """A frase inteira aparece no texto, sem acento e sem diferenciar maiúsculas."""
    p = fold(phrase)
    if not p:
        return False
    return re.search(rf"(?<![\w]){re.escape(p)}(?![\w])", fold(text)) is not None


def infer_work_mode(*texts: str | None) -> str | None:
    joined = " ".join(t for t in texts if t)
    if _HYBRID.search(joined):
        return "hybrid"
    if _REMOTE.search(joined):
        return "remote"
    if _ONSITE.search(joined):
        return "onsite"
    return None


def infer_seniority(title: str) -> str | None:
    for value, pattern in _SENIORITY:
        if pattern.search(title):
            return value
    return None

"""Compatibilidade com ATS, ats_check_version v1 (docs/ai-rules.md, "Compatibilidade com ATS").

Tudo determinístico. Para cada palavra-chave da vaga:
- present: já aparece no CV direcionado (o termo, uma variante da vaga ou um sinônimo curado);
- evidenced: não aparece, mas um item verificado do CV sustenta → pode entrar, com fonte;
- not_evidenced: sem sustentação → nunca entra; vira pergunta se for "high".
Cobertura = Σ peso(present) / Σ peso(todos), com high = 3, medium = 2, low = 1.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from app.services.tailoring.dictionary import SYNONYMS

ATS_CHECK_VERSION = "v1"
WEIGHT = {"high": 3, "medium": 2, "low": 1}
MAX_MENTIONS = 2


def fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    )


def _chunks(term: str) -> list[str]:
    return re.findall(r"[a-z0-9+#]+", fold(term))


def term_pattern(term: str) -> re.Pattern[str] | None:
    """ "Node.js" casa com "NodeJS", "node js" e "node.js"; "API" casa com "APIs"."""
    chunks = _chunks(term)
    if not chunks:
        return None
    body = r"[\s.\-_/]?".join(re.escape(c) for c in chunks)
    return re.compile(rf"(?<![a-z0-9+#]){body}(?:e?s)?(?![a-z0-9+#])")


def variants(term: str, extra: Iterable[str] = ()) -> list[str]:
    """O termo, as variantes que a própria vaga trouxe e os sinônimos curados."""
    out = [term, *extra]
    key = "".join(_chunks(term))
    for group in SYNONYMS:
        if any("".join(_chunks(g)) == key for g in group):
            out.extend(group)
    seen: dict[str, str] = {}
    for v in out:
        seen.setdefault("".join(_chunks(v)), v)
    return [v for k, v in seen.items() if k]


def count(term_variants: Sequence[str], text: str) -> int:
    folded = fold(text)
    total = 0
    for v in term_variants:
        pattern = term_pattern(v)
        if pattern is not None:
            total += len(pattern.findall(folded))
    return total


@dataclass(frozen=True)
class SourceText:
    item_id: str
    text: str


def build_report(
    keywords: Sequence[dict[str, Any]],
    *,
    cv_text: str,
    sources: Sequence[SourceText],
    description_complete: bool,
) -> dict[str, Any]:
    if not description_complete:
        return {
            "ats_check_version": ATS_CHECK_VERSION,
            "available": False,
            "reason": "A descrição da vaga está incompleta. Cole o texto completo da vaga "
            "para calcular a compatibilidade com ATS.",
            "terms": [],
            "coverage": None,
            "present": 0,
            "total": 0,
            "overused": [],
        }
    terms: list[dict[str, Any]] = []
    for k in keywords:
        term = str(k.get("term") or "").strip()
        if not term:
            continue
        names = variants(term, k.get("variants") or [])
        mentions = count(names, cv_text)
        evidence = [s.item_id for s in sources if count(names, s.text)]
        if mentions:
            status = "present"
        elif evidence:
            status = "evidenced"
        else:
            status = "not_evidenced"
        terms.append(
            {
                "term": term,
                "importance": k.get("importance", "medium"),
                "category": k.get("category"),
                "status": status,
                "mentions": mentions,
                "source_resume_item_ids": evidence[:3],
            }
        )
    total = sum(WEIGHT.get(t["importance"], 2) for t in terms)
    got = sum(WEIGHT.get(t["importance"], 2) for t in terms if t["status"] == "present")
    return {
        "ats_check_version": ATS_CHECK_VERSION,
        "available": True,
        "reason": None,
        "terms": terms,
        "coverage": round(100 * got / total) if total else None,
        "present": sum(t["status"] == "present" for t in terms),
        "total": len(terms),
        "overused": [t["term"] for t in terms if t["mentions"] > MAX_MENTIONS],
    }

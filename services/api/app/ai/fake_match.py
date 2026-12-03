"""IA simulada para a análise de aderência: compara palavras do requisito com o CV.

Bem mais simples que a real (não entende sinônimos nem tempo de experiência), mas segue
o mesmo formato e as mesmas regras: só cita ids que recebeu.
"""

import json
import re
import unicodedata
from typing import Any

_STOP = {
    "com", "para", "por", "uma", "dos", "das", "nos", "nas", "que", "ter", "como", "sobre",
    "conhecimento", "conhecimentos", "experiencia", "experiencias", "anos", "ano", "areas",
    "afins", "area", "boa", "bom", "solida", "solido", "desejavel", "obrigatorio", "obrigatoria",
    "nivel", "avancado", "avancada", "intermediario", "basico", "fluente", "pelo", "menos",
    "superior", "formacao", "completo", "completa", "cursando", "vivencia", "dominio", "uso",
    "and", "with", "the", "years", "experience", "knowledge", "e", "ou", "em", "de", "do", "da",
}  # fmt: skip
_NOT_ASSESSABLE = {"location"}
_LANG_LEVEL = {"basico": 1, "intermediario": 2, "avancado": 3, "fluente": 4, "nativo": 5}


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    )


def _terms(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9][a-z0-9+#./-]*[a-z0-9+#]|[a-z0-9]", _fold(text))
    return [w for w in words if len(w) >= 2 and w not in _STOP and not w.isdigit()]


def _contains(haystack: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", haystack) is not None


def _block(prompt: str, tag: str) -> list[dict[str, Any]]:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", prompt, re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def assess(prompt: str) -> dict[str, Any]:
    requirements = _block(prompt, "job_requirements")
    items = _block(prompt, "resume_items")
    texts = {str(i["id"]): _fold(json.dumps(i, ensure_ascii=False)) for i in items}

    assessments: list[dict[str, Any]] = []
    strengths: list[dict[str, Any]] = []
    questions: list[str] = []
    for req in requirements:
        text = str(req.get("requirement", ""))
        if req.get("category") in _NOT_ASSESSABLE:
            assessments.append(
                {
                    "job_requirement_id": req["id"],
                    "status": "not_assessable",
                    "rationale": "O currículo não traz essa informação.",
                    "source_resume_item_ids": [],
                }
            )
            continue
        terms = _terms(text)
        found: dict[str, list[str]] = {}
        for term in terms:
            ids = [item_id for item_id, body in texts.items() if _contains(body, term)]
            if ids:
                found[term] = ids
        sources = sorted({i for ids in found.values() for i in ids})
        if terms and len(found) == len(terms):
            status = "evidenced"
        elif found:
            status = "partial"
        else:
            status = "missing"
        if req.get("category") == "language" and status != "missing":
            status = _language_status(_fold(text), [texts[i] for i in sources])
        rationale = {
            "evidenced": f"O CV menciona {', '.join(found)}.",
            "partial": f"O CV menciona {', '.join(found) or 'termos relacionados'}, mas não tudo o que o requisito pede.",
            "missing": "Não encontramos isso no CV.",
        }[status]
        assessments.append(
            {
                "job_requirement_id": req["id"],
                "status": status,
                "rationale": rationale,
                "source_resume_item_ids": sources if status != "missing" else [],
            }
        )
        if status == "evidenced" and req.get("priority") == "mandatory":
            strengths.append({"summary": text, "source_resume_item_ids": sources[:3]})
        if status == "missing" and len(questions) < 5:
            questions.append(f"Você tem experiência com “{text}” que não está no currículo?")

    evidenced = sum(a["status"] == "evidenced" for a in assessments)
    return {
        "requirement_assessments": assessments,
        "experience_justification": "Comparação simples entre os termos da vaga e as experiências do CV.",
        "seniority_justification": "",
        "sector_match": None,
        "sector_justification": "A IA simulada não compara setores.",
        "strengths": strengths[:5],
        "improvement_opportunities": [
            "Detalhe no currículo as ferramentas e resultados ligados aos requisitos em falta."
        ]
        if evidenced < len(assessments)
        else [],
        "questions_for_user": questions,
        "explanation": (
            f"O currículo mostra evidência para {evidenced} de {len(assessments)} requisitos "
            "(análise simulada, apenas por palavras)."
        ),
    }


def _language_status(requirement: str, sources: list[str]) -> str:
    wanted = max((v for k, v in _LANG_LEVEL.items() if k in requirement), default=0)
    have = max((v for body in sources for k, v in _LANG_LEVEL.items() if k in body), default=0)
    if not wanted or have >= wanted:
        return "evidenced"
    return "partial"

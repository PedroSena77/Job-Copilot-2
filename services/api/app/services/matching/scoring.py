"""Score de aderência, scoring_version v1 (docs/ai-rules.md, "Score de aderência").

Funções puras, sem banco nem IA: recebem as classificações já validadas e devolvem todos
os números. Qualquer mudança de regra aqui exige nova SCORING_VERSION.
"""

import math
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field

SCORING_VERSION = "v1"

# Dimensão → peso (soma 1,0)
WEIGHTS: dict[str, float] = {
    "skills": 0.35,
    "experience": 0.25,
    "seniority": 0.15,
    "location": 0.10,
    "language": 0.10,
    "sector": 0.05,
}

DIMENSION_LABELS: dict[str, str] = {
    "skills": "Competências",
    "experience": "Experiência relevante",
    "seniority": "Senioridade",
    "location": "Localização e modelo de trabalho",
    "language": "Idioma",
    "sector": "Setor",
}

# Categoria de requisito → dimensão. Requisitos de "location" não entram em dimensão
# (a dimensão de localização é calculada por regra), mas contam nas penalidades.
CATEGORY_DIMENSION: dict[str, str] = {
    "skill": "skills",
    "tool": "skills",
    "certification": "skills",
    "education": "skills",
    "soft_skill": "skills",
    "experience": "experience",
    "language": "language",
}

PRIORITY_WEIGHT = {"mandatory": 2.0, "preferred": 1.0, "bonus": 0.5}
SOFT_SKILL_MAX_WEIGHT = 0.5
CREDIT = {"evidenced": 1.0, "partial": 0.5, "missing": 0.0}

SENIORITY_RANK = {
    "internship": 0,
    "junior": 1,
    "mid": 2,
    "senior": 3,
    "specialist": 4,
    "leadership": 4,
}
SECTOR_SCORE = {"same": 100.0, "adjacent": 50.0, "different": 0.0}

MISSING_MANDATORY_PENALTY = 15
MAX_PENALTY = 45
ELIMINATORY_CAP = 40


@dataclass(frozen=True)
class AssessedRequirement:
    id: str
    requirement: str
    category: str
    priority: str
    is_eliminatory: bool
    status: str  # evidenced | partial | missing | not_assessable


@dataclass
class Dimension:
    key: str
    score: float | None  # None = não avaliável
    base_weight: float
    weight: float = 0.0  # peso efetivo depois de redistribuir
    note: str = ""  # por que não é avaliável, ou como foi calculado
    requirement_ids: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return DIMENSION_LABELS[self.key]


@dataclass
class ScoreResult:
    overall: int
    base: float
    dimensions: list[Dimension]
    penalty: int
    eliminatory_cap: bool
    critical_gaps: list[AssessedRequirement]
    limitations: list[str]
    scoring_version: str = SCORING_VERSION


def requirement_weight(req: AssessedRequirement) -> float:
    weight = PRIORITY_WEIGHT.get(req.priority, 1.0)
    if req.category == "soft_skill":
        weight = min(weight, SOFT_SKILL_MAX_WEIGHT)
    return weight


def requirement_dimension(key: str, reqs: Sequence[AssessedRequirement]) -> Dimension:
    """Nota = 100 x Σ(peso x crédito) / Σ(peso); not_assessable sai do denominador."""
    mine = [r for r in reqs if CATEGORY_DIMENSION.get(r.category) == key]
    rated = [r for r in mine if r.status in CREDIT]
    dim = Dimension(key, None, WEIGHTS[key], requirement_ids=[r.id for r in mine])
    if not mine:
        dim.note = "A vaga não traz requisitos desta dimensão."
        return dim
    if not rated:
        dim.note = "Nenhum requisito desta dimensão pôde ser avaliado com os dados disponíveis."
        return dim
    total = sum(requirement_weight(r) for r in rated)
    earned = sum(requirement_weight(r) * CREDIT[r.status] for r in rated)
    dim.score = 100 * earned / total
    skipped = len(mine) - len(rated)
    if skipped:
        dim.note = f"{skipped} requisito(s) não avaliável(is) ficou(ram) fora da conta."
    return dim


def seniority_dimension(candidate: str | None, job: str | None) -> Dimension:
    dim = Dimension("seniority", None, WEIGHTS["seniority"])
    if candidate not in SENIORITY_RANK or job not in SENIORITY_RANK:
        missing = "da vaga" if job not in SENIORITY_RANK else "do seu perfil"
        dim.note = f"Senioridade {missing} não informada."
        return dim
    distance = SENIORITY_RANK[candidate] - SENIORITY_RANK[job]
    if distance == 0:
        dim.score, dim.note = 100.0, "Mesmo nível da vaga."
    elif distance == 1:
        dim.score, dim.note = 80.0, "Um nível acima do pedido."
    elif distance == -1:
        dim.score, dim.note = 60.0, "Um nível abaixo do pedido."
    else:
        dim.score, dim.note = 20.0, "Dois ou mais níveis de distância."
    return dim


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    ).strip()


def _place_parts(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,/;]| - ", _fold(text)) if p.strip()]


def location_compatible(job_location: str, accepted: Sequence[str]) -> bool:
    """Compara partes inteiras, sem acento: "São Paulo, SP" casa com "sao paulo" (cidade)
    e com "SP" (estado), mas "PE" não casa com "Petrópolis"."""
    job_parts = _place_parts(job_location)
    if not job_parts:
        return False
    for place in accepted:
        parts = _place_parts(place)
        if not parts:
            continue
        if parts[0] == job_parts[0]:  # mesma cidade
            return True
        if len(parts) == 1 and parts[0] in job_parts:  # só o estado/região
            return True
    return False


def location_dimension(
    job_mode: str | None,
    job_location: str | None,
    accepted_modes: Sequence[str],
    accepted_locations: Sequence[str],
) -> Dimension:
    dim = Dimension("location", None, WEIGHTS["location"])
    if not job_mode or not accepted_modes:
        dim.note = (
            "A vaga não informa o modelo de trabalho."
            if not job_mode
            else "Seu perfil não informa os modelos de trabalho aceitos."
        )
        return dim
    if job_mode not in accepted_modes:
        dim.score, dim.note = 0.0, "O modelo de trabalho da vaga não está entre os que você aceita."
        return dim
    if job_mode == "remote":
        dim.score, dim.note = 100.0, "Vaga remota, modelo aceito por você."
        return dim
    if not job_location or not accepted_locations:
        dim.note = "Falta o local da vaga ou os locais aceitos no seu perfil."
        return dim
    if location_compatible(job_location, accepted_locations):
        dim.score, dim.note = 100.0, "Modelo aceito e local compatível."
    else:
        dim.score, dim.note = 40.0, "Modelo aceito, mas o local é diferente dos que você indicou."
    return dim


def sector_dimension(sector_match: str | None) -> Dimension:
    dim = Dimension("sector", None, WEIGHTS["sector"])
    if sector_match not in SECTOR_SCORE:
        dim.note = "Não foi possível comparar o setor."
        return dim
    dim.score = SECTOR_SCORE[sector_match]
    return dim


def compute_score(
    requirements: Sequence[AssessedRequirement],
    *,
    candidate_seniority: str | None,
    job_seniority: str | None,
    job_work_mode: str | None,
    job_location: str | None,
    accepted_work_modes: Sequence[str],
    accepted_locations: Sequence[str],
    sector_match: str | None,
) -> ScoreResult:
    dimensions = [
        requirement_dimension("skills", requirements),
        requirement_dimension("experience", requirements),
        seniority_dimension(candidate_seniority, job_seniority),
        location_dimension(job_work_mode, job_location, accepted_work_modes, accepted_locations),
        requirement_dimension("language", requirements),
        sector_dimension(sector_match),
    ]

    limitations: list[str] = []
    rated = [d for d in dimensions if d.score is not None]
    for d in dimensions:
        if d.score is None:
            limitations.append(f"{d.label}: não avaliável. {d.note}".strip())
    if rated:
        total = sum(d.base_weight for d in rated)
        for d in rated:
            d.weight = d.base_weight / total
        base = sum((d.score or 0.0) * d.weight for d in rated)
        if len(rated) < len(dimensions):
            limitations.append("Os pesos das dimensões avaliáveis foram redistribuídos.")
    else:
        base = 0.0
        limitations.append("Nenhuma dimensão pôde ser avaliada; o score não é confiável.")

    not_assessable = [r for r in requirements if r.status == "not_assessable"]
    if not_assessable:
        limitations.append(
            f"{len(not_assessable)} requisito(s) não puderam ser avaliados com os dados do CV."
        )

    gaps = [r for r in requirements if r.priority == "mandatory" and r.status == "missing"]
    penalty = min(MISSING_MANDATORY_PENALTY * len(gaps), MAX_PENALTY)
    score = base - penalty
    eliminatory = any(r.is_eliminatory and r.status == "missing" for r in requirements)
    if eliminatory:
        score = min(score, ELIMINATORY_CAP)
    overall = max(0, min(100, math.floor(score + 0.5)))  # arredonda 0,5 para cima
    return ScoreResult(
        overall=overall,
        base=base,
        dimensions=dimensions,
        penalty=penalty,
        eliminatory_cap=eliminatory,
        critical_gaps=gaps,
        limitations=limitations,
    )

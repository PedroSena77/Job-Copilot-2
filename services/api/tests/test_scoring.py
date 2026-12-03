"""Fórmula do score (scoring_version v1) com casos fixos calculados à mão."""

from typing import Any

import pytest

from app.services.matching.scoring import (
    AssessedRequirement,
    compute_score,
    location_compatible,
    location_dimension,
    requirement_dimension,
    seniority_dimension,
)


def req(
    category: str = "skill",
    priority: str = "mandatory",
    status: str = "evidenced",
    *,
    eliminatory: bool = False,
    id: str = "r",
) -> AssessedRequirement:
    return AssessedRequirement(
        id, f"{category} {priority}", category, priority, eliminatory, status
    )


BASE: dict[str, Any] = {
    "candidate_seniority": "mid",
    "job_seniority": "mid",
    "job_work_mode": "remote",
    "job_location": None,
    "accepted_work_modes": ["remote", "hybrid"],
    "accepted_locations": ["São Paulo"],
    "sector_match": "same",
}


def test_perfect_match_is_100() -> None:
    reqs = [req("skill"), req("experience"), req("language")]
    result = compute_score(reqs, **BASE)
    assert result.overall == 100 and result.penalty == 0 and result.limitations == []
    assert sum(d.weight for d in result.dimensions) == pytest.approx(1.0)


def test_requirement_weights_and_credits() -> None:
    # mandatory(2)·1 + preferred(1)·0,5 + bonus(0,5)·0 = 2,5 de 3,5 → 71,43
    reqs = [
        req(priority="mandatory", status="evidenced"),
        req(priority="preferred", status="partial"),
        req(priority="bonus", status="missing"),
    ]
    assert requirement_dimension("skills", reqs).score == pytest.approx(100 * 2.5 / 3.5)


def test_soft_skill_weight_is_capped() -> None:
    # soft skill obrigatória pesa 0,5: (2·1 + 0,5·0) / 2,5 = 80
    reqs = [req("tool"), req("soft_skill", status="missing")]
    assert requirement_dimension("skills", reqs).score == pytest.approx(80.0)


def test_not_assessable_leaves_the_denominator() -> None:
    reqs = [req(status="evidenced"), req(status="not_assessable")]
    dim = requirement_dimension("skills", reqs)
    assert dim.score == 100.0 and "fora da conta" in dim.note
    only_unknown = requirement_dimension("skills", [req(status="not_assessable")])
    assert only_unknown.score is None


@pytest.mark.parametrize(
    ("candidate", "job", "expected"),
    [
        ("mid", "mid", 100),
        ("senior", "mid", 80),
        ("junior", "mid", 60),
        ("internship", "mid", 20),
        ("leadership", "mid", 20),
        ("specialist", "leadership", 100),
        (None, "mid", None),
        ("mid", None, None),
    ],
)
def test_seniority_table(candidate: str | None, job: str | None, expected: float | None) -> None:
    assert seniority_dimension(candidate, job).score == expected


@pytest.mark.parametrize(
    ("mode", "location", "modes", "places", "expected"),
    [
        ("remote", None, ["remote"], [], 100),
        ("hybrid", "São Paulo, SP", ["hybrid"], ["sao paulo"], 100),
        ("onsite", "Campinas - SP", ["onsite"], ["Campinas, SP"], 100),
        ("hybrid", "Recife, PE", ["hybrid"], ["São Paulo"], 40),
        ("onsite", "São Paulo, SP", ["remote"], ["São Paulo"], 0),
        (None, "São Paulo", ["remote"], ["São Paulo"], None),
        ("remote", None, [], [], None),
        ("hybrid", None, ["hybrid"], ["São Paulo"], None),
    ],
)
def test_location_rules(
    mode: str | None,
    location: str | None,
    modes: list[str],
    places: list[str],
    expected: float | None,
) -> None:
    assert location_dimension(mode, location, modes, places).score == expected


def test_location_matching_compares_whole_parts() -> None:
    assert location_compatible("SÃO PAULO - SP", ["são paulo"])
    assert location_compatible("Campinas, SP", ["São Paulo", "SP"])  # aceita o estado todo
    assert not location_compatible("Santos, SP", ["São Paulo"])
    assert not location_compatible("Petrópolis, RJ", ["PE"])
    assert not location_compatible("São Paulo, SP", ["Paulo"])


def test_full_case_with_redistribution_and_rounding() -> None:
    """Caso fixo completo, conta feita à mão:
    competências: (2·1 + 1·0,5) / 3 = 83,33  · peso 0,35
    experiência:  (2·0,5) / 2 = 50           · peso 0,25
    senioridade:  senior vs mid = 80         · peso 0,15
    localização:  híbrido aceito, SP = 100   · peso 0,10
    idioma:       sem requisito → fora
    setor:        adjacent = 50              · peso 0,05
    soma dos pesos avaliáveis = 0,90
    base = (29,17 + 12,50 + 12,00 + 10,00 + 2,50) / 0,90 = 66,17 / 0,90 = 73,52 → 74
    """
    reqs = [
        req("tool", "mandatory", "evidenced", id="a"),
        req("skill", "preferred", "partial", id="b"),
        req("experience", "mandatory", "partial", id="c"),
    ]
    result = compute_score(
        reqs,
        **{
            **BASE,
            "candidate_seniority": "senior",
            "job_work_mode": "hybrid",
            "job_location": "São Paulo, SP",
            "sector_match": "adjacent",
        },
    )
    expected_base = (100 * 2.5 / 3 * 0.35 + 50 * 0.25 + 80 * 0.15 + 100 * 0.10 + 50 * 0.05) / 0.9
    assert result.base == pytest.approx(expected_base)
    assert result.overall == 74
    language = next(d for d in result.dimensions if d.key == "language")
    assert language.score is None and language.weight == 0
    assert any("Idioma: não avaliável" in line for line in result.limitations)
    assert any("redistribuídos" in line for line in result.limitations)


def test_missing_mandatory_costs_15_each_up_to_45() -> None:
    one = [req(status="evidenced"), req("tool", status="missing", id="x")]
    result = compute_score(one, **BASE)
    # competências = 2/4 = 50; experiência e idioma fora; as outras em 100
    expected = (50 * 0.35 + 100 * 0.15 + 100 * 0.10 + 100 * 0.05) / 0.65
    assert result.base == pytest.approx(expected)
    assert result.penalty == 15
    assert result.overall == round(expected - 15)
    assert [g.id for g in result.critical_gaps] == ["x"]

    many = [req(status="missing", id=str(i)) for i in range(5)]
    assert compute_score(many, **BASE).penalty == 45


def test_preferred_missing_is_not_a_critical_gap() -> None:
    result = compute_score([req(), req(priority="preferred", status="missing")], **BASE)
    assert result.penalty == 0 and result.critical_gaps == []


def test_missing_eliminatory_caps_the_score_at_40() -> None:
    reqs = [req(id=str(i)) for i in range(8)] + [
        req("language", "preferred", "missing", eliminatory=True, id="ingles")
    ]
    result = compute_score(reqs, **BASE)
    assert result.base > 40 and result.overall == 40 and result.eliminatory_cap
    assert result.critical_gaps == []  # não é obrigatório, mas mesmo assim limita a nota

    partial = [*reqs[:-1], req("language", "preferred", "partial", eliminatory=True)]
    assert compute_score(partial, **BASE).eliminatory_cap is False


def test_score_is_always_an_integer_between_0_and_100() -> None:
    result = compute_score([req(status="missing", id=str(i)) for i in range(4)], **BASE)
    assert result.overall == 1  # base 46,15 (outras dimensões em 100) menos 45 de penalidade
    assert isinstance(result.overall, int)
    nothing = compute_score(
        [],
        candidate_seniority=None,
        job_seniority=None,
        job_work_mode=None,
        job_location=None,
        accepted_work_modes=[],
        accepted_locations=[],
        sector_match=None,
    )
    assert nothing.overall == 0 and "não é confiável" in nothing.limitations[-1]


def test_rounding_half_up() -> None:
    # só senioridade (80, peso .15) e setor (50, peso .05): (12 + 2,5) / 0,20 = 72,5 → 73
    result = compute_score(
        [],
        candidate_seniority="senior",
        job_seniority="mid",
        job_work_mode=None,
        job_location=None,
        accepted_work_modes=[],
        accepted_locations=[],
        sector_match="adjacent",
    )
    assert result.base == pytest.approx(72.5)
    assert result.overall == 73  # round() do Python daria 72 (arredonda para o par)

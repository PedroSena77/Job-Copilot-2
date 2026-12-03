"""Verificador do CV direcionado: cada regra de docs/ai-rules.md com um caso fixo."""

import uuid
from datetime import date

import pytest

from app.models import ResumeItem
from app.services.tailoring.validator import Context, check, fold

EXP = ResumeItem(
    id=uuid.UUID(int=1),
    type="experience",
    role="Desenvolvedora Back-end",
    company="Lumen Analytics",
    start_date=date(2021, 3, 1),
    is_current=True,
    bullets=[
        {"id": "b1", "text": "Desenvolveu a API de conciliação em FastAPI e PostgreSQL."},
        {"id": "b2", "text": "Reduziu em 30% o tempo de processamento de lotes."},
    ],
    skills=["Python"],
    measurable_results=[],
)
INTERN = ResumeItem(
    id=uuid.UUID(int=2),
    type="experience",
    role="Estagiária de Desenvolvimento",
    company="Estúdio Ponto",
    start_date=date(2019, 1, 1),
    end_date=date(2021, 1, 1),
    bullets=[{"id": "b1", "text": "Integração de filas RabbitMQ para notificações."}],
    skills=[],
    measurable_results=[],
)
SKILLS = ResumeItem(
    id=uuid.UUID(int=3),
    type="skill",
    skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Git"],
    bullets=[],
    measurable_results=[],
)
CTX = Context(items={str(i.id): i for i in (EXP, INTERN, SKILLS)}, unsupported_keywords=["Kafka"])
E, INT, S = str(EXP.id), str(INTERN.id), str(SKILLS.id)


def test_faithful_rewrite_passes_without_flags() -> None:
    v = check("Desenvolveu API de conciliação financeira com FastAPI e PostgreSQL.", [E], CTX)
    assert v.ok and v.flags == [] and v.confidence_cap is None
    assert check("Reduziu em 30% o tempo de processamento de lotes.", [E], CTX).flags == []


@pytest.mark.parametrize(
    ("sources", "reason"),
    [
        ([], "invalid_source"),
        (["nao-existe"], "invalid_source"),
        ([str(uuid.uuid4())], "invalid_source"),
    ],
)
def test_sentence_without_valid_source_is_rejected(sources: list[str], reason: str) -> None:
    v = check("Desenvolveu APIs em Python.", sources, CTX)
    assert not v.ok and v.reason == reason


def test_empty_text_is_rejected() -> None:
    assert check("   ", [E], CTX).reason == "empty"


def test_new_numbers_are_flagged() -> None:
    assert check("Reduziu em 45% o tempo de processamento.", [E], CTX).flags == ["new_number"]
    assert check("Atendeu 2 milhões de clientes.", [E], CTX).flags == ["new_number"]
    assert check("Gerou economia de R$ 50.000.", [E], CTX).flags == ["new_number"]


def test_dates_and_companies_must_match_the_source() -> None:
    assert check("Desde 2018 desenvolve APIs em FastAPI.", [E], CTX).reason == "date_mismatch"
    assert check("Desde 2021 desenvolve APIs em FastAPI.", [E], CTX).ok
    v = check("Na Estúdio Ponto, desenvolveu APIs em FastAPI.", [E], CTX)
    assert not v.ok and v.reason == "company_mismatch"
    assert check("Na Estúdio Ponto, integrou filas RabbitMQ.", [INT], CTX).ok


def test_undeclared_tools_are_flagged() -> None:
    assert check("Desenvolveu APIs em FastAPI com Kubernetes.", [E], CTX).flags == [
        "undeclared_tool"
    ]
    # Docker existe no CV, mas não nesta fonte: também é alerta (a frase precisa da fonte certa)
    assert "undeclared_tool" in check("Empacotou a API com Docker.", [E], CTX).flags
    assert check("Empacotou a API com Docker.", [E, S], CTX).flags == []


def test_seniority_and_leadership_claims_are_flagged() -> None:
    for text in (
        "Liderou a equipe que desenvolveu a API de conciliação.",
        "Desenvolvedora Back-end Sênior com foco em APIs.",
        "Responsável pela gestão de equipe de desenvolvimento.",
        "Head de engenharia de pagamentos.",
    ):
        assert check(text, [E], CTX).flags == ["seniority_claim"], text
    assert check("Desenvolvedora Back-end com foco em APIs.", [E], CTX).flags == []


def test_job_keywords_without_evidence_are_flagged() -> None:
    v = check("Desenvolveu APIs de eventos com Kafka.", [E], CTX)
    assert "unsupported_keyword" in v.flags and v.confidence_cap == "low"


def test_fold_normalizes_case_accents_and_spaces() -> None:
    assert fold("  Integração   ÁGIL ") == "integracao agil"

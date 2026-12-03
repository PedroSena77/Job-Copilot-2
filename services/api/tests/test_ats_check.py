"""Checagem de ATS v1: normalização, classificação, cobertura e excesso de repetição."""

from typing import Any

from app.services.ats.ats_check import SourceText, build_report, count, variants

KEYWORDS: list[dict[str, Any]] = [
    {"term": "Python", "importance": "high", "category": "technology"},
    {"term": "Node.js", "importance": "high", "category": "tool"},
    {"term": "AWS", "importance": "medium", "category": "tool", "variants": []},
    {"term": "Kafka", "importance": "low", "category": "tool"},
    {"term": "API", "importance": "medium", "category": "technology"},
]


def test_normalization_handles_punctuation_plural_and_accents() -> None:
    assert count(["Node.js"], "Trabalhei com NodeJS e node js") == 2
    assert count(["API"], "Criou APIs e uma API") == 2
    assert count(["Integração"], "integracao continua") == 1
    assert count(["Go"], "Google e Golang") == 0  # não casa pedaço de palavra
    assert count(["C#"], "C# e C") == 1


def test_curated_synonyms_link_acronym_and_full_name() -> None:
    assert "Amazon Web Services" in variants("AWS")
    assert "AWS" in variants("Amazon Web Services")
    assert count(variants("K8s"), "Kubernetes em produção") == 1
    assert variants("Termo Sem Sinônimo") == ["Termo Sem Sinônimo"]


def test_terms_are_classified_present_evidenced_or_not() -> None:
    report = build_report(
        KEYWORDS,
        cv_text="Desenvolvedora Python. Criou APIs em Python com Amazon Web Services.",
        sources=[
            SourceText("i1", "Python, FastAPI, Node.js"),
            SourceText("i2", "Usou AWS Lambda"),
        ],
        description_complete=True,
    )
    by_term = {t["term"]: t for t in report["terms"]}
    assert by_term["Python"]["status"] == "present" and by_term["Python"]["mentions"] == 2
    assert by_term["AWS"]["status"] == "present"  # pelo nome por extenso
    assert by_term["Node.js"]["status"] == "evidenced"
    assert by_term["Node.js"]["source_resume_item_ids"] == ["i1"]
    assert by_term["Kafka"]["status"] == "not_evidenced"
    # pesos: presentes = Python 3 + AWS 2 + API 2 = 7 de 3+3+2+1+2 = 11 → 64%
    assert report["coverage"] == 64
    assert (report["present"], report["total"]) == (3, 5)
    assert report["overused"] == []


def test_more_than_two_mentions_is_reported() -> None:
    report = build_report(
        KEYWORDS[:1],
        cv_text="Python. Python. Python.",
        sources=[],
        description_complete=True,
    )
    assert report["overused"] == ["Python"] and report["coverage"] == 100


def test_partial_description_has_no_report() -> None:
    report = build_report(KEYWORDS, cv_text="Python", sources=[], description_complete=False)
    assert report["available"] is False and "incompleta" in report["reason"]
    assert report["coverage"] is None

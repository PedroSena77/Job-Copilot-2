"""Carta de apresentação ponta a ponta: geração verificada, revisão, texto final e exportação."""

import io
import json
import os
import re
from typing import Any

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import select

from app.models import AIRun, CoverLetter
from tests.test_integration_exports import CONTACT, _contact
from tests.test_integration_matches import Holder, _match, _setup, ai, client  # noqa: F401
from tests.test_integration_resumes import ScriptedProvider, _csrf, _db, _signup

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]


def _generate(client: TestClient, job_id: str) -> Any:
    return client.post(f"/api/v1/jobs/{job_id}/cover-letter", json={}, headers=_csrf(client))


def _sentences(letter: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for p in letter["paragraphs"] for s in p["sentences"]]


def _review(
    client: TestClient, letter_id: str, sid: str, action: str, text: str | None = None
) -> Any:
    body: dict[str, Any] = {"action": action}
    if text is not None:
        body["final_text"] = text
    return client.patch(
        f"/api/v1/cover-letters/{letter_id}/sentences/{sid}", json=body, headers=_csrf(client)
    )


def _short_ids(job_id: str) -> dict[str, str]:
    """Mapa cv-N → id real, na mesma ordem que a geração usa (itens verificados)."""
    with _db() as db:
        letter = db.scalars(select(CoverLetter).where(CoverLetter.job_id == job_id)).one()
        resume_id = letter.generated_content["resume_id"]
    from app.models import ResumeItem

    with _db() as db:
        items = db.scalars(
            select(ResumeItem)
            .where(ResumeItem.resume_id == resume_id, ResumeItem.user_verified)
            .order_by(ResumeItem.order_index, ResumeItem.created_at)
        ).all()
    return {f"cv-{n}": str(i.id) for n, i in enumerate(items, 1)}


def test_letter_is_generated_from_verified_facts(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    _contact(client)
    _match(client, job_id)
    resp = _generate(client, job_id)
    assert resp.status_code == 201, resp.text
    letter = resp.json()

    assert letter["status"] == "draft" and letter["ai_simulated"] is True
    sentences = _sentences(letter)
    facts = [s for s in sentences if s["kind"] == "fact"]
    assert facts and all(s["sources"] for s in facts)
    assert all(s["sources"] == [] for s in sentences if s["kind"] == "connective")
    assert any("Lumen Analytics" in s["text"] for s in facts)
    assert letter["text"].startswith(
        "Escrevo para me candidatar à vaga de Desenvolvedor(a) Python Pleno"
    )
    assert letter["word_count"] > 20 and letter["pending"] == len(sentences)

    prompt = ai.provider.prompts[-1]
    assert "Idioma: português do Brasil" in prompt
    assert CONTACT["full_name"] not in prompt and "98765-4321" not in prompt
    with _db() as db:
        assert db.scalars(select(AIRun).where(AIRun.purpose == "cover_letter")).one().status == "ok"


def test_verifier_and_letter_rules(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    _generate(client, job_id)
    ids = _short_ids(job_id)
    first = next(iter(ids))
    answer = {
        "paragraphs": [
            {
                "sentences": [
                    {"text": "Escrevo para me candidatar à vaga de Python.", "kind": "connective"},
                    {"text": "Sou apaixonado por tecnologia desde criança.", "kind": "connective"},
                    {"text": "Minha pretensão salarial é R$ 15.000.", "kind": "connective"},
                    {"text": "Em 2010 fundei uma startup.", "kind": "connective"},
                ]
            },
            {
                "sentences": [
                    {
                        "text": "Reduzi custos em 80%.",
                        "kind": "fact",
                        "source_resume_item_ids": [first],
                    },
                    {
                        "text": "Criei dashboards.",
                        "kind": "fact",
                        "source_resume_item_ids": ["cv-999"],
                    },
                    {"text": "Sem fonte nenhuma.", "kind": "fact", "source_resume_item_ids": []},
                ]
            },
        ],
        "needs_user_input": ["Você tem experiência com Kafka?"],
    }
    ai.provider = ScriptedProvider([json.dumps(answer)])
    letter = _generate(client, job_id).json()

    kept = {s["text"]: s for s in _sentences(letter)}
    assert kept["Escrevo para me candidatar à vaga de Python."]["flags"] == []  # cita a vaga
    assert [f["code"] for f in kept["Sou apaixonado por tecnologia desde criança."]["flags"]] == [
        "generic_claim"
    ]
    assert [f["code"] for f in kept["Reduzi custos em 80%."]["flags"]] == ["new_number"]
    reasons = {r["text"]: r["reason"] for r in letter["rejected"]}
    assert "salário" in reasons["Minha pretensão salarial é R$ 15.000."]
    assert "data diferente" in reasons["Em 2010 fundei uma startup."]
    assert (
        "sem fonte" in reasons["Criei dashboards."] and "sem fonte" in reasons["Sem fonte nenhuma."]
    )
    assert letter["questions"] == ["Você tem experiência com Kafka?"]
    assert letter["flagged_pending"] == 2


def test_review_final_text_and_exports(client: TestClient) -> None:
    _, job_id = _setup(client)
    letter = _generate(client, job_id).json()
    lid = letter["id"]
    sentences = _sentences(letter)
    h = _csrf(client)

    resp = client.put(f"/api/v1/cover-letters/{lid}/text", json={"text": "Oi"}, headers=h)
    assert resp.status_code == 400 and "Revise todas as frases" in resp.json()["detail"]
    assert (
        client.post(
            f"/api/v1/cover-letters/{lid}/exports", json={"format": "pdf"}, headers=h
        ).status_code
        == 409
    )

    bad = _review(client, lid, sentences[0]["id"], "edit", "Quero salário de R$ 20 mil.")
    assert bad.status_code == 400 and "salário" in bad.json()["detail"]
    edited = _review(
        client,
        lid,
        sentences[0]["id"],
        "edit",
        "Candidato-me à vaga de Desenvolvedor(a) Python Pleno.",
    )
    first = _sentences(edited.json())[0]
    assert first["review_status"] == "edited" and first["original_text"] == sentences[0]["text"]
    _review(client, lid, sentences[1]["id"], "reject")
    letter = client.post(f"/api/v1/cover-letters/{lid}/approve-clean", headers=h).json()
    assert letter["status"] == "approved" and letter["pending"] == 0
    assert letter["text"].startswith("Candidato-me à vaga")
    assert sentences[1]["text"] not in letter["text"]

    custom = letter["text"] + "\n\nLiderei a equipe de pagamentos."
    letter = client.put(
        f"/api/v1/cover-letters/{lid}/text", json={"text": custom}, headers=h
    ).json()
    assert letter["text_edited"] is True and letter["text"].endswith(
        "Liderei a equipe de pagamentos."
    )
    assert [f["code"] for f in letter["text_flags"]] == ["seniority_claim"]
    letter = client.put(f"/api/v1/cover-letters/{lid}/text", json={"text": None}, headers=h).json()
    assert letter["text_edited"] is False and "Liderei" not in letter["text"]

    resp = client.post(f"/api/v1/cover-letters/{lid}/exports", json={"format": "docx"}, headers=h)
    assert resp.status_code == 409 and "dados de contato" in resp.json()["detail"]
    _contact(client)
    docx = client.post(
        f"/api/v1/cover-letters/{lid}/exports", json={"format": "docx"}, headers=h
    ).json()
    assert docx["file_name"] == "Ana-Souza-Carta-Desenvolvedor-Python-Pleno.docx"
    assert docx["format_checks"] and all(c["ok"] for c in docx["format_checks"]), docx
    file = client.get(f"/api/v1/exports/{docx['id']}/download")
    assert "Ana-Souza-Carta-Desenvolvedor-Python-Pleno.docx" in file.headers["content-disposition"]
    paragraphs = [p.text for p in Document(io.BytesIO(file.content)).paragraphs]
    assert paragraphs[0] == "Ana Paula Souza"
    assert re.match(r"São Paulo, \d{1,2} de [a-zç]+ de 20\d\d$", paragraphs[2])
    assert paragraphs[3].startswith("Candidato-me à vaga") and paragraphs[-1] == "Ana Paula Souza"

    pdf = client.post(
        f"/api/v1/cover-letters/{lid}/exports", json={"format": "pdf"}, headers=h
    ).json()
    assert all(c["ok"] for c in pdf["format_checks"]), pdf
    body = client.get(f"/api/v1/exports/{pdf['id']}/download").content
    text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages)
    assert "Candidato-me à vaga" in text

    final = client.get(f"/api/v1/jobs/{job_id}/cover-letter").json()
    assert final["status"] == "exported" and [e["format"] for e in final["exports"]] == [
        "pdf",
        "docx",
    ]

    _signup(client, email="intrusa@example.com")
    assert client.get(f"/api/v1/jobs/{job_id}/cover-letter").status_code == 404
    assert client.get(f"/api/v1/exports/{docx['id']}/download").status_code == 404
    assert _review(client, lid, sentences[0]["id"], "approve").status_code == 404

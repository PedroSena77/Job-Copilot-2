"""Fase 7b ponta a ponta: contato do CV, relatório de ATS e exportação DOCX/PDF verificada."""

import io
import os
from typing import Any

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from tests.test_integration_matches import Holder, _setup, ai, client  # noqa: F401
from tests.test_integration_resumes import _csrf, _signup
from tests.test_integration_tailoring import _all_changes, _generate, _review

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]

CONTACT = {
    "full_name": "Ana Paula Souza",
    "email": "ana.souza@example.com",
    "phone": "(11) 98765-4321",
    "city": "São Paulo, SP",
    "linkedin_url": "https://www.linkedin.com/in/anasouza",
}


def _contact(client: TestClient, data: dict[str, Any] = CONTACT) -> Any:
    return client.put("/api/v1/profile/contact", json=data, headers=_csrf(client))


def _export(client: TestClient, tr_id: str, fmt: str) -> Any:
    return client.post(
        f"/api/v1/tailored-resumes/{tr_id}/exports", json={"format": fmt}, headers=_csrf(client)
    )


def _approve_all(client: TestClient, tr: dict[str, Any], reject: str | None = None) -> None:
    for c in _all_changes(tr):
        action = "reject" if c["generated_text"] == reject else "approve"
        _review(client, c["id"], action)


def test_contact_is_validated_and_never_sent_to_ai(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    assert client.get("/api/v1/profile/contact").json() is None
    bad = _contact(client, {**CONTACT, "linkedin_url": "linkedin.com/in/x"})
    assert bad.status_code == 422
    assert _contact(client, {**CONTACT, "phone": "abc"}).status_code == 422
    saved = _contact(client, {**CONTACT, "city": ""}).json()
    assert saved["full_name"] == "Ana Paula Souza" and saved["city"] is None

    _generate(client, job_id)
    prompt = ai.provider.prompts[-1]
    assert "Ana Paula Souza" not in prompt and "98765-4321" not in prompt

    data = client.get("/api/v1/me/export").json()
    assert data["cv_contacts"][0]["full_name"] == "Ana Paula Souza"


def test_ats_report_follows_the_review(client: TestClient) -> None:
    _, job_id = _setup(client)
    tr = _generate(client, job_id).json()
    ats = tr["ats"]
    assert ats["available"] is True and ats["ats_check_version"] == "v1"
    by_term = {t["term"]: t for t in ats["terms"]}
    assert by_term["PostgreSQL"]["status"] == "present"
    assert by_term["Kafka"]["status"] == "not_evidenced"
    before = ats["coverage"]
    assert isinstance(before, int) and 0 < before <= 100

    for c in _all_changes(tr):  # rejeita tudo que cita PostgreSQL
        if "PostgreSQL" in (c["generated_text"] or ""):
            tr = _review(client, c["id"], "reject").json()
    after = {t["term"]: t for t in tr["ats"]["terms"]}["PostgreSQL"]
    assert after["status"] == "evidenced"  # saiu do texto, mas o CV comprova: pode voltar
    assert after["sources"]
    assert tr["ats"]["coverage"] < before


def test_export_needs_full_review_and_contact(client: TestClient) -> None:
    _, job_id = _setup(client)
    tr = _generate(client, job_id).json()
    resp = _export(client, tr["id"], "pdf")
    assert resp.status_code == 409 and "Revise todas as frases" in resp.json()["detail"]
    _approve_all(client, tr)
    resp = _export(client, tr["id"], "pdf")
    assert resp.status_code == 409 and "dados de contato" in resp.json()["detail"]
    assert client.get(f"/api/v1/jobs/{job_id}/tailored-resume").json()["contact_ready"] is False


def test_docx_and_pdf_follow_ats_rules(client: TestClient) -> None:
    _, job_id = _setup(client)
    _contact(client)
    tr = _generate(client, job_id).json()
    rejected = "Reduziu em 30% o tempo de processamento de lotes."
    _approve_all(client, tr, reject=rejected)

    docx = _export(client, tr["id"], "docx")
    assert docx.status_code == 201, docx.text
    meta = docx.json()
    assert meta["file_name"] == "Ana-Souza-Desenvolvedor-Python-Pleno.docx"
    assert meta["format_checks"] and all(c["ok"] for c in meta["format_checks"]), meta

    file = client.get(f"/api/v1/exports/{meta['id']}/download")
    assert file.status_code == 200
    assert "Ana-Souza-Desenvolvedor-Python-Pleno.docx" in file.headers["content-disposition"]
    doc = Document(io.BytesIO(file.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert doc.tables == [] and doc.paragraphs[0].text == "Ana Paula Souza"
    assert "ana.souza@example.com" in doc.paragraphs[1].text
    headings = [
        p.text for p in doc.paragraphs if p.style is not None and p.style.name == "Heading 1"
    ]
    assert headings[:2] == ["Resumo", "Experiência"] and "Formação" in headings
    assert "Desenvolvedora Back-end — Lumen Analytics" in text
    assert "03/2021 \u2013 Atual" in text  # travessão entre as datas
    assert "Desenvolveu a API de conciliação em FastAPI e PostgreSQL." in text
    assert rejected not in text  # só o que foi aprovado
    assert "Bacharelado em Sistemas de Informação" in text  # formação vem do CV base

    pdf = _export(client, tr["id"], "pdf").json()
    assert pdf["file_name"].endswith(".pdf") and all(c["ok"] for c in pdf["format_checks"]), pdf
    body = client.get(f"/api/v1/exports/{pdf['id']}/download").content
    pdf_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages)
    assert "Ana Paula Souza" in pdf_text and "Experiência" in pdf_text
    assert "conciliação" in pdf_text  # acentos preservados, texto selecionável

    final = client.get(f"/api/v1/jobs/{job_id}/tailored-resume").json()
    assert final["status"] == "exported"
    assert [e["format"] for e in final["exports"]] == ["pdf", "docx"]
    assert set(final["ats"]["format_checks"]) == {"docx", "pdf"}

    _signup(client, email="intrusa@example.com")
    assert client.get(f"/api/v1/exports/{meta['id']}/download").status_code == 404

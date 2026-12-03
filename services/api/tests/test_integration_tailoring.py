"""CV direcionado ponta a ponta: geração verificada, revisão, perguntas e rastreabilidade."""

import json
import os
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import AIRun, TailoredResume
from tests.test_integration_matches import Holder, _match, _setup, ai, client  # noqa: F401
from tests.test_integration_resumes import ScriptedProvider, _csrf, _db, _signup

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="DATABASE_URL não definido"),
]


LUMEN_BULLET = "Desenvolveu a API de conciliação em FastAPI e PostgreSQL."


def _generate(client: TestClient, job_id: str) -> Any:
    return client.post(f"/api/v1/jobs/{job_id}/tailored-resume", json={}, headers=_csrf(client))


def _review(client: TestClient, change_id: str, action: str, text: str | None = None) -> Any:
    body: dict[str, Any] = {"action": action}
    if text is not None:
        body["final_text"] = text
    return client.patch(f"/api/v1/tailored-changes/{change_id}", json=body, headers=_csrf(client))


def _all_changes(tr: dict[str, Any]) -> list[dict[str, Any]]:
    out = [tr["headline"]] if tr["headline"] else []
    out += tr["summary"] + tr["skills"]
    for block in tr["experiences"] + tr["projects"]:
        out += block["changes"]
    return out


def _short_ids(job_id: str) -> dict[str, str]:
    """Mapa cv-N → id real do item, gravado na última geração."""
    with _db() as db:
        tr = db.scalars(select(TailoredResume).where(TailoredResume.job_id == job_id)).one()
        return dict(tr.generated_content["source_map"])


def _items(client: TestClient, resume_id: str) -> list[dict[str, Any]]:
    return list(client.get(f"/api/v1/resumes/{resume_id}").json()["items"])


def test_generation_keeps_facts_and_starts_pending(client: TestClient, ai: Holder) -> None:
    resume_id, job_id = _setup(client)
    _match(client, job_id)
    before = _items(client, resume_id)
    resp = _generate(client, job_id)
    assert resp.status_code == 201, resp.text
    tr = resp.json()

    assert tr["status"] == "draft" and tr["ai_simulated"] is True and tr["stale"] is False
    assert tr["headline"]["generated_text"].startswith("Desenvolvedora Back-end")
    lumen = tr["experiences"][0]
    assert lumen["title"] == "Desenvolvedora Back-end"
    assert lumen["subtitle"] == "Lumen Analytics · 03/2021 - atual"  # copiado do item, não gerado
    bullets = [c["generated_text"] for c in lumen["changes"]]
    assert bullets[0] == LUMEN_BULLET
    changes = _all_changes(tr)
    assert changes and all(c["review_status"] == "pending" for c in changes)
    assert all(c["sources"] for c in changes)
    assert tr["counts"]["pending"] == len(changes)
    assert any(k["term"] == "PostgreSQL" for k in tr["keywords_used"])

    assert _items(client, resume_id) == before  # o CV base não muda
    prompt = ai.provider.prompts[-1]
    assert "<match_analysis>" in prompt and "ana.souza@example.com" not in prompt
    with _db() as db:
        run = db.scalars(select(AIRun).where(AIRun.purpose == "tailor_resume")).one()
        assert run.status == "ok"
    assert client.get(f"/api/v1/jobs/{job_id}/tailored-resume").json()["id"] == tr["id"]


def test_verifier_rejects_and_flags_bad_sentences(client: TestClient, ai: Holder) -> None:
    resume_id, job_id = _setup(client)
    _generate(client, job_id)
    ids = {v: k for k, v in _short_ids(job_id).items()}
    items = _items(client, resume_id)
    lumen = next(i for i in items if i["company"] == "Lumen Analytics")
    intern = next(i for i in items if i["company"] == "Estúdio Ponto")
    skills = next(i for i in items if i["type"] == "skill")
    L, Ip, S = ids[lumen["id"]], ids[intern["id"]], ids[skills["id"]]

    answer = {
        "headline": {"text": "Desenvolvedora Back-end Sênior", "source_resume_item_ids": [L]},
        "summary": [
            {"text": "Desenvolvedora com 10 anos de experiência.", "source_resume_item_ids": [L]}
        ],
        "selected_experiences": [
            {
                "source_resume_item_id": L,
                "bullets": [
                    {
                        "change_type": "keep",
                        "generated_text": LUMEN_BULLET,
                        "source_resume_item_ids": [L],
                        "confidence": "high",
                    },
                    {  # disse "keep" mas mudou o texto e inventou ferramenta
                        "change_type": "keep",
                        "generated_text": "Desenvolveu a API de conciliação com Kubernetes.",
                        "source_resume_item_ids": [L],
                        "confidence": "high",
                    },
                    {  # fonte inventada
                        "generated_text": "Criou dashboards em Power BI.",
                        "source_resume_item_ids": ["cv-999"],
                    },
                    {  # data diferente
                        "generated_text": "Desde 2015 desenvolve APIs em FastAPI.",
                        "source_resume_item_ids": [L],
                    },
                    {  # frase do estágio colocada na experiência errada
                        "generated_text": "Integração de filas RabbitMQ para notificações.",
                        "source_resume_item_ids": [Ip],
                    },
                ],
            }
        ],
        "skills": [
            {"text": "Python", "source_resume_item_ids": [S]},
            {"text": "Kafka", "source_resume_item_ids": [S]},
        ],
        "needs_user_input": [
            {"question": "Você já usou Kafka?", "related_requirement": "Kafka"},
            {"question": "Tem certificação AWS?", "related_requirement": "AWS"},
        ],
        "changes_summary": ["Teste"],
    }
    ai.provider = ScriptedProvider([json.dumps(answer)])
    tr = _generate(client, job_id).json()

    assert tr["headline"]["flags"][0]["code"] == "seniority_claim"
    assert tr["headline"]["confidence"] == "low"
    assert tr["summary"][0]["flags"][0]["code"] == "new_number"
    exp = tr["experiences"][0]["changes"]
    assert len(exp) == 2
    assert exp[0]["flags"] == [] and exp[0]["change_type"] == "keep"
    assert exp[1]["change_type"] == "rewrite"
    assert {f["code"] for f in exp[1]["flags"]} == {"undeclared_tool"}
    kafka = next(s for s in tr["skills"] if s["generated_text"] == "Kafka")
    assert {f["code"] for f in kafka["flags"]} >= {"undeclared_tool", "unsupported_keyword"}
    reasons = {r["text"]: r["reason"] for r in tr["rejected"]}
    assert "sem fonte válida" in reasons["Criou dashboards em Power BI."]
    assert "data diferente" in reasons["Desde 2015 desenvolve APIs em FastAPI."]
    assert "não pertence" in reasons["Integração de filas RabbitMQ para notificações."]
    assert [s["label"] for s in tr["omitted"]] == ["Estagiária de Desenvolvimento · Estúdio Ponto"]
    assert [q["status"] for q in tr["questions"]] == ["open", "open"]
    assert tr["counts"]["flagged_pending"] == 4


def test_review_approve_edit_reject_and_questions(client: TestClient, ai: Holder) -> None:
    _, job_id = _setup(client)
    tr = _generate(client, job_id).json()
    changes = _all_changes(tr)
    first, second, third = changes[0], changes[1], changes[2]

    tr = _review(client, first["id"], "approve").json()
    assert tr["status"] == "in_review" and tr["counts"]["approved"] == 1

    edited = _review(client, second["id"], "edit", "Liderou a criação de APIs em FastAPI.")
    assert edited.status_code == 200
    change = next(c for c in _all_changes(edited.json()) if c["id"] == second["id"])
    assert change["review_status"] == "edited"
    assert change["final_text"] == "Liderou a criação de APIs em FastAPI."
    assert "seniority_claim" in [f["code"] for f in change["flags"]]

    bad = _review(client, third["id"], "edit", "Em 2010 criou APIs.")
    assert bad.status_code == 400 and "data ou empresa" in bad.json()["detail"]
    assert _review(client, third["id"], "edit", "  ").status_code == 400
    _review(client, third["id"], "reject")

    tr = client.post(
        f"/api/v1/tailored-resumes/{tr['id']}/approve-clean", headers=_csrf(client)
    ).json()
    assert tr["counts"]["pending"] == tr["counts"]["flagged_pending"]
    for c in _all_changes(tr):
        if c["review_status"] == "pending":
            _review(client, c["id"], "approve")
    final = client.get(f"/api/v1/jobs/{job_id}/tailored-resume").json()
    assert final["counts"]["pending"] == 0 and final["status"] == "approved"


def test_answers_become_verified_items_of_the_base_resume(client: TestClient, ai: Holder) -> None:
    resume_id, job_id = _setup(client)
    _generate(client, job_id)
    S = next(k for k, v in _short_ids(job_id).items() if v)  # qualquer fonte válida
    answer = {
        "skills": [{"text": "Python", "source_resume_item_ids": [S]}],
        "needs_user_input": [
            {"question": "Você já usou Kafka?", "related_requirement": "Kafka"},
            {"question": "Tem certificação AWS?", "related_requirement": "AWS"},
        ],
    }
    ai.provider = ScriptedProvider([json.dumps(answer)])
    tr = _generate(client, job_id).json()
    h = _csrf(client)
    url = f"/api/v1/tailored-resumes/{tr['id']}/questions"

    assert client.post(f"{url}/q1", json={"answer": "Kafka"}, headers=h).status_code == 400
    tr = client.post(
        f"{url}/q1", json={"answer": "Kafka, RabbitMQ", "kind": "skill"}, headers=h
    ).json()
    q1 = tr["questions"][0]
    assert q1["status"] == "answered" and q1["item_id"]
    assert tr["stale"] is True  # há informação nova: vale gerar de novo
    new_item = next(i for i in _items(client, resume_id) if i["id"] == q1["item_id"])
    assert new_item["origin"] == "user" and new_item["user_verified"] is True
    assert new_item["skills"] == ["Kafka", "RabbitMQ"]

    tr = client.post(f"{url}/q2", json={"dismiss": True}, headers=h).json()
    assert tr["questions"][1]["status"] == "dismissed" and tr["counts"]["open_questions"] == 0
    assert client.post(f"{url}/q9", json={"dismiss": True}, headers=h).status_code == 400

    # a resposta entra na próxima geração (agora Kafka tem evidência)
    ai.provider = Holder().provider
    regenerated = _generate(client, job_id).json()
    assert any(s["generated_text"] == "Kafka" and not s["flags"] for s in regenerated["skills"])


def test_sources_cannot_be_deleted_while_the_cv_exists(client: TestClient) -> None:
    _, job_id = _setup(client)
    tr = _generate(client, job_id).json()
    cited = tr["experiences"][0]["changes"][0]["sources"][0]["id"]
    h = _csrf(client)
    resp = client.delete(f"/api/v1/resume-items/{cited}", headers=h)
    assert resp.status_code == 409 and "CV direcionado" in resp.json()["detail"]
    assert client.delete(f"/api/v1/tailored-resumes/{tr['id']}", headers=h).status_code == 200
    assert client.delete(f"/api/v1/resume-items/{cited}", headers=h).status_code == 200


def test_generation_needs_confirmed_items_and_is_private(client: TestClient) -> None:
    _, job_id = _setup(client, confirm=False)
    resp = _generate(client, job_id)
    assert resp.status_code == 400 and "Confirme os itens" in resp.json()["detail"]
    resume_id = client.get("/api/v1/resumes").json()[0]["id"]
    client.post(f"/api/v1/resumes/{resume_id}/confirm", headers=_csrf(client))
    tr = _generate(client, job_id).json()
    change_id = _all_changes(tr)[0]["id"]

    _signup(client, email="intrusa@example.com")
    assert client.get(f"/api/v1/jobs/{job_id}/tailored-resume").status_code == 404
    assert _review(client, change_id, "approve").status_code == 404
    assert (
        client.post(
            f"/api/v1/tailored-resumes/{tr['id']}/approve-clean", headers=_csrf(client)
        ).status_code
        == 404
    )

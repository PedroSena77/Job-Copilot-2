"""IA simulada para o CV direcionado: reordena e reaproveita o texto do próprio CV.

Não reescreve de verdade (isso é trabalho da IA real); prioriza o que bate com a vaga,
monta título e competências a partir das fontes e pergunta sobre termos sem evidência.
"""

import json
import re
import unicodedata
from typing import Any


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn"
    )


def _has(term: str, text: str) -> bool:
    return (
        re.search(rf"(?<![\w.#+/-]){re.escape(_fold(term))}(?![\w#+/-])", _fold(text)) is not None
    )


def _block(prompt: str, tag: str) -> Any:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", prompt, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except ValueError:
        return None


def tailor(prompt: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = _block(prompt, "resume_items") or []
    keywords: list[dict[str, Any]] = _block(prompt, "ats_keywords") or []
    job: dict[str, Any] = _block(prompt, "job") or {}
    evidenced = [k["term"] for k in keywords if k.get("status") == "evidenced"]
    missing = [
        k for k in keywords if k.get("status") == "not_evidenced" and k.get("importance") == "high"
    ]

    def relevance(text: str) -> int:
        return sum(_has(term, text) for term in evidenced)

    experiences = [i for i in items if i.get("type") == "experience"]
    skill_items = [i for i in items if i.get("type") == "skill"]
    summary_items = [i for i in items if i.get("type") == "summary"]
    project_items = [i for i in items if i.get("type") == "project"]

    selected = []
    for exp in experiences:
        bullets = list(exp.get("bullets") or [])
        ranked = sorted(bullets, key=lambda b: -relevance(b))
        selected.append(
            {
                "source_resume_item_id": exp["id"],
                "bullets": [
                    {
                        "change_type": "reorder" if ranked.index(b) != bullets.index(b) else "keep",
                        "original_text": None,
                        "generated_text": b,
                        "source_resume_item_ids": [exp["id"]],
                        "confidence": "high",
                    }
                    for b in ranked
                ],
            }
        )

    headline = None
    if experiences:
        latest = experiences[0]
        top = [t for t in evidenced if _has(t, json.dumps(latest, ensure_ascii=False))][:3]
        text = latest.get("role") or "Profissional"
        if top:
            text = f"{text} | {', '.join(top)}"
        headline = {"text": text, "source_resume_item_ids": [latest["id"]]}

    summary = [
        {"text": s["description"], "source_resume_item_ids": [s["id"]]}
        for s in summary_items
        if s.get("description")
    ]

    skills: list[dict[str, Any]] = []
    for item in skill_items + experiences + project_items:
        for skill in item.get("skills") or []:
            if not any(_fold(s["text"]) == _fold(skill) for s in skills):
                skills.append({"text": skill, "source_resume_item_ids": [item["id"]]})
    skills.sort(key=lambda s: -relevance(s["text"]))

    projects = [
        {
            "source_resume_item_id": p["id"],
            "bullets": [
                {"generated_text": b, "source_resume_item_ids": [p["id"]], "confidence": "high"}
                for b in (p.get("bullets") or [p.get("description")])
                if b
            ],
        }
        for p in project_items
    ]

    return {
        "headline": headline,
        "summary": summary,
        "selected_experiences": selected,
        "omitted_experience_ids": [],
        "skills": skills,
        "projects": projects,
        "needs_user_input": [
            {
                "question": f"Você já usou {k['term']} (pedido na vaga)? "
                "Se sim, conte onde e como.",
                "related_requirement": k["term"],
            }
            for k in missing[:5]
        ],
        "keywords_used": [
            {
                "text": term,
                "source_resume_item_ids": [
                    i["id"] for i in items if _has(term, json.dumps(i, ensure_ascii=False))
                ][:2],
            }
            for term in evidenced
        ],
        "changes_summary": [
            "Experiências e competências reordenadas para destacar o que a vaga pede"
            + (f" ({job.get('title')})." if job.get("title") else "."),
            "Texto mantido como no seu currículo (IA simulada não reescreve).",
        ],
    }

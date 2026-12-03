"""IA simulada para a carta: monta frases a partir do próprio CV (sem reescrever de verdade)."""

import json
import re
from typing import Any


def _block(prompt: str, tag: str) -> Any:
    match = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", prompt, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except ValueError:
        return match.group(1)


def _lower_first(text: str) -> str:
    text = text.strip().rstrip(".")
    return text[:1].lower() + text[1:] if text else text


def cover_letter(prompt: str) -> dict[str, Any]:
    job: dict[str, Any] = _block(prompt, "job") or {}
    items: list[dict[str, Any]] = _block(prompt, "resume_items") or []
    analysis: list[dict[str, Any]] = _block(prompt, "match_analysis") or []
    by_id = {i["id"]: i for i in items}

    title = job.get("title") or "esta vaga"
    company = job.get("company")
    opening = f"Escrevo para me candidatar à vaga de {title}" + (
        f" na {company}." if company else "."
    )
    responsibilities = job.get("responsibilities") or []
    interest = (
        f"Me interessa especialmente a responsabilidade de {_lower_first(responsibilities[0])}."
        if responsibilities
        else "Me interessa a oportunidade de contribuir com o time."
    )

    facts: list[dict[str, Any]] = []
    used: set[str] = set()
    for a in analysis:
        if a.get("status") != "evidenced" or a.get("priority") != "mandatory":
            continue
        for sid in a.get("source_resume_item_ids") or []:
            item = by_id.get(sid)
            if item is None or sid in used or item.get("type") != "experience":
                continue
            bullets = item.get("bullets") or []
            if not bullets:
                continue
            used.add(sid)
            where = " na " + item["company"] if item.get("company") else ""
            facts.append(
                {
                    "text": f"Como {item.get('role', 'profissional')}{where}, "
                    f"{_lower_first(bullets[0])}.",
                    "kind": "fact",
                    "source_resume_item_ids": [sid],
                }
            )
            break
        if len(facts) == 2:
            break

    skills = next((i for i in items if i.get("type") == "skill" and i.get("skills")), None)
    if skills:
        listed = skills["skills"][:4]
        joined = ", ".join(listed[:-1]) + (f" e {listed[-1]}" if len(listed) > 1 else listed[0])
        facts.append(
            {
                "text": f"No dia a dia, trabalho com {joined}.",
                "kind": "fact",
                "source_resume_item_ids": [skills["id"]],
            }
        )

    return {
        "paragraphs": [
            {
                "sentences": [
                    {"text": opening, "kind": "connective"},
                    {"text": interest, "kind": "connective"},
                ]
            },
            {"sentences": facts},
            {
                "sentences": [
                    {
                        "text": "Fico à disposição para conversar sobre como posso contribuir com o time.",
                        "kind": "connective",
                    }
                ]
            },
        ],
        "needs_user_input": [],
    }

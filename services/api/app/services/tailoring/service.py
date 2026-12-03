"""Gera o CV direcionado, verifica cada frase e cuida da revisão (docs/ai-rules.md)."""

import copy
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider
from app.ai.runner import run_structured
from app.ai.schemas.tailor import TailorResumeOutput
from app.core.logging import get_logger
from app.models import (
    Job,
    MatchRequirementAssessment,
    Resume,
    ResumeItem,
    TailoredChangeSource,
    TailoredResume,
    TailoredResumeChange,
    User,
)
from app.models.enums import (
    AIPurpose,
    ExtractionStatus,
    ResumeItemOrigin,
    ReviewStatus,
    TailoredResumeStatus,
)
from app.services.export.service import refresh_ats
from app.services.jobs import requirements_of
from app.services.matching.service import (
    _item_payload,
    _job_context,
    latest_match,
    verified_items,
)
from app.services.tailoring.validator import Context, Verdict, check, item_text, term_in

log = get_logger(__name__)

QUESTION_KINDS = {"skill", "project", "certification", "language"}


class TailoringError(Exception):
    """Mensagem pronta para a pessoa."""


# --- Palavras-chave da vaga x CV ---


def keyword_status(job: Job, items: list[ResumeItem]) -> list[dict[str, Any]]:
    """evidenced = o termo (ou variante) aparece em algum item verificado; senão not_evidenced."""
    corpus = "\n".join(item_text(i) for i in items)
    out = []
    for k in job.ats_keywords or []:
        if k.get("category") == "job_title":
            continue
        terms = [k.get("term", ""), *(k.get("variants") or [])]
        status = "evidenced" if any(t and term_in(t, corpus) for t in terms) else "not_evidenced"
        out.append(
            {"term": k.get("term"), "importance": k.get("importance", "medium"), "status": status}
        )
    return out


# --- Geração ---


def generate(
    db: Session, *, user: User, job: Job, resume: Resume, provider: LLMProvider
) -> TailoredResume:
    if job.extraction_status != ExtractionStatus.READY.value:
        raise TailoringError("A vaga ainda não foi lida. Espere a leitura terminar.")
    items = verified_items(db, resume)
    if not items:
        raise TailoringError(
            "Confirme os itens do seu currículo antes: só itens confirmados viram texto no CV."
        )

    short = {f"cv-{n}": it for n, it in enumerate(items, 1)}
    keywords = keyword_status(job, items)
    match = latest_match(db, user, job)
    assessments: list[dict[str, Any]] = []
    if match is not None and match.resume_id == resume.id:
        reqs = {r.id: r for r in requirements_of(db, job)}
        for a in db.scalars(
            select(MatchRequirementAssessment).where(
                MatchRequirementAssessment.match_id == match.id
            )
        ):
            req = reqs.get(a.job_requirement_id)
            if req is not None:
                assessments.append(
                    {"requirement": req.requirement, "priority": req.priority, "status": a.status}
                )

    structured_job = _job_context(job) | {
        "requirements": [
            {"requirement": r.requirement, "priority": r.priority, "category": r.category}
            for r in requirements_of(db, job)
        ]
    }
    result = run_structured(
        db,
        user=user,
        purpose=AIPurpose.TAILOR_RESUME,
        prompt_name="tailor-resume",
        variables={
            "STRUCTURED_JOB": json.dumps(structured_job, ensure_ascii=False, indent=1),
            "VERIFIED_RESUME_ITEMS_WITH_IDS": json.dumps(
                [_item_payload(sid, it) for sid, it in short.items()], ensure_ascii=False, indent=1
            ),
            "MATCH_ASSESSMENTS": json.dumps(assessments, ensure_ascii=False, indent=1),
            "ATS_KEYWORDS_WITH_EVIDENCE_STATUS": json.dumps(keywords, ensure_ascii=False, indent=1),
        },
        schema=TailorResumeOutput,
        provider=provider,
        entity=("job", job.id),
        max_tokens=6000,
    )
    out: TailorResumeOutput = result.output

    def ids(values: list[str]) -> list[str]:
        return [str(short[v].id) for v in values if v in short]

    ctx = Context(
        items={str(i.id): i for i in items},
        unsupported_keywords=[k["term"] for k in keywords if k["status"] == "not_evidenced"],
    )

    # Um CV direcionado por vaga x currículo: o novo substitui o anterior.
    db.execute(
        delete(TailoredResume).where(
            TailoredResume.user_id == user.id,
            TailoredResume.job_id == job.id,
            TailoredResume.base_resume_id == resume.id,
        )
    )
    tr = TailoredResume(
        id=uuid.uuid4(),
        user_id=user.id,
        base_resume_id=resume.id,
        job_id=job.id,
        match_id=match.id if match is not None and match.resume_id == resume.id else None,
        ai_run_id=result.run_id,
        generated_content={},
        prompt_version=result.prompt_version,
        status=TailoredResumeStatus.DRAFT.value,
    )
    db.add(tr)
    db.flush()

    rejected: list[dict[str, Any]] = []
    order = 0

    def add(
        section: str,
        text: str,
        source_ids: list[str],
        *,
        change_type: str = "rewrite",
        original: str | None = None,
        confidence: str = "medium",
        parent: str | None = None,
    ) -> str | None:
        nonlocal order
        verdict = check(text, source_ids, ctx)
        if verdict.ok and parent is not None and parent not in source_ids:
            verdict = Verdict(False, reason="wrong_parent")
        if not verdict.ok:
            rejected.append({"section": section, "text": text, "reason": verdict.reason})
            return None
        change = TailoredResumeChange(
            id=uuid.uuid4(),
            tailored_resume_id=tr.id,
            section=section,
            change_type=change_type,
            order_index=order,
            original_text=original,
            generated_text=text.strip(),
            confidence=verdict.confidence_cap or confidence,
            validation_flags=verdict.flags,
            ai_generated=True,
            review_status=ReviewStatus.PENDING.value,
        )
        order += 1
        db.add(change)
        db.flush()
        for sid in dict.fromkeys(source_ids):
            if sid in ctx.items:
                db.add(TailoredChangeSource(change_id=change.id, resume_item_id=uuid.UUID(sid)))
        return str(change.id)

    headline_id = None
    if out.headline is not None:
        headline_id = add("headline", out.headline.text, ids(out.headline.source_resume_item_ids))

    summary_ids = []
    for s in out.summary[:4]:
        src = ids(s.source_resume_item_ids)
        originals = [ctx.items[x].description for x in src if ctx.items[x].description]
        same = any(o and o.strip() == s.text.strip() for o in originals)
        cid = add(
            "summary",
            s.text,
            src,
            change_type="keep" if same else "rewrite",
            original=originals[0] if originals and not same else None,
        )
        if cid:
            summary_ids.append(cid)

    def blocks(entries: list[Any], section: str, kind: str) -> list[dict[str, Any]]:
        out_blocks = []
        seen: set[str] = set()
        for entry in entries:
            parent = short.get(entry.source_resume_item_id)
            if parent is None or parent.type != kind or str(parent.id) in seen:
                continue
            seen.add(str(parent.id))
            source_bullets = [str(b.get("text", "")).strip() for b in parent.bullets or []]
            change_ids = []
            for b in entry.bullets:
                text = b.generated_text.strip()
                change_type = getattr(b, "change_type", "rewrite")
                original = getattr(b, "original_text", None)
                if change_type in {"keep", "reorder"} and text not in source_bullets:
                    change_type = "rewrite"  # disse que manteve, mas mudou o texto
                if original is not None and original.strip() not in source_bullets:
                    original = None  # "original" precisa ser cópia literal da fonte
                cid = add(
                    section,
                    text,
                    ids(b.source_resume_item_ids),
                    change_type=change_type,
                    original=original,
                    confidence=b.confidence,
                    parent=str(parent.id),
                )
                if cid:
                    change_ids.append(cid)
            out_blocks.append({"resume_item_id": str(parent.id), "change_ids": change_ids})
        return out_blocks

    experiences = blocks(out.selected_experiences, "experience", "experience")
    projects = blocks(out.projects, "projects", "project")
    skills_ids = [
        cid
        for s in out.skills[:40]
        if (cid := add("skills", s.text, ids(s.source_resume_item_ids), change_type="keep"))
    ]

    chosen = {b["resume_item_id"] for b in experiences}
    omitted = [str(i.id) for i in items if i.type == "experience" and str(i.id) not in chosen]

    tr.generated_content = {
        "headline_id": headline_id,
        "summary_ids": summary_ids,
        "experiences": experiences,
        "skills_ids": skills_ids,
        "projects": projects,
        "omitted_experience_ids": omitted,
        "questions": [
            {
                "id": f"q{n}",
                "question": q.question,
                "related_requirement": q.related_requirement,
                "status": "open",
                "item_id": None,
            }
            for n, q in enumerate(out.needs_user_input[:10], 1)
        ],
        "keywords_used": [
            {"term": k.text, "source_resume_item_ids": ids(k.source_resume_item_ids)}
            for k in out.keywords_used
            if ids(k.source_resume_item_ids)
        ],
        "changes_summary": out.changes_summary[:10],
        "rejected": rejected,
        "ats_terms": keywords,
        "source_map": {sid: str(it.id) for sid, it in short.items()},
    }
    db.flush()
    refresh_ats(db, tr)
    log.info(
        "tailored_resume_generated",
        job_id=str(job.id),
        changes=order,
        rejected=len(rejected),
    )
    return tr


# --- Revisão ---


def changes_of(db: Session, tr: TailoredResume) -> list[TailoredResumeChange]:
    return list(
        db.scalars(
            select(TailoredResumeChange)
            .where(TailoredResumeChange.tailored_resume_id == tr.id)
            .order_by(TailoredResumeChange.order_index)
        )
    )


def sources_of(db: Session, change_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    out: dict[uuid.UUID, list[uuid.UUID]] = {}
    for s in db.scalars(
        select(TailoredChangeSource).where(TailoredChangeSource.change_id.in_(change_ids))
    ):
        out.setdefault(s.change_id, []).append(s.resume_item_id)
    return out


def refresh_status(db: Session, tr: TailoredResume) -> None:
    changes = changes_of(db, tr)
    open_questions = [q for q in tr.generated_content.get("questions", []) if q["status"] == "open"]
    pending = [c for c in changes if c.review_status == ReviewStatus.PENDING.value]
    if not pending and not open_questions:
        tr.status = TailoredResumeStatus.APPROVED.value
    elif len(pending) < len(changes) or len(open_questions) < len(
        tr.generated_content.get("questions", [])
    ):
        tr.status = TailoredResumeStatus.IN_REVIEW.value
    else:
        tr.status = TailoredResumeStatus.DRAFT.value
    db.flush()
    refresh_ats(db, tr)  # o relatório de ATS acompanha cada aprovação ou edição


def review_change(
    db: Session,
    tr: TailoredResume,
    change: TailoredResumeChange,
    *,
    action: str,
    final_text: str | None = None,
) -> TailoredResumeChange:
    now = datetime.now(UTC)
    if action == "approve":
        change.review_status = ReviewStatus.APPROVED.value
        change.final_text = change.generated_text
    elif action == "reject":
        change.review_status = ReviewStatus.REJECTED.value
        change.final_text = None
    elif action == "edit":
        text = (final_text or "").strip()
        if not text:
            raise TailoringError("Escreva o texto ou rejeite a alteração.")
        items = {
            str(i.id): i
            for i in db.scalars(
                select(ResumeItem).where(
                    ResumeItem.id.in_(sources_of(db, [change.id]).get(change.id, []))
                )
            )
        }
        verdict = check(text, list(items), Context(items=items))
        if not verdict.ok:
            raise TailoringError(
                "Esse texto traz data ou empresa diferente da fonte. Ajuste antes de salvar."
            )
        change.final_text = text
        change.validation_flags = verdict.flags
        change.review_status = ReviewStatus.EDITED.value
    else:
        raise TailoringError("Ação inválida.")
    change.reviewed_at = now
    db.flush()
    refresh_status(db, tr)
    return change


def approve_clean(db: Session, tr: TailoredResume) -> int:
    """Aprova de uma vez o que está pendente e não tem alerta. Devolve quantas."""
    count = 0
    for c in changes_of(db, tr):
        if c.review_status == ReviewStatus.PENDING.value and not c.validation_flags:
            c.review_status = ReviewStatus.APPROVED.value
            c.final_text = c.generated_text
            c.reviewed_at = datetime.now(UTC)
            count += 1
    db.flush()
    refresh_status(db, tr)
    return count


def answer_question(
    db: Session,
    tr: TailoredResume,
    question_id: str,
    *,
    answer: str | None,
    kind: str | None,
    dismiss: bool,
) -> ResumeItem | None:
    """Resposta vira item novo do CV base (origem: você, já confirmado).
    "Não tenho" fecha a pergunta."""
    content = copy.deepcopy(tr.generated_content)
    question = next((q for q in content.get("questions", []) if q["id"] == question_id), None)
    if question is None:
        raise TailoringError("Pergunta não encontrada.")
    item = None
    if dismiss:
        question["status"] = "dismissed"
    else:
        text = (answer or "").strip()
        if len(text) < 2 or kind not in QUESTION_KINDS:
            raise TailoringError("Escreva a resposta e escolha o tipo de informação.")
        last = db.scalar(
            select(ResumeItem.order_index)
            .where(ResumeItem.resume_id == tr.base_resume_id)
            .order_by(ResumeItem.order_index.desc())
            .limit(1)
        )
        item = ResumeItem(
            id=uuid.uuid4(),
            resume_id=tr.base_resume_id,
            type=kind,
            origin=ResumeItemOrigin.USER.value,
            order_index=(last or 0) + 1,
            user_verified=True,
            bullets=[],
            skills=[s.strip() for s in text.split(",") if s.strip()] if kind == "skill" else [],
            measurable_results=[],
            role=None if kind == "skill" else text[:300],
            description=text if kind == "project" else None,
        )
        db.add(item)
        question["status"] = "answered"
        question["item_id"] = str(item.id)
    tr.generated_content = content
    db.flush()
    refresh_status(db, tr)
    return item


def latest_tailored(db: Session, user: User, job: Job) -> TailoredResume | None:
    return db.scalar(
        select(TailoredResume)
        .where(TailoredResume.user_id == user.id, TailoredResume.job_id == job.id)
        .order_by(TailoredResume.created_at.desc())
        .limit(1)
    )

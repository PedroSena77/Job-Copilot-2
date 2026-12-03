"""Relatório de ATS do CV direcionado e exportação em DOCX/PDF."""

import copy
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.storage import FileStore, user_prefix
from app.models import (
    CVContact,
    Export,
    Job,
    ResumeItem,
    TailoredResume,
    TailoredResumeChange,
    User,
)
from app.models.enums import ReviewStatus, TailoredResumeStatus
from app.services.ats.ats_check import SourceText, build_report
from app.services.export import cv_document, format_checks, writers
from app.services.tailoring.validator import item_text

log = get_logger(__name__)

MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class ExportError(Exception):
    """Mensagem pronta para a pessoa."""


def _items(db: Session, tr: TailoredResume) -> list[ResumeItem]:
    return list(
        db.scalars(
            select(ResumeItem)
            .where(ResumeItem.resume_id == tr.base_resume_id)
            .order_by(ResumeItem.order_index, ResumeItem.created_at)
        )
    )


def _changes(db: Session, tr: TailoredResume) -> list[TailoredResumeChange]:
    return list(
        db.scalars(
            select(TailoredResumeChange)
            .where(TailoredResumeChange.tailored_resume_id == tr.id)
            .order_by(TailoredResumeChange.order_index)
        )
    )


def current_cv_text(
    tr: TailoredResume, changes: list[TailoredResumeChange], items: list[ResumeItem]
) -> str:
    """O que está no CV agora: frases não rejeitadas + fatos copiados (cargos, formação...)."""
    texts = [
        c.final_text or c.generated_text or ""
        for c in changes
        if c.review_status != ReviewStatus.REJECTED.value
    ]
    shown = {
        str(b["resume_item_id"])
        for key in ("experiences", "projects")
        for b in (tr.generated_content or {}).get(key, [])
    }
    for i in items:
        if not i.user_verified:
            continue
        if str(i.id) in shown or i.type in {"education", "certification", "language"}:
            texts += [i.role or "", i.company or "", i.institution or ""]
            if i.type == "language":
                texts.append(i.description or "")
    return "\n".join(t for t in texts if t)


def refresh_ats(db: Session, tr: TailoredResume) -> dict[str, Any]:
    """Recalcula o relatório de ATS (a cada geração, aprovação ou edição)."""
    job = db.get(Job, tr.job_id)
    assert job is not None
    items = _items(db, tr)
    report = build_report(
        job.ats_keywords or [],
        cv_text=current_cv_text(tr, _changes(db, tr), items),
        sources=[SourceText(str(i.id), item_text(i)) for i in items if i.user_verified],
        description_complete=job.description_completeness != "partial",
    )
    previous = tr.ats_report or {}
    report["format_checks"] = previous.get("format_checks", {})
    tr.ats_report = report
    db.flush()
    return report


@dataclass
class ExportResult:
    export: Export
    file_name: str
    checks: list[dict[str, Any]]


def export_tailored(
    db: Session, *, user: User, tr: TailoredResume, fmt: str, store: FileStore
) -> ExportResult:
    if tr.status not in {TailoredResumeStatus.APPROVED.value, TailoredResumeStatus.EXPORTED.value}:
        raise ExportError(
            "Revise todas as frases e responda (ou feche) as perguntas antes de exportar."
        )
    contact = db.scalar(select(CVContact).where(CVContact.user_id == user.id))
    if contact is None:
        raise ExportError(
            "Preencha seus dados de contato para o CV em Configurações antes de exportar."
        )
    job = db.get(Job, tr.job_id)
    assert job is not None
    changes = _changes(db, tr)
    doc = cv_document.build(tr, changes=changes, items=_items(db, tr), contact=contact, job=job)
    name = cv_document.file_name(doc, job, fmt)
    if fmt == "docx":
        data = writers.to_docx(doc)
        checks = format_checks.check_docx(data, name=doc.name, filename=name)
    else:
        data = writers.to_pdf(doc)
        headings = [
            doc.titles[k]
            for k, present in (
                ("summary", doc.summary),
                ("experience", doc.experience),
                ("education", doc.education),
                ("certifications", doc.certifications),
                ("skills", doc.skills),
                ("projects", doc.projects),
                ("languages", doc.languages),
            )
            if present
        ]
        checks = format_checks.check_pdf(data, name=doc.name, filename=name, headings=headings)

    export_id = uuid.uuid4()
    key = f"{user_prefix(user.id)}exports/{export_id}.{fmt}"
    store.put(key, data, MIME[fmt])
    export = Export(
        id=export_id, user_id=user.id, tailored_resume_id=tr.id, format=fmt, file_key=key
    )
    db.add(export)
    tr.approved_content = {
        "file_name": name,
        "language": doc.language,
        "headline": doc.headline,
        "summary": doc.summary,
        "experience": [e.__dict__ for e in doc.experience],
        "skills": doc.skills,
        "projects": [e.__dict__ for e in doc.projects],
    }
    report = copy.deepcopy(tr.ats_report or {})
    report.setdefault("format_checks", {})[fmt] = checks
    tr.ats_report = report
    tr.status = TailoredResumeStatus.EXPORTED.value
    db.flush()
    log.info("cv_exported", tailored_resume_id=str(tr.id), format=fmt)
    return ExportResult(export=export, file_name=name, checks=checks)

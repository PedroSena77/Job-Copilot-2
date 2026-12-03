"""Carta de apresentação (fase 7c): geração verificada, revisão frase a frase e exportação.

Mesmas regras do CV direcionado (docs/ai-rules.md): toda frase com fato aponta para um item
verificado do CV; o verificador barra o que não tem fonte e marca números, ferramentas e
liderança que a fonte não mostra. Frases de ligação (saudação, interesse, fechamento) não
podem trazer fatos novos. Nada de salário, lacunas ou motivação pessoal inventada.
"""

import copy
import io
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Cm, Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.provider import LLMProvider
from app.ai.runner import run_structured
from app.ai.schemas.cover_letter import CoverLetterOutput
from app.core.logging import get_logger
from app.core.storage import FileStore, user_prefix
from app.models import (
    CoverLetter,
    CVContact,
    Export,
    Job,
    MatchAssessmentSource,
    MatchRequirementAssessment,
    Resume,
    ResumeItem,
    User,
)
from app.models.enums import AIPurpose, CoverLetterStatus, ExtractionStatus, ReviewStatus
from app.services.export import format_checks
from app.services.export.cv_document import _slug, job_language
from app.services.export.writers import FONT_DOCX, FONT_PDF
from app.services.jobs import requirements_of
from app.services.matching.service import (
    _item_payload,
    _job_context,
    latest_match,
    verified_items,
)
from app.services.tailoring.validator import Context, check

log = get_logger(__name__)

MIN_WORDS, MAX_WORDS = 150, 250
LETTER_FLAG_LABELS = {
    "generic_claim": "Frase genérica ou motivação pessoal que o CV não sustenta",
}
_SALARY = re.compile(r"sal[áa]ri|pretens[ãa]o|remunera|R\$", re.IGNORECASE)
_GENERIC = re.compile(
    r"apaixonad|sempre sonhei|meu sonho|desde crian|candidat[oa] ideal|perfeit[oa] para|"
    r"nasci para|melhor candidat",
    re.IGNORECASE,
)
_MONTHS = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]  # fmt: skip


class LetterError(Exception):
    """Mensagem pronta para a pessoa."""


def _words(text: str) -> int:
    return len(re.findall(r"\w+", text))


# --- Geração ---


def generate(
    db: Session, *, user: User, job: Job, resume: Resume, provider: LLMProvider
) -> CoverLetter:
    if job.extraction_status != ExtractionStatus.READY.value:
        raise LetterError("A vaga ainda não foi lida. Espere a leitura terminar.")
    items = verified_items(db, resume)
    if not items:
        raise LetterError("Confirme os itens do seu currículo antes de gerar a carta.")

    short = {f"cv-{n}": it for n, it in enumerate(items, 1)}
    by_item = {it.id: sid for sid, it in short.items()}
    lang = job_language(job)

    analysis: list[dict[str, Any]] = []
    match = latest_match(db, user, job)
    if match is not None and match.resume_id == resume.id:
        reqs = {r.id: r for r in requirements_of(db, job)}
        assessments = list(
            db.scalars(
                select(MatchRequirementAssessment).where(
                    MatchRequirementAssessment.match_id == match.id
                )
            )
        )
        sources: dict[uuid.UUID, list[str]] = {}
        for src in db.scalars(
            select(MatchAssessmentSource).where(
                MatchAssessmentSource.assessment_id.in_([a.id for a in assessments])
            )
        ):
            if src.resume_item_id in by_item:
                sources.setdefault(src.assessment_id, []).append(by_item[src.resume_item_id])
        for a in assessments:
            req = reqs.get(a.job_requirement_id)
            if req is not None:
                analysis.append(
                    {
                        "requirement": req.requirement,
                        "priority": req.priority,
                        "status": a.status,
                        "source_resume_item_ids": sources.get(a.id, []),
                    }
                )

    result = run_structured(
        db,
        user=user,
        purpose=AIPurpose.COVER_LETTER,
        prompt_name="cover-letter",
        variables={
            "STRUCTURED_JOB": json.dumps(_job_context(job), ensure_ascii=False, indent=1),
            "VERIFIED_RESUME_ITEMS_WITH_IDS": json.dumps(
                [_item_payload(sid, it) for sid, it in short.items()], ensure_ascii=False, indent=1
            ),
            "MATCH_ASSESSMENTS": json.dumps(analysis, ensure_ascii=False, indent=1),
            "LANGUAGE_AND_TONE": (
                "Idioma: inglês; tom: profissional e direto."
                if lang == "en"
                else "Idioma: português do Brasil; tom: profissional e direto."
            ),
        },
        schema=CoverLetterOutput,
        provider=provider,
        entity=("job", job.id),
        max_tokens=2500,
    )
    out: CoverLetterOutput = result.output

    ctx = Context(items={str(i.id): i for i in items})
    all_ids = list(ctx.items)
    sentences: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    n = 0
    for p_index, paragraph in enumerate(out.paragraphs[:5]):
        for s in paragraph.sentences:
            text = s.text.strip()
            if _SALARY.search(text):
                rejected.append({"text": text, "reason": "salary"})
                continue
            if s.kind == "connective":
                # sem fato novo: pode citar a vaga; ferramenta/número/data só se o CV ou a vaga têm
                verdict = check(text, all_ids, ctx, extra_text=job.description_raw)
                ids: list[str] = []
            else:
                ids = [str(short[x].id) for x in s.source_resume_item_ids if x in short]
                verdict = check(text, ids, ctx)
            if not verdict.ok:
                rejected.append({"text": text, "reason": verdict.reason})
                continue
            flags = list(verdict.flags)
            if _GENERIC.search(text):
                flags.append("generic_claim")
            n += 1
            sentences.append(
                {
                    "id": f"s{n}",
                    "paragraph": p_index,
                    "text": text,
                    "kind": s.kind,
                    "source_resume_item_ids": ids,
                    "flags": flags,
                    "review_status": ReviewStatus.PENDING.value,
                    "final_text": None,
                }
            )

    db.execute(
        delete(CoverLetter).where(CoverLetter.user_id == user.id, CoverLetter.job_id == job.id)
    )
    letter = CoverLetter(
        id=uuid.uuid4(),
        user_id=user.id,
        job_id=job.id,
        match_id=match.id if match is not None and match.resume_id == resume.id else None,
        ai_run_id=result.run_id,
        generated_content={
            "resume_id": str(resume.id),
            "language": lang,
            "sentences": sentences,
            "rejected": rejected,
            "questions": out.needs_user_input[:5],
        },
        status=CoverLetterStatus.DRAFT.value,
        prompt_version=result.prompt_version,
    )
    db.add(letter)
    db.flush()
    log.info("cover_letter_generated", job_id=str(job.id), sentences=n, rejected=len(rejected))
    return letter


# --- Revisão ---


def assembled_text(content: dict[str, Any], *, approved_only: bool) -> str:
    paragraphs: dict[int, list[str]] = {}
    for s in content.get("sentences", []):
        status = s["review_status"]
        if status == ReviewStatus.REJECTED.value:
            continue
        if approved_only and status == ReviewStatus.PENDING.value:
            continue
        paragraphs.setdefault(s["paragraph"], []).append(s["final_text"] or s["text"])
    return "\n\n".join(" ".join(p) for _, p in sorted(paragraphs.items()))


def _refresh_status(letter: CoverLetter) -> None:
    pending = any(
        s["review_status"] == ReviewStatus.PENDING.value
        for s in letter.generated_content.get("sentences", [])
    )
    if pending:
        letter.status = CoverLetterStatus.DRAFT.value
    elif letter.status != CoverLetterStatus.EXPORTED.value:
        letter.status = CoverLetterStatus.APPROVED.value


def _context_for(db: Session, letter: CoverLetter) -> Context:
    resume_id = uuid.UUID(letter.generated_content["resume_id"])
    items = db.scalars(
        select(ResumeItem).where(ResumeItem.resume_id == resume_id, ResumeItem.user_verified)
    )
    return Context(items={str(i.id): i for i in items})


def review_sentence(
    db: Session, letter: CoverLetter, sentence_id: str, *, action: str, final_text: str | None
) -> None:
    content = copy.deepcopy(letter.generated_content)
    sentence = next((s for s in content.get("sentences", []) if s["id"] == sentence_id), None)
    if sentence is None:
        raise LetterError("Frase não encontrada.")
    if action == "approve":
        sentence["review_status"] = ReviewStatus.APPROVED.value
    elif action == "reject":
        sentence["review_status"] = ReviewStatus.REJECTED.value
    elif action == "edit":
        text = (final_text or "").strip()
        if not text:
            raise LetterError("Escreva o texto ou rejeite a frase.")
        if _SALARY.search(text):
            raise LetterError("A carta não deve falar de salário.")
        ctx = _context_for(db, letter)
        job = db.get(Job, letter.job_id)
        ids = sentence["source_resume_item_ids"] or list(ctx.items)
        verdict = check(text, ids, ctx, extra_text=job.description_raw if job else "")
        if not verdict.ok:
            raise LetterError("Esse texto traz data ou empresa que a fonte não mostra.")
        sentence["final_text"] = text
        sentence["flags"] = verdict.flags + (["generic_claim"] if _GENERIC.search(text) else [])
        sentence["review_status"] = ReviewStatus.EDITED.value
    else:
        raise LetterError("Ação inválida.")
    letter.generated_content = content
    letter.final_text = None  # o texto final volta a ser o montado pelas frases
    _refresh_status(letter)
    db.flush()


def approve_clean(db: Session, letter: CoverLetter) -> None:
    content = copy.deepcopy(letter.generated_content)
    for s in content.get("sentences", []):
        if s["review_status"] == ReviewStatus.PENDING.value and not s["flags"]:
            s["review_status"] = ReviewStatus.APPROVED.value
    letter.generated_content = content
    _refresh_status(letter)
    db.flush()


def set_final_text(db: Session, letter: CoverLetter, text: str | None) -> list[str]:
    """Edição livre do texto inteiro, depois de revisar as frases. Devolve os alertas."""
    if letter.status == CoverLetterStatus.DRAFT.value:
        raise LetterError("Revise todas as frases antes de editar o texto inteiro.")
    if text is None or not text.strip():
        letter.final_text = None
        content = copy.deepcopy(letter.generated_content)
        content["final_flags"] = []
        letter.generated_content = content
        db.flush()
        return []
    if _SALARY.search(text):
        raise LetterError("A carta não deve falar de salário.")
    ctx = _context_for(db, letter)
    job = db.get(Job, letter.job_id)
    verdict = check(text, list(ctx.items), ctx, extra_text=job.description_raw if job else "")
    if not verdict.ok:
        raise LetterError("O texto traz data ou empresa que o seu currículo não mostra.")
    flags = verdict.flags + (["generic_claim"] if _GENERIC.search(text) else [])
    content = copy.deepcopy(letter.generated_content)
    content["final_flags"] = flags
    letter.generated_content = content
    letter.final_text = text.strip()
    db.flush()
    return flags


def letter_text(letter: CoverLetter) -> str:
    return letter.final_text or assembled_text(letter.generated_content, approved_only=True)


# --- Exportação ---


def _today(lang: str, city: str | None) -> str:
    d = datetime.now(UTC).date()
    if lang == "en":
        when = d.strftime("%B %d, %Y")
    else:
        when = f"{d.day} de {_MONTHS[d.month - 1]} de {d.year}"
    return f"{city.split(',')[0]}, {when}" if city else when


def _file_name(contact: CVContact, job: Job, ext: str) -> str:
    parts = contact.full_name.split()
    person = " ".join([parts[0], parts[-1]] if len(parts) > 1 else parts)
    role = re.sub(r"\(.*?\)", "", job.title or "")
    slug = "-".join(p for p in (_slug(person), "Carta", _slug(role)[:60]) if p)
    return f"{slug}.{ext}"


def _docx(name: str, contact_line: str, dateline: str, paragraphs: list[str]) -> bytes:
    document = Document()
    for section in document.sections:
        section.top_margin = section.bottom_margin = Cm(2.5)
        section.left_margin = section.right_margin = Cm(2.5)
    for style_name in ("Normal", "Title"):
        document.styles[style_name].font.name = FONT_DOCX
    document.styles["Normal"].font.size = Pt(11)
    document.styles["Title"].font.size = Pt(18)
    document.add_paragraph(name, style="Title")
    if contact_line:
        document.add_paragraph(contact_line)
    document.add_paragraph(dateline)
    for p in paragraphs:
        document.add_paragraph(p)
    document.add_paragraph(name)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _pdf(name: str, contact_line: str, dateline: str, paragraphs: list[str]) -> bytes:
    out = io.BytesIO()
    pdf = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=f"{name} - Carta",
        author=name,
    )
    base = ParagraphStyle("base", fontName=FONT_PDF, fontSize=11, leading=16, spaceAfter=10)
    title = ParagraphStyle("t", parent=base, fontName=f"{FONT_PDF}-Bold", fontSize=16, leading=20)
    story: list[object] = [Paragraph(escape(name), title)]
    if contact_line:
        story.append(Paragraph(escape(contact_line), base))
    story += [Spacer(1, 8), Paragraph(escape(dateline), base)]
    story += [Paragraph(escape(p), base) for p in paragraphs]
    story.append(Paragraph(escape(name), base))
    pdf.build(story)
    return out.getvalue()


def export_letter(
    db: Session, *, user: User, letter: CoverLetter, fmt: str, store: FileStore
) -> tuple[Export, str, list[dict[str, Any]]]:
    if letter.status == CoverLetterStatus.DRAFT.value:
        raise LetterError("Revise todas as frases da carta antes de exportar.")
    contact = db.scalar(select(CVContact).where(CVContact.user_id == user.id))
    if contact is None:
        raise LetterError(
            "Preencha seus dados de contato para o CV em Configurações antes de exportar."
        )
    job = db.get(Job, letter.job_id)
    assert job is not None
    paragraphs = [p.strip() for p in letter_text(letter).split("\n\n") if p.strip()]
    if not paragraphs:
        raise LetterError("A carta ficou vazia: aprove ou edite ao menos uma frase.")
    contact_line = " | ".join(v for v in (contact.email, contact.phone, contact.linkedin_url) if v)
    dateline = _today(letter.generated_content.get("language", "pt"), contact.city)
    name = _file_name(contact, job, fmt)
    if fmt == "docx":
        data = _docx(contact.full_name, contact_line, dateline, paragraphs)
        checks = format_checks.check_docx(data, name=contact.full_name, filename=name)
    else:
        data = _pdf(contact.full_name, contact_line, dateline, paragraphs)
        checks = format_checks.check_pdf(data, name=contact.full_name, filename=name, headings=[])
    # Carta não tem títulos de seção nem datas de experiência: essas checagens são do CV.
    checks = [c for c in checks if c["code"] not in {"standard_headings", "native_styles", "dates"}]

    export_id = uuid.uuid4()
    key = f"{user_prefix(user.id)}exports/{export_id}.{fmt}"
    mime = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }[fmt]
    store.put(key, data, mime)
    export = Export(
        id=export_id, user_id=user.id, cover_letter_id=letter.id, format=fmt, file_key=key
    )
    db.add(export)
    content = copy.deepcopy(letter.generated_content)
    content.setdefault("exports", {})[str(export_id)] = {"file_name": name, "checks": checks}
    letter.generated_content = content
    letter.status = CoverLetterStatus.EXPORTED.value
    db.flush()
    log.info("cover_letter_exported", cover_letter_id=str(letter.id), format=fmt)
    return export, name, checks


def latest_letter(db: Session, user: User, job: Job) -> CoverLetter | None:
    return db.scalar(
        select(CoverLetter)
        .where(CoverLetter.user_id == user.id, CoverLetter.job_id == job.id)
        .order_by(CoverLetter.created_at.desc())
        .limit(1)
    )


def word_count(letter: CoverLetter) -> int:
    return _words(
        letter_text(letter) or assembled_text(letter.generated_content, approved_only=False)
    )

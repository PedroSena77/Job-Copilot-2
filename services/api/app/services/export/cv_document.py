"""Monta o CV final a partir do que a pessoa aprovou (docs/ai-rules.md, ATS, item 5).

Só entra texto aprovado ou editado. Cargo, empresa, datas, formação, certificações e idiomas
vêm dos itens verificados do currículo base, sem passar pela IA. Contato vem de Configurações.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from app.models import CVContact, Job, ResumeItem, TailoredResume, TailoredResumeChange
from app.models.enums import ReviewStatus

TITLES = {
    "pt": {
        "summary": "Resumo",
        "experience": "Experiência",
        "education": "Formação",
        "skills": "Competências",
        "projects": "Projetos",
        "certifications": "Certificações",
        "languages": "Idiomas",
        "current": "Atual",
    },
    "en": {
        "summary": "Summary",
        "experience": "Experience",
        "education": "Education",
        "skills": "Skills",
        "projects": "Projects",
        "certifications": "Certifications",
        "languages": "Languages",
        "current": "Present",
    },
}
STANDARD_HEADINGS = {t for lang in TITLES.values() for k, t in lang.items() if k != "current"}

_EN = re.compile(r"\b(the|and|with|you|will|we|our|experience|requirements|skills)\b", re.I)
_PT = re.compile(r"\b(de|e|com|você|para|experiência|requisitos|vaga|empresa)\b", re.I)


def job_language(job: Job) -> str:
    """Idioma dos títulos de seção: o da vaga (inglês ou português)."""
    text = job.description_raw[:5000]
    return "en" if len(_EN.findall(text)) > len(_PT.findall(text)) * 1.5 else "pt"


def month_year(d: date | None) -> str:
    return d.strftime("%m/%Y") if d else ""


def period(item: ResumeItem, current_label: str) -> str:
    start = month_year(item.start_date)
    end = current_label if item.is_current else month_year(item.end_date)
    if start and end:
        return f"{start} – {end}"
    return start or end


@dataclass
class Entry:
    title: str
    organization: str = ""
    location: str = ""
    period: str = ""
    bullets: list[str] = field(default_factory=list)


@dataclass
class CVDocument:
    language: str
    name: str
    contact: list[str]
    headline: str
    summary: list[str]
    experience: list[Entry]
    skills: list[str]
    projects: list[Entry]
    education: list[Entry]
    certifications: list[Entry]
    languages: list[str]

    @property
    def titles(self) -> dict[str, str]:
        return TITLES[self.language]


def _final(change: TailoredResumeChange | None) -> str | None:
    if change is None or change.review_status not in {
        ReviewStatus.APPROVED.value,
        ReviewStatus.EDITED.value,
    }:
        return None
    return (change.final_text or change.generated_text or "").strip() or None


def build(
    tr: TailoredResume,
    *,
    changes: list[TailoredResumeChange],
    items: list[ResumeItem],
    contact: CVContact,
    job: Job,
) -> CVDocument:
    lang = job_language(job)
    titles = TITLES[lang]
    by_change = {str(c.id): c for c in changes}
    by_item = {str(i.id): i for i in items}
    content = tr.generated_content or {}

    def texts(ids: list[str]) -> list[str]:
        return [t for cid in ids if (t := _final(by_change.get(cid)))]

    def entries(blocks: list[dict[str, object]]) -> list[Entry]:
        out = []
        for block in blocks:
            item = by_item.get(str(block["resume_item_id"]))
            if item is None:
                continue
            out.append(
                Entry(
                    title=item.role or "",
                    organization=item.company or item.institution or "",
                    location=item.location or "",
                    period=period(item, titles["current"]),
                    bullets=texts([str(x) for x in block["change_ids"]]),  # type: ignore[attr-defined]
                )
            )
        return out

    verified = [i for i in items if i.user_verified]
    contact_line = [
        v
        for v in (
            contact.email,
            contact.phone,
            contact.city,
            contact.linkedin_url,
            contact.website_url,
        )
        if v
    ]
    return CVDocument(
        language=lang,
        name=contact.full_name,
        contact=contact_line,
        headline=_final(by_change.get(content.get("headline_id") or "")) or "",
        summary=texts(content.get("summary_ids", [])),
        experience=entries(content.get("experiences", [])),
        skills=texts(content.get("skills_ids", [])),
        projects=entries(content.get("projects", [])),
        education=[
            Entry(
                title=i.role or "",
                organization=i.institution or "",
                period=period(i, titles["current"]),
            )
            for i in verified
            if i.type == "education"
        ],
        certifications=[
            Entry(
                title=i.role or "",
                organization=i.institution or "",
                period=month_year(i.start_date),
            )
            for i in verified
            if i.type == "certification"
        ],
        languages=[
            " – ".join(p for p in (i.role, i.description) if p)
            for i in verified
            if i.type == "language" and i.role
        ],
    )


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "-".join(w for w in re.split(r"[^A-Za-z0-9]+", plain) if w)


def file_name(doc: CVDocument, job: Job, extension: str) -> str:
    """Nome-Sobrenome-Cargo.ext (docs/ai-rules.md, ATS, item 5)."""
    parts = doc.name.split()
    person = [parts[0], parts[-1]] if len(parts) > 1 else parts
    role = re.sub(r"\(.*?\)", "", job.title or doc.headline.split("|")[0])
    slug = "-".join(p for p in (_slug(" ".join(person)), _slug(role)[:60]) if p)
    return f"{slug or 'Curriculo'}.{extension}"

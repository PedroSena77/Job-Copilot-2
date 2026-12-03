"""Gera DOCX e PDF no formato que os ATS leem bem.

Uma coluna; sem tabelas, caixas de texto, imagens ou ícones; títulos de seção padrão;
datas MM/AAAA; contato no corpo do documento (não em cabeçalho/rodapé); fontes padrão;
DOCX com estilos nativos (Title, Heading 1, List Bullet); PDF com texto selecionável.
"""

import io
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

from app.services.export.cv_document import CVDocument, Entry

FONT_DOCX = "Calibri"
FONT_PDF = "Helvetica"


def _entry_heading(e: Entry) -> str:
    return " — ".join(p for p in (e.title, e.organization) if p)


def _entry_meta(e: Entry) -> str:
    return " · ".join(p for p in (e.location, e.period) if p)


# --- DOCX ---


def to_docx(doc: CVDocument) -> bytes:
    document = Document()
    for section in document.sections:
        section.top_margin = section.bottom_margin = Cm(2)
        section.left_margin = section.right_margin = Cm(2)
    for style_name in ("Normal", "Title", "Heading 1", "Heading 2", "List Bullet"):
        style = document.styles[style_name]
        style.font.name = FONT_DOCX
    document.styles["Normal"].font.size = Pt(11)
    document.styles["Title"].font.size = Pt(20)
    document.styles["Heading 1"].font.size = Pt(13)
    document.styles["Heading 2"].font.size = Pt(11)

    document.add_paragraph(doc.name, style="Title")
    if doc.contact:
        document.add_paragraph(" | ".join(doc.contact))
    if doc.headline:
        p = document.add_paragraph()
        p.add_run(doc.headline).bold = True
    t = doc.titles

    def heading(text: str) -> None:
        document.add_heading(text, level=1)

    def entries(items: list[Entry]) -> None:
        for e in items:
            document.add_heading(_entry_heading(e), level=2)
            meta = _entry_meta(e)
            if meta:
                document.add_paragraph(meta)
            for b in e.bullets:
                document.add_paragraph(b, style="List Bullet")

    if doc.summary:
        heading(t["summary"])
        document.add_paragraph(" ".join(doc.summary))
    if doc.experience:
        heading(t["experience"])
        entries(doc.experience)
    if doc.education:
        heading(t["education"])
        entries(doc.education)
    if doc.certifications:
        heading(t["certifications"])
        entries(doc.certifications)
    if doc.skills:
        heading(t["skills"])
        document.add_paragraph(", ".join(doc.skills))
    if doc.projects:
        heading(t["projects"])
        entries(doc.projects)
    if doc.languages:
        heading(t["languages"])
        for lang in doc.languages:
            document.add_paragraph(lang, style="List Bullet")
    for p in document.paragraphs:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


# --- PDF ---


def to_pdf(doc: CVDocument) -> bytes:
    out = io.BytesIO()
    pdf = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=f"{doc.name} - CV",
        author=doc.name,
    )
    base = ParagraphStyle("base", fontName=FONT_PDF, fontSize=10.5, leading=14)
    name = ParagraphStyle("name", parent=base, fontName=f"{FONT_PDF}-Bold", fontSize=18, leading=22)
    h1 = ParagraphStyle(
        "h1", parent=base, fontName=f"{FONT_PDF}-Bold", fontSize=12.5, spaceBefore=10, spaceAfter=4
    )
    h2 = ParagraphStyle("h2", parent=base, fontName=f"{FONT_PDF}-Bold", spaceBefore=6)
    bold = ParagraphStyle("bold", parent=base, fontName=f"{FONT_PDF}-Bold")

    def para(text: str, style: ParagraphStyle = base) -> Paragraph:
        return Paragraph(escape(text), style)

    def bullets(lines: list[str]) -> ListFlowable:
        return ListFlowable(
            [ListItem(para(x), leftIndent=12) for x in lines],
            bulletType="bullet",
            start="•",
            leftIndent=12,
        )

    story: list[object] = [para(doc.name, name)]
    if doc.contact:
        story.append(para(" | ".join(doc.contact)))
    if doc.headline:
        story += [Spacer(1, 4), para(doc.headline, bold)]
    t = doc.titles

    def entries(items: list[Entry]) -> None:
        for e in items:
            story.append(para(_entry_heading(e), h2))
            meta = _entry_meta(e)
            if meta:
                story.append(para(meta))
            if e.bullets:
                story.append(bullets(e.bullets))

    if doc.summary:
        story += [para(t["summary"], h1), para(" ".join(doc.summary))]
    if doc.experience:
        story.append(para(t["experience"], h1))
        entries(doc.experience)
    if doc.education:
        story.append(para(t["education"], h1))
        entries(doc.education)
    if doc.certifications:
        story.append(para(t["certifications"], h1))
        entries(doc.certifications)
    if doc.skills:
        story += [para(t["skills"], h1), para(", ".join(doc.skills))]
    if doc.projects:
        story.append(para(t["projects"], h1))
        entries(doc.projects)
    if doc.languages:
        story += [para(t["languages"], h1), bullets(doc.languages)]
    pdf.build(story)
    return out.getvalue()

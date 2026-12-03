"""Relê o arquivo exportado e confere as regras de formato para ATS (docs/ai-rules.md, item 5).

Não confia no gerador: abre o DOCX/PDF pronto, como um ATS faria.
"""

import io
import re
from typing import Any

from docx import Document
from pypdf import PdfReader

from app.services.export.cv_document import STANDARD_HEADINGS

STANDARD_FONTS = {"Calibri", "Arial", "Helvetica", "Times New Roman", "Cambria", "Georgia"}
_FILENAME = re.compile(r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+\.(?:docx|pdf)$")
# Data "solta" (ano sem mês, ou dd/mm/aaaa) — o padrão do CV é MM/AAAA
_BAD_DATE = re.compile(
    r"\b\d{1,2}/\d{1,2}/\d{2,4}\b|(?<![/\d])(?:19|20)\d{2}\s*[–-]\s*(?:19|20)\d{2}\b"
)


def _check(code: str, label: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"code": code, "label": label, "ok": ok, "detail": detail}


def _common(text: str, headings: list[str], name: str, filename: str) -> list[dict[str, Any]]:
    unknown = [h for h in headings if h not in STANDARD_HEADINGS]
    return [
        _check(
            "standard_headings",
            "Títulos de seção padrão",
            bool(headings) and not unknown,
            ", ".join(unknown),
        ),
        _check(
            "dates",
            "Datas no formato MM/AAAA",
            not _BAD_DATE.search(text),
            ", ".join(_BAD_DATE.findall(text)[:3]),
        ),
        _check("contact_in_body", "Nome e contato no corpo do documento", name in text),
        _check(
            "filename",
            "Nome do arquivo Nome-Sobrenome-Cargo",
            bool(_FILENAME.match(filename)),
            filename,
        ),
    ]


def check_docx(data: bytes, *, name: str, filename: str) -> list[dict[str, Any]]:
    doc = Document(io.BytesIO(data))
    body_xml = doc.element.body.xml
    text = "\n".join(p.text for p in doc.paragraphs)
    headings = [
        p.text for p in doc.paragraphs if p.style is not None and p.style.name == "Heading 1"
    ]
    header_text = " ".join(
        p.text for s in doc.sections for part in (s.header, s.footer) for p in part.paragraphs
    ).strip()
    columns = re.findall(r'<w:cols [^>]*w:num="(\d+)"', body_xml)
    fonts: set[str] = {r.font.name for p in doc.paragraphs for r in p.runs if r.font.name}
    for p in doc.paragraphs:  # fontes dos estilos realmente usados (e dos estilos-base)
        style = p.style
        while style is not None:
            if style.font.name:
                fonts.add(style.font.name)
            style = style.base_style
    used_styles = {p.style.name for p in doc.paragraphs if p.style is not None}
    return [
        _check("single_column", "Uma coluna", all(c == "1" for c in columns)),
        _check("no_tables", "Sem tabelas", not doc.tables),
        _check(
            "no_images",
            "Sem imagens, ícones ou caixas de texto",
            "<w:drawing" not in body_xml
            and "<w:pict" not in body_xml
            and "w:txbxContent" not in body_xml,
        ),
        _check(
            "no_header_footer",
            "Nada em cabeçalho ou rodapé",
            not header_text,
            header_text[:80],
        ),
        _check(
            "standard_fonts",
            "Fontes padrão",
            {f for f in fonts if f} <= STANDARD_FONTS,
            ", ".join(sorted(f for f in fonts if f and f not in STANDARD_FONTS)),
        ),
        _check(
            "native_styles",
            "Estilos nativos do Word (título, seções, marcadores)",
            {"Title", "Heading 1"} <= used_styles,
        ),
        *_common(text, headings, name, filename),
    ]


def check_pdf(
    data: bytes, *, name: str, filename: str, headings: list[str]
) -> list[dict[str, Any]]:
    reader = PdfReader(io.BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    images = 0
    fonts: set[str] = set()
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        for obj in (resources.get("/XObject") or {}).values():
            if obj.get_object().get("/Subtype") == "/Image":
                images += 1
        for font in (resources.get("/Font") or {}).values():
            base = str(font.get_object().get("/BaseFont", "")).lstrip("/")
            fonts.add(base.split("-")[0])
    found = [h for h in headings if h in text]
    return [
        _check("selectable_text", "Texto selecionável", len(text.strip()) > 50 and name in text),
        _check("no_images", "Sem imagens ou ícones", images == 0),
        _check(
            "standard_fonts",
            "Fontes padrão",
            fonts <= STANDARD_FONTS,
            ", ".join(sorted(fonts - STANDARD_FONTS)),
        ),
        *_common(text, found, name, filename),
    ]

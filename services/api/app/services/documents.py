"""Leitura de texto de PDF e DOCX enviados pelo usuário."""

import io
import zipfile

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MIN_TEXT_CHARS = 80


class DocumentError(Exception):
    """Mensagem já pronta para a pessoa."""


def detect_kind(data: bytes) -> str:
    """Pelo conteúdo, não pela extensão do nome do arquivo."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
    raise DocumentError("Envie o currículo em PDF ou DOCX (Word).")


def extract_text(data: bytes, kind: str) -> str:
    try:
        if kind == "pdf":
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise DocumentError("O PDF está protegido por senha. Envie uma versão sem senha.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            text = "\n".join(parts)
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, zipfile.BadZipFile):
        raise DocumentError(
            "Não foi possível abrir o arquivo. Ele pode estar corrompido."
        ) from None
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if len(text) < MIN_TEXT_CHARS:
        raise DocumentError(
            "Não encontramos texto no arquivo. Se for um PDF escaneado (imagem), "
            "envie a versão em DOCX ou exporte o PDF a partir do editor de texto."
        )
    return text

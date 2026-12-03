"""As checagens de formato reprovam arquivos que um ATS lê mal (não só aprovam os bons)."""

import io

from docx import Document

from app.services.export.format_checks import check_docx


def _bad_docx() -> bytes:
    doc = Document()
    doc.sections[0].header.paragraphs[
        0
    ].text = "Ana Souza | ana@example.com"  # contato no cabeçalho
    doc.add_heading("Minha Jornada Incrível", level=1)  # título fora do padrão
    p = doc.add_paragraph("Experiência de 2019 - 2021 em 05/03/2020")
    p.runs[0].font.name = "Comic Sans MS"
    doc.add_table(rows=2, cols=2)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def test_bad_docx_fails_the_right_checks() -> None:
    results = {
        c["code"]: c for c in check_docx(_bad_docx(), name="Ana Souza", filename="cv final.docx")
    }
    failed = {code for code, c in results.items() if not c["ok"]}
    assert failed == {
        "no_tables",
        "no_header_footer",
        "standard_fonts",
        "native_styles",
        "standard_headings",
        "dates",
        "contact_in_body",
        "filename",
    }
    assert results["standard_fonts"]["detail"] == "Comic Sans MS"
    assert results["standard_headings"]["detail"] == "Minha Jornada Incrível"
    assert results["single_column"]["ok"] and results["no_images"]["ok"]

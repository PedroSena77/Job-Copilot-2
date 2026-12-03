"""Mascara dados pessoais antes de qualquer envio ao provedor de IA (docs/ai-rules.md).

O contato do CV fica só no banco do app; o modelo recebe marcadores como [EMAIL].
É uma rede de segurança por padrões: não substitui o cuidado de não enviar documentos.
"""

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("[EMAIL]", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)),
    ("[CPF]", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("[CNPJ]", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")),
    (
        "[RG]",
        re.compile(
            r"\b(?:RG|R\.G\.|identidade)\s*(?:n[º°o.]?\s*)?:?\s*[\dXx.\-]{5,14}", re.IGNORECASE
        ),
    ),
    (
        "[DATA_NASCIMENTO]",
        re.compile(
            r"\b(?:data de nascimento|nascimento|nascid[oa] em|date of birth|DOB)\s*:?\s*"
            r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}",
            re.IGNORECASE,
        ),
    ),
    ("[CEP]", re.compile(r"\b\d{5}-?\d{3}\b")),
    (
        "[ENDERECO]",
        re.compile(
            r"\b(?:rua|r\.|avenida|av\.|alameda|al\.|travessa|tv\.|estrada|rodovia|praça)\s+"
            r"[^\n,;]{2,60},?\s*(?:n[º°o.]?\s*)?\d{1,6}[^\n]{0,40}",
            re.IGNORECASE,
        ),
    ),
    (
        "[TELEFONE]",
        re.compile(
            r"(?<![\w/])(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?9?\d{4}[\s.-]?\d{4}(?![\w/])"
        ),
    ),
]


def redact(text: str) -> str:
    for marker, pattern in _PATTERNS:
        text = pattern.sub(marker, text)
    return text

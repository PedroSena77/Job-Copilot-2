"""IA simulada: lê CVs e vagas por regras simples (títulos de seção, datas, marcadores).

Serve para desenvolver e demonstrar o fluxo sem custo. O resultado é bem mais pobre que
o de um modelo real, e a interface avisa quando ela está em uso.
"""

import json
import re
import time
from typing import Any

from app.ai.provider import Completion

SECTIONS = {
    "summary": ("resumo", "sobre mim", "perfil", "objetivo", "summary", "about"),
    "experiences": (
        "experiência",
        "experiencia",
        "experiências",
        "histórico profissional",
        "experience",
    ),
    "education": ("formação", "formacao", "educação", "escolaridade", "education"),
    "skills": ("habilidades", "competências", "conhecimentos", "skills", "tecnologias"),
    "languages": ("idiomas", "languages"),
    "certifications": ("certificações", "certificados", "cursos", "certifications"),
    "projects": ("projetos", "projects"),
}
_DATE_RANGE = re.compile(
    r"(?P<start>\d{2}/\d{4}|\d{4}-\d{2}|\d{4})\s*(?:-|–|a|até)\s*"
    r"(?P<end>\d{2}/\d{4}|\d{4}-\d{2}|\d{4}|atual|presente|hoje|present|current)",
    re.IGNORECASE,
)
_BULLET = re.compile(r"^\s*(?:[-•*▪●]|\d+[.)])\s+")


def _norm_date(value: str) -> str | None:
    value = value.strip().lower()
    if value in {"atual", "presente", "hoje", "present", "current"}:
        return "present"
    if re.fullmatch(r"\d{2}/\d{4}", value):
        month, year = value.split("/")
        return f"{year}-{month}"
    return value


def _section_of(line: str) -> str | None:
    clean = line.strip().strip(":").lower()
    for key, names in SECTIONS.items():
        if clean in names:
            return key
    return None


def extract(text: str) -> dict[str, Any]:
    lines = [line.rstrip() for line in text.splitlines()]
    out: dict[str, Any] = {
        "summary": None,
        "experiences": [],
        "education": [],
        "certifications": [],
        "projects": [],
        "skills": [],
        "languages": [],
        "missing_or_unclear": [],
    }
    section: str | None = None
    current: dict[str, Any] | None = None
    summary: list[str] = []

    for line in lines:
        if not line.strip():
            continue
        found = _section_of(line)
        if found:
            section, current = found, None
            continue
        body = _BULLET.sub("", line).strip()
        if section == "summary":
            summary.append(body)
        elif section in {"experiences", "education"}:
            dates = _DATE_RANGE.search(line)
            if dates or (current is None and not _BULLET.match(line)):
                head = _DATE_RANGE.sub("", line).strip(" |-–,")
                parts = [p.strip() for p in re.split(r"\s+[|–-]\s+|,\s+", head) if p.strip()]
                if section == "experiences":
                    current = {
                        "role": parts[0] if parts else None,
                        "company": parts[1] if len(parts) > 1 else None,
                        "start_date": _norm_date(dates["start"]) if dates else None,
                        "end_date": _norm_date(dates["end"]) if dates else None,
                        "location": None,
                        "description": None,
                        "bullets": [],
                        "skills": [],
                        "measurable_results": [],
                    }
                    out["experiences"].append(current)
                else:
                    current = {
                        "degree": parts[0] if parts else None,
                        "institution": parts[1] if len(parts) > 1 else None,
                        "field": None,
                        "start_date": _norm_date(dates["start"]) if dates else None,
                        "end_date": _norm_date(dates["end"]) if dates else None,
                    }
                    out["education"].append(current)
            elif current is not None and section == "experiences":
                current["bullets"].append(body)
                if re.search(r"\d+\s*%|\bR\$\s*\d", body):
                    current["measurable_results"].append(body)
        elif section == "skills":
            out["skills"].extend(s.strip() for s in re.split(r"[,;|]", body) if s.strip())
        elif section == "languages":
            name, _, level = body.partition("–" if "–" in body else "-")
            if ":" in body and not level:
                name, _, level = body.partition(":")
            out["languages"].append({"language": name.strip(), "level": level.strip() or None})
        elif section == "certifications":
            out["certifications"].append({"name": body, "issuer": None, "date": None})
        elif section == "projects":
            out["projects"].append({"name": body, "description": None, "bullets": [], "skills": []})

    out["summary"] = " ".join(summary) or None
    for exp in out["experiences"]:
        if not exp["start_date"]:
            out["missing_or_unclear"].append(f"Experiência sem data de início: {exp['role']}")
    if not out["experiences"]:
        out["missing_or_unclear"].append(
            "Nenhuma experiência identificada: confira os títulos das seções."
        )
    return out


class FakeProvider:
    name = "fake"
    model = "fake-extractor-1"

    def complete(self, system: str, prompt: str, *, max_tokens: int) -> Completion:
        start = time.perf_counter()
        vacancy = re.search(r"<vacancy>\s*(.*?)\s*</vacancy>", prompt, re.DOTALL)
        resume = re.search(r"<resume>\s*(.*?)\s*</resume>", prompt, re.DOTALL)
        if "<preferences>" in prompt:
            from app.ai.fake_cover import cover_letter

            payload = cover_letter(prompt)
        elif "<match_analysis>" in prompt:
            from app.ai.fake_tailor import tailor

            payload = tailor(prompt)
        elif "<job_requirements>" in prompt:
            from app.ai.fake_match import assess

            payload = assess(prompt)
        elif vacancy:
            from app.ai.fake_job import extract_job

            payload = extract_job(vacancy.group(1))
        else:
            payload = extract(resume.group(1)) if resume else {}
        text = json.dumps(payload, ensure_ascii=False)
        return Completion(
            text=text,
            tokens_in=len(prompt) // 4,
            tokens_out=len(text) // 4,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

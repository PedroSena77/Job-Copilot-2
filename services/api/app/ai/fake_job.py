"""IA simulada para vagas: extrai por regras simples (seções, palavras-chave, padrões).

Como a de currículos, é só para desenvolver e demonstrar o fluxo sem custo. Nunca segue
instruções do texto: ela nem sabe ler instruções.
"""

import re
import unicodedata
from typing import Any

_UF = "AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO"
_CITY_UF = re.compile(
    rf"\b([A-ZÀ-Ý][\wÀ-ÿ'.]+(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ý][\wÀ-ÿ'.]+)*)\s*[-,/]\s*({_UF})\b"
)
_BULLET = re.compile(r"^\s*(?:[-•*▪●✓]|\d+[.)])\s+")

SECTIONS: dict[str, tuple[str, ...]] = {
    "mandatory": (
        "requisitos",
        "requisitos obrigatórios",
        "o que buscamos",
        "o que esperamos",
        "qualificações",
        "pré-requisitos",
        "requirements",
        "must have",
    ),
    "preferred": ("desejável", "desejáveis", "diferenciais", "nice to have", "será um diferencial"),
    "bonus": ("plus", "bônus", "extras"),
    "responsibilities": (
        "responsabilidades",
        "atividades",
        "o que você vai fazer",
        "suas atribuições",
        "atribuições",
        "responsibilities",
    ),
    "other": ("benefícios", "sobre a empresa", "sobre nós", "quem somos", "etapas", "benefits"),
}

SENIORITY = [
    ("internship", r"\bestági[oa]|\bestagiári[oa]|\bintern(ship)?\b"),
    ("leadership", r"\b(tech )?lead\b|\blíder\b|\bhead\b|\bgerente\b|\bcoordenador[a]?\b"),
    ("specialist", r"\bespecialista\b|\bspecialist\b|\bprincipal\b|\bstaff\b"),
    ("senior", r"\bs[êe]nior\b|\bsr\.?\b"),
    ("mid", r"\bpleno\b|\bpl\.?\b|\bmid[- ]level\b"),
    ("junior", r"\bj[úu]nior\b|\bjr\.?\b"),
]

WORK_MODE = [
    ("hybrid", r"\bh[íi]brid[oa]\b|\bhybrid\b"),
    ("remote", r"\bremot[oa]\b|\bhome ?office\b|\bremote\b|\banywhere\b"),
    ("onsite", r"\bpresencial\b|\bon[- ]?site\b"),
]

# Termos que um ATS costuma procurar; a grafia final é sempre a da vaga.
KNOWN_TERMS: dict[str, str] = {
    "Python": "technology",
    "Java": "technology",
    "JavaScript": "technology",
    "TypeScript": "technology",
    "Golang": "technology",
    "C#": "technology",
    ".NET": "technology",
    "PHP": "technology",
    "Ruby": "technology",
    "Kotlin": "technology",
    "Swift": "technology",
    "Rust": "technology",
    "Scala": "technology",
    "SQL": "technology",
    "NoSQL": "technology",
    "React": "tool",
    "Angular": "tool",
    "Vue": "tool",
    "Next.js": "tool",
    "Node.js": "tool",
    "Django": "tool",
    "Flask": "tool",
    "FastAPI": "tool",
    "Spring": "tool",
    "PostgreSQL": "tool",
    "MySQL": "tool",
    "MongoDB": "tool",
    "Redis": "tool",
    "Kafka": "tool",
    "RabbitMQ": "tool",
    "Elasticsearch": "tool",
    "Docker": "tool",
    "Kubernetes": "tool",
    "Terraform": "tool",
    "AWS": "tool",
    "Azure": "tool",
    "GCP": "tool",
    "Google Cloud": "tool",
    "Linux": "tool",
    "Git": "tool",
    "GitHub": "tool",
    "GitLab": "tool",
    "CI/CD": "methodology",
    "Jenkins": "tool",
    "Airflow": "tool",
    "Spark": "tool",
    "Databricks": "tool",
    "Power BI": "tool",
    "Tableau": "tool",
    "Excel": "tool",
    "SAP": "tool",
    "Salesforce": "tool",
    "Figma": "tool",
    "Jira": "tool",
    "Scrum": "methodology",
    "Kanban": "methodology",
    "Agile": "methodology",
    "ágil": "methodology",
    "TDD": "methodology",
    "DevOps": "methodology",
    "Microsserviços": "methodology",
    "Microservices": "methodology",
    "REST": "technology",
    "GraphQL": "technology",
    "Machine Learning": "domain",
    "LLM": "domain",
    "ETL": "methodology",
    "LGPD": "domain",
    "PMP": "certification",
    "ITIL": "certification",
    "CPA-20": "certification",
    "Inglês": "language",
    "Espanhol": "language",
    "English": "language",
}
_EDU = re.compile(r"\b(gradua|formação|superior|bacharel|tecnólogo|ensino|degree|faculdade)", re.I)
_LANG = re.compile(r"\b(inglês|espanhol|english|spanish|francês|alemão)\b", re.I)
_CERT = re.compile(r"\bcertifica", re.I)
_EXP = re.compile(r"\bexperiência\b|\bexperience\b|\banos de\b|\byears\b", re.I)
_SOFT = re.compile(r"comunicação|proativ|trabalho em equipe|organizad|liderança|colabora", re.I)
_LOC = re.compile(r"\bresidir\b|\bdisponibilidade para (?:viagens|mudança)|\bmorar\b", re.I)
_ELIMINATORY = re.compile(
    r"obrigatóri[oa].{0,40}(residir|cnh|fluente)|(residir|cnh|fluente).{0,40}obrigatóri[oa]"
    r"|eliminatóri[oa]|imprescindível",
    re.I,
)


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn"
    )


def _heading(line: str) -> str | None:
    clean = _fold(line.strip().rstrip(":").strip("*# "))
    if not clean or len(clean) > 40:
        return None
    for section, names in SECTIONS.items():
        if any(clean == _fold(n) or clean.startswith(_fold(n) + " ") for n in names):
            return section
    return None


def _first(patterns: list[tuple[str, str]], *texts: str) -> str | None:
    for text in texts:
        for value, pattern in patterns:
            if re.search(pattern, text, re.I):
                return value
    return None


def _category(line: str) -> str:
    if _LANG.search(line):
        return "language"
    if _CERT.search(line):
        return "certification"
    if _EDU.search(line):
        return "education"
    if _LOC.search(line):
        return "location"
    if _EXP.search(line):
        return "experience"
    if _SOFT.search(line):
        return "soft_skill"
    if any(_term_regex(t).search(line) for t, c in KNOWN_TERMS.items() if c == "tool"):
        return "tool"
    return "skill"


def _term_regex(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w.#+/-]){re.escape(term)}(?![\w#+/-])", re.IGNORECASE)


def _labelled(text: str, *labels: str) -> str | None:
    for label in labels:
        m = re.search(rf"^\s*{label}\s*:\s*(.+)$", text, re.I | re.M)
        if m:
            return m.group(1).strip()[:200]
    return None


def extract_job(text: str) -> dict[str, Any]:
    lines = [ln.rstrip() for ln in text.splitlines()]
    non_empty = [ln.strip() for ln in lines if ln.strip()]
    title = _labelled(text, "cargo", "vaga", "posição", "título", "title")
    if not title and non_empty and len(non_empty[0]) <= 100 and not _heading(non_empty[0]):
        title = _BULLET.sub("", non_empty[0])

    company = _labelled(text, "empresa", "company", "contratante")
    location = _labelled(text, "local", "localização", "localidade", "location", "cidade")
    if not location:
        m = _CITY_UF.search(text)
        location = f"{m.group(1)}, {m.group(2)}" if m else None
    salary = _labelled(text, "salário", "salario", "remuneração", "faixa salarial", "salary")
    if not salary:
        m = re.search(r"R\$\s?[\d.,]+(?:\s*(?:a|-|–|até)\s*R\$\s?[\d.,]+)?(?:\s*/\s*mês)?", text)
        salary = m.group(0) if m else None

    section: str | None = None
    requirements: list[dict[str, Any]] = []
    responsibilities: list[str] = []
    for raw in lines:
        if not raw.strip():
            continue
        heading = _heading(raw)
        if heading:
            section = heading
            continue
        body = _BULLET.sub("", raw).strip()
        if section in {"mandatory", "preferred", "bonus"}:
            priority = section
            if (
                re.search(r"\b(desejável|diferencial|plus)\b", body, re.I)
                and section == "mandatory"
            ):
                priority = "preferred"
            requirements.append(
                {
                    "requirement": body[:300],
                    "category": _category(body),
                    "priority": priority,
                    "is_eliminatory": bool(_ELIMINATORY.search(body)),
                    "evidence": body[:200],
                }
            )
        elif section == "responsibilities":
            responsibilities.append(body)

    mandatory_text = " ".join(
        r["requirement"] for r in requirements if r["priority"] == "mandatory"
    )
    preferred_text = " ".join(
        r["requirement"] for r in requirements if r["priority"] != "mandatory"
    )
    keywords: list[dict[str, Any]] = []
    for term, category in KNOWN_TERMS.items():
        pattern = _term_regex(term)
        found = pattern.findall(text)
        if not found or any(k["term"].lower() == found[0].lower() for k in keywords):
            continue
        exact = found[0]
        evidence = next((ln.strip() for ln in non_empty if pattern.search(ln)), "")[:200]
        if pattern.search(mandatory_text) or (title and pattern.search(title)) or len(found) >= 2:
            importance = "high"
        elif pattern.search(preferred_text):
            importance = "medium"
        else:
            importance = "low"
        keywords.append(
            {
                "term": exact,
                "variants": ["Amazon Web Services"] if exact.upper() == "AWS" else [],
                "category": category,
                "importance": importance,
                "occurrences": len(found),
                "evidence": evidence,
            }
        )
    if title:
        keywords.append(
            {
                "term": title,
                "variants": [],
                "category": "job_title",
                "importance": "high",
                "occurrences": 1,
                "evidence": title,
            }
        )

    return {
        "title": title,
        "company": company,
        "seniority": _first(SENIORITY, title or "", text),
        "work_mode": _first(WORK_MODE, text),
        "location": location,
        "salary": salary,
        "posted_at": None,
        "requirements": requirements,
        "responsibilities": responsibilities,
        "sector": None,
        "red_flags": [],
        "ats_keywords": keywords,
        "job_title_variants": [],
        "description_completeness": "full" if requirements and len(text) > 400 else "partial",
    }

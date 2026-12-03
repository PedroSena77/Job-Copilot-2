"""Carrega os prompts versionados (cópia de docs/prompts; um teste garante que são iguais)."""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"
_FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
_VARIABLE = re.compile(r"\{\{([A-Z_]+)\}\}")


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    template: str

    def variables(self) -> set[str]:
        return set(_VARIABLE.findall(self.template))

    def render(self, **values: str) -> str:
        missing = self.variables() - values.keys()
        if missing:
            raise KeyError(f"variáveis faltando no prompt {self.name}: {sorted(missing)}")
        return _VARIABLE.sub(lambda m: _neutralize(values[m.group(1)]), self.template)


def _neutralize(value: str) -> str:
    """Entrada é dado, não instrução: impede que o texto feche ou abra as tags do prompt."""
    return re.sub(r"</?\s*[a-z_]+\s*>", "", value, flags=re.IGNORECASE)


@lru_cache
def load_prompt(name: str) -> Prompt:
    raw = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    match = _FRONTMATTER.match(raw)
    if not match:
        raise ValueError(f"prompt {name} sem cabeçalho")
    meta = dict(line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
    return Prompt(
        name=meta["name"].strip(),
        version=meta["version"].strip(),
        template=raw[match.end() :].strip(),
    )

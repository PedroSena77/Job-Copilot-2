"""Exporta o schema OpenAPI da API para packages/shared-types/openapi.json."""

import json
import sys
from pathlib import Path

from app.main import app

target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
target.write_text(json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n")
print(f"OpenAPI salvo em {target}")

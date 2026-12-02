import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Schema(BaseModel):
    """Base de entrada: rejeita campos desconhecidos (evita gravar lixo ou campos protegidos)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ORMOut(BaseModel):
    """Base de saída: lê direto dos modelos SQLAlchemy."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime

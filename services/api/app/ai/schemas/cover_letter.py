"""Formato de saída do prompt cover-letter (docs/prompts/cover-letter.md)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class LetterSentence(_Out):
    text: str
    kind: Literal["fact", "connective"] = "fact"
    source_resume_item_ids: list[str] = Field(default_factory=list)


class Paragraph(_Out):
    sentences: list[LetterSentence] = Field(default_factory=list)


class CoverLetterOutput(_Out):
    paragraphs: list[Paragraph] = Field(default_factory=list)
    needs_user_input: list[str] = Field(default_factory=list)

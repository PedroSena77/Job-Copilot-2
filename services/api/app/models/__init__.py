"""Todos os modelos, importados aqui para o Alembic enxergar o metadata completo."""

from app.models.analysis import Match, MatchAssessmentSource, MatchRequirementAssessment
from app.models.auth import AuthSession, EmailToken
from app.models.discovery import (
    AlertInbox,
    BoardJob,
    CompanyBoard,
    CompanyFollow,
    ConnectorRun,
    DiscoveredJob,
    InboundAlertMessage,
    SavedSearch,
)
from app.models.identity import (
    AccountDeletion,
    Consent,
    CVContact,
    OAuthAccount,
    Profile,
    User,
)
from app.models.jobs import Job, JobRequirement
from app.models.materials import (
    CoverLetter,
    Export,
    TailoredChangeSource,
    TailoredResume,
    TailoredResumeChange,
)
from app.models.observability import AIRun
from app.models.pipeline import Application, ApplicationEvent, Notification
from app.models.resumes import Resume, ResumeItem

# Tabelas globais (sem dados pessoais): não são afetadas pela exclusão de um usuário.
GLOBAL_TABLES = frozenset({"company_boards", "board_jobs", "account_deletions"})

__all__ = [
    "GLOBAL_TABLES",
    "AIRun",
    "AccountDeletion",
    "AlertInbox",
    "Application",
    "ApplicationEvent",
    "AuthSession",
    "BoardJob",
    "CVContact",
    "CompanyBoard",
    "CompanyFollow",
    "ConnectorRun",
    "Consent",
    "CoverLetter",
    "DiscoveredJob",
    "EmailToken",
    "Export",
    "InboundAlertMessage",
    "Job",
    "JobRequirement",
    "Match",
    "MatchAssessmentSource",
    "MatchRequirementAssessment",
    "Notification",
    "OAuthAccount",
    "Profile",
    "Resume",
    "ResumeItem",
    "SavedSearch",
    "TailoredChangeSource",
    "TailoredResume",
    "TailoredResumeChange",
    "User",
]

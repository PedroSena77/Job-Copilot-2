"""Valores permitidos dos campos de status/tipo (docs/data-model.md).

Usados nas CHECK constraints do banco e nos schemas Pydantic: uma única fonte de verdade.
Valores em inglês; rótulos em português ficam no front.
"""

from enum import StrEnum


class OAuthProvider(StrEnum):
    GOOGLE = "google"
    GITHUB = "github"


class ConsentPurpose(StrEnum):
    TERMS = "terms"
    AI_PROCESSING = "ai_processing"
    JOB_DISCOVERY = "job_discovery"
    EMAIL_ALERTS = "email_alerts"
    EMAIL_NOTIFICATIONS = "email_notifications"
    MODEL_TRAINING = "model_training"


class Seniority(StrEnum):
    INTERNSHIP = "internship"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    SPECIALIST = "specialist"
    LEADERSHIP = "leadership"


class WorkMode(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"


class ResumeStatus(StrEnum):
    UPLOADED = "uploaded"
    PARSING = "parsing"
    NEEDS_REVIEW = "needs_review"
    READY = "ready"
    FAILED = "failed"


class ResumeItemType(StrEnum):
    SUMMARY = "summary"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    SKILL = "skill"
    CERTIFICATION = "certification"
    PROJECT = "project"
    LANGUAGE = "language"


class ResumeItemOrigin(StrEnum):
    EXTRACTED = "extracted"
    USER = "user"


class SearchFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"


class AggregatorSource(StrEnum):
    JOOBLE = "jooble"
    ADZUNA = "adzuna"


class ATS(StrEnum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"


class BoardDiscoveredVia(StrEnum):
    SEED = "seed"
    AGGREGATOR_LINK = "aggregator_link"
    ALERT_LINK = "alert_link"
    MANUAL_URL = "manual_url"
    USER_FOLLOW = "user_follow"


class BoardStatus(StrEnum):
    ACTIVE = "active"
    LOW_FREQUENCY = "low_frequency"
    INACTIVE = "inactive"
    INVALID = "invalid"


class AlertInboxStatus(StrEnum):
    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    REVOKED = "revoked"


class EmailAuthResult(StrEnum):
    PASS = "pass"  # noqa: S105 - resultado de DKIM/ARC, não é senha
    FAIL = "fail"


class InboundMessageStatus(StrEnum):
    PARSED = "parsed"
    PARSED_LOW_CONFIDENCE = "parsed_low_confidence"
    REJECTED_SENDER = "rejected_sender"
    REJECTED_AUTH = "rejected_auth"
    PARSE_FAILED = "parse_failed"
    RATE_LIMITED = "rate_limited"


class DiscoverySource(StrEnum):
    JOOBLE = "jooble"
    ADZUNA = "adzuna"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    EMAIL_ALERT = "email_alert"


class DiscoveredJobStatus(StrEnum):
    NEW = "new"
    DISMISSED = "dismissed"
    IMPORTED = "imported"
    EXPIRED = "expired"


class ConnectorRunStatus(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    RATE_LIMITED = "rate_limited"
    ERROR = "error"


class JobSource(StrEnum):
    MANUAL_TEXT = "manual_text"
    MANUAL_FILE = "manual_file"
    MANUAL_URL = "manual_url"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    JOOBLE = "jooble"
    ADZUNA = "adzuna"
    EMAIL_ALERT = "email_alert"


class DescriptionCompleteness(StrEnum):
    FULL = "full"
    PARTIAL = "partial"


class ExtractionStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class RequirementCategory(StrEnum):
    SKILL = "skill"
    TOOL = "tool"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    LANGUAGE = "language"
    LOCATION = "location"
    SOFT_SKILL = "soft_skill"


class RequirementPriority(StrEnum):
    MANDATORY = "mandatory"
    PREFERRED = "preferred"
    BONUS = "bonus"


class AssessmentStatus(StrEnum):
    EVIDENCED = "evidenced"
    PARTIAL = "partial"
    MISSING = "missing"
    NOT_ASSESSABLE = "not_assessable"


class TailoredResumeStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    EXPORTED = "exported"


class ResumeSection(StrEnum):
    HEADLINE = "headline"
    SUMMARY = "summary"
    EXPERIENCE = "experience"
    SKILLS = "skills"
    PROJECTS = "projects"


class ChangeType(StrEnum):
    REWRITE = "rewrite"
    REORDER = "reorder"
    KEEP = "keep"
    REMOVE = "remove"
    NEEDS_USER_INPUT = "needs_user_input"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    EDITED = "edited"
    REJECTED = "rejected"


class CoverLetterStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    EXPORTED = "exported"


class ExportFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"


class ApplicationStatus(StrEnum):
    DISCOVERED = "discovered"
    ANALYZED = "analyzed"
    PREPARED = "prepared"
    APPLIED = "applied"
    RESPONSE = "response"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ApplicationEventType(StrEnum):
    STATUS_CHANGED = "status_changed"
    NOTE = "note"
    FOLLOW_UP_SCHEDULED = "follow_up_scheduled"
    FOLLOW_UP_DONE = "follow_up_done"
    INTERVIEW_SCHEDULED = "interview_scheduled"


class NotificationType(StrEnum):
    DISCOVERY_DIGEST = "discovery_digest"
    FOLLOW_UP_DUE = "follow_up_due"
    AI_BUDGET_WARNING = "ai_budget_warning"


class NotificationChannel(StrEnum):
    IN_APP = "in_app"
    EMAIL = "email"


class AIPurpose(StrEnum):
    EXTRACT_RESUME = "extract_resume"
    EXTRACT_JOB = "extract_job"
    MATCH = "match"
    TAILOR_RESUME = "tailor_resume"
    COVER_LETTER = "cover_letter"


class AIRunStatus(StrEnum):
    OK = "ok"
    INVALID_OUTPUT = "invalid_output"
    PROVIDER_ERROR = "provider_error"
    BUDGET_EXCEEDED = "budget_exceeded"


class EmailTokenPurpose(StrEnum):
    VERIFY_EMAIL = "verify_email"
    RESET_PASSWORD = "reset_password"  # noqa: S105 - finalidade do token, não é senha

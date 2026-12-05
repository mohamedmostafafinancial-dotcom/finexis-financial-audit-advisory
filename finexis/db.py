import json, os
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy import (create_engine, Column, String, Integer, Boolean, Text, ForeignKey, Index, Numeric, event)
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.types import TypeDecorator

Base = declarative_base()

class Money(TypeDecorator):
    """Exact decimals everywhere: NUMERIC on PostgreSQL, decimal string on SQLite (SQLite NUMERIC would use floats)."""
    impl = String(48)
    cache_ok = True
    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(Numeric(24, 4)) if dialect.name == "postgresql" else dialect.type_descriptor(String(48))
    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        v = Decimal(str(value))
        return v if dialect.name == "postgresql" else format(v, "f")
    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(str(value))

class JSONText(TypeDecorator):
    impl = Text
    cache_ok = True
    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(value, default=lambda o: str(o), ensure_ascii=False)
    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(value)

def now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)

def uid():
    import uuid
    return uuid.uuid4().hex

class Tenant(Base):
    __tablename__ = "tenants"
    id = Column(String(32), primary_key=True, default=uid)
    name = Column(String(200), nullable=False)
    created_at = Column(String(32), default=lambda: now().isoformat())

class User(Base):
    __tablename__ = "users"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False)
    email = Column(String(200), nullable=False, unique=True)
    name = Column(String(200), nullable=False)
    role = Column(String(40), nullable=False)
    client_id = Column(String(32), nullable=True)           # set for client users: hard scope
    password_hash = Column(String(300), nullable=False)
    mfa_secret_enc = Column(Text)
    mfa_enabled = Column(Boolean, default=False)
    active = Column(Boolean, default=True)
    failed_logins = Column(Integer, default=0)
    locked_until = Column(String(32))
    lang = Column(String(5), default="ar")
    created_at = Column(String(32), default=lambda: now().isoformat())

class Session(Base):
    __tablename__ = "sessions"
    id = Column(String(32), primary_key=True, default=uid)
    user_id = Column(String(32), ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(String(32))
    expires_at = Column(String(32))
    mfa_pending = Column(Boolean, default=False)
    revoked = Column(Boolean, default=False)

class Client(Base):
    __tablename__ = "clients"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    name_en = Column(String(200), nullable=False)
    name_ar = Column(String(200))
    legal_form = Column(String(80))
    cr_number = Column(String(40))
    vat_number = Column(String(20))
    fiscal_year_end = Column(String(10), default="12-31")
    industry = Column(String(80))
    contact_name = Column(String(120))
    contact_email = Column(String(200))
    contact_phone = Column(String(40))
    currency = Column(String(3), default="SAR")
    is_demo = Column(Boolean, default=False)
    # v1.1.0 practice-management fields
    client_code = Column(String(20), index=True); country = Column(String(60)); city = Column(String(80)); zakat_number = Column(String(30))
    accounting_framework = Column(String(60)); accounting_software = Column(String(80)); address = Column(Text)
    ownership_structure = Column(Text); related_parties = Column(Text); previous_auditor = Column(String(200))
    risk_rating = Column(String(10), default="medium"); contacts = Column(JSONText); archived = Column(Boolean, default=False)
    created_at = Column(String(32), default=lambda: now().isoformat())

class Engagement(Base):
    __tablename__ = "engagements"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    type = Column(String(40), nullable=False)               # audit, due_diligence, valuation, feasibility, advisory, ...
    title = Column(String(300), nullable=False)
    period_start = Column(String(10)); period_end = Column(String(10))
    status = Column(String(20), default="planning")         # planning, fieldwork, review, completed
    risk_level = Column(String(10), default="medium")
    progress = Column(Integer, default=0)
    due_date = Column(String(10))
    team = Column(JSONText)                                  # [{name, role}]
    acceptance = Column(JSONText)                            # independence / conflict / letter / planning / materiality / risk
    # v1.1.0
    number = Column(String(30), index=True); service_category = Column(String(40)); partner_id = Column(String(32)); manager_id = Column(String(32))
    start_date = Column(String(10)); end_date = Column(String(10)); scope = Column(Text); contract_value = Column(Money)
    materiality = Column(Money); performance_materiality = Column(Money); deliverables = Column(JSONText); deadlines = Column(JSONText); archived = Column(Boolean, default=False)
    locked = Column(Boolean, default=False)                  # v1.2.0: final lock after completion; edits and reopening blocked without unlock event
    created_at = Column(String(32), default=lambda: now().isoformat())

class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    kind = Column(String(30), default="trial_balance")
    period_label = Column(String(40)); period_end = Column(String(10)); currency = Column(String(3), default="SAR")
    status = Column(String(20), default="pending_review")   # pending_review, approved, rejected
    document_id = Column(String(32)); created_by = Column(String(32)); approved_by = Column(String(32))
    validation = Column(JSONText)
    created_at = Column(String(32), default=lambda: now().isoformat())

class DatasetLine(Base):
    __tablename__ = "dataset_lines"
    id = Column(String(32), primary_key=True, default=uid)
    dataset_id = Column(String(32), ForeignKey("datasets.id"), nullable=False, index=True)
    tenant_id = Column(String(32), nullable=False, index=True)
    code = Column(String(40)); name = Column(String(300))
    debit = Column(Money, default=0); credit = Column(Money, default=0)
    category = Column(String(40)); mapping_confidence = Column(String(10))
    source_document_id = Column(String(32)); source_sheet = Column(String(120)); source_row = Column(Integer)
    opening = Column(Money); mov_debit = Column(Money); mov_credit = Column(Money)   # v1.1.0 optional opening/movement columns

class Document(Base):
    __tablename__ = "documents"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    engagement_id = Column(String(32), index=True)
    filename = Column(String(300)); mime = Column(String(120)); size = Column(Integer); sha256 = Column(String(64), index=True)
    doc_class = Column(String(40)); storage_path = Column(String(400))
    uploaded_by = Column(String(32)); by_client = Column(Boolean, default=False)
    request_id = Column(String(32))
    extracted_text = Column(Text); extraction_note = Column(String(300))
    review_status = Column(String(20), default="pending"); review_note = Column(Text); reviewed_by = Column(String(32)); reviewed_at = Column(String(32))
    version = Column(Integer, default=1); version_of = Column(String(32), index=True); page_count = Column(Integer); ocr_lang = Column(String(20))
    created_at = Column(String(32), default=lambda: now().isoformat())

class Workpaper(Base):
    __tablename__ = "workpapers"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    kind = Column(String(40)); status = Column(String(20), default="draft")
    data = Column(JSONText)
    created_at = Column(String(32), default=lambda: now().isoformat())

class Finding(Base):
    __tablename__ = "findings"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    workpaper_id = Column(String(32))
    title = Column(String(300)); severity = Column(String(10), default="medium"); description = Column(Text)
    recommendation = Column(Text); status = Column(String(20), default="open")
    ref = Column(String(20)); account = Column(String(120)); condition = Column(Text); criteria = Column(Text); cause = Column(Text); effect = Column(Text)
    financial_impact = Column(Money); risk_rating = Column(String(10)); management_response = Column(Text); responsible = Column(String(120)); deadline = Column(String(10))
    created_at = Column(String(32), default=lambda: now().isoformat())

class ModelRun(Base):
    __tablename__ = "model_runs"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    engagement_id = Column(String(32))
    kind = Column(String(60), nullable=False, index=True)
    name = Column(String(200)); inputs = Column(JSONText); outputs = Column(JSONText); trace = Column(JSONText)
    status = Column(String(20), default="draft")             # draft, approved
    created_by = Column(String(32)); approved_by = Column(String(32))
    created_at = Column(String(32), default=lambda: now().isoformat())

class Risk(Base):
    __tablename__ = "risks"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    ref = Column(String(20)); title = Column(String(300)); category = Column(String(60))
    likelihood = Column(Integer); impact = Column(Integer); owner = Column(String(120)); status = Column(String(20), default="open")
    mitigation = Column(Text)
    created_at = Column(String(32), default=lambda: now().isoformat())

class Control(Base):
    __tablename__ = "controls"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    ref = Column(String(20)); name = Column(String(300)); risk_ref = Column(String(20)); control_type = Column(String(30))
    frequency = Column(String(20)); coso_component = Column(String(40)); owner = Column(String(120))
    sample_size = Column(Integer); exceptions = Column(Integer); effectiveness = Column(String(30), default="untested")
    created_at = Column(String(32), default=lambda: now().isoformat())

class InfoRequest(Base):
    __tablename__ = "info_requests"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    engagement_id = Column(String(32))
    title = Column(String(300)); description = Column(Text); kind = Column(String(20), default="document")  # document | query
    status = Column(String(20), default="open")             # open, submitted, accepted, needs_more
    due_date = Column(String(10)); response = Column(Text); document_id = Column(String(32)); reviewer_note = Column(Text)
    created_by = Column(String(32)); created_at = Column(String(32), default=lambda: now().isoformat())

class Deliverable(Base):
    __tablename__ = "deliverables"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    engagement_id = Column(String(32))
    title = Column(String(300)); report_kind = Column(String(60)); lang = Column(String(5), default="ar")
    status = Column(String(20), default="draft")            # draft, approved
    files = Column(JSONText)                                # {pdf: path, docx: path, xlsx: path}
    created_by = Column(String(32)); approved_by = Column(String(32))
    created_at = Column(String(32), default=lambda: now().isoformat())

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(String(32), index=True)
    user_id = Column(String(32)); ts = Column(String(32))
    action = Column(String(80)); entity_type = Column(String(40)); entity_id = Column(String(40))
    detail = Column(JSONText)
    prev_hash = Column(String(64)); hash = Column(String(64))

class Rate(TypeDecorator):
    """FX rate: 8 decimal places, exact."""
    impl = String(48)
    cache_ok = True
    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(Numeric(24, 8)) if dialect.name == "postgresql" else dialect.type_descriptor(String(48))
    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        v = Decimal(str(value))
        return v if dialect.name == "postgresql" else format(v, "f")
    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(str(value))

# ---------------------------------------------------------------- v1.1.0 audit practice models
class EngagementStage(Base):
    __tablename__ = "engagement_stages"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    seq = Column(Integer, nullable=False); key = Column(String(40), nullable=False)
    status = Column(String(20), default="pending")          # pending, in_progress, submitted, approved, returned
    assigned_user_id = Column(String(32)); reviewer_id = Column(String(32)); due_date = Column(String(10))
    documents = Column(JSONText); updated_at = Column(String(32))

class WorkingPaper(Base):
    __tablename__ = "working_papers"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), ForeignKey("tenants.id"), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    ref_letter = Column(String(2), nullable=False); number = Column(String(20), index=True); title = Column(String(300))
    status = Column(String(20), default="draft")            # draft, submitted, in_review, approved, returned, rejected
    locked = Column(Boolean, default=False); version = Column(Integer, default=1)
    account_ref = Column(String(120)); opening = Column(Money); debit = Column(Money); credit = Column(Money); closing = Column(Money)
    objectives = Column(Text); risk_assessment = Column(Text); procedures = Column(Text); sample_details = Column(Text)
    evidence_refs = Column(JSONText); findings_text = Column(Text); conclusion = Column(Text)
    preparer_id = Column(String(32)); reviewer_id = Column(String(32)); approval_level = Column(Integer, default=0); required_levels = Column(JSONText)
    created_at = Column(String(32), default=lambda: now().isoformat()); updated_at = Column(String(32))

class WorkingPaperVersion(Base):
    __tablename__ = "working_paper_versions"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    wp_id = Column(String(32), ForeignKey("working_papers.id"), nullable=False, index=True)
    version = Column(Integer, nullable=False); snapshot = Column(JSONText); saved_by = Column(String(32)); saved_at = Column(String(32)); note = Column(String(200))

class Comment(Base):
    __tablename__ = "comments"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    entity_type = Column(String(30), nullable=False, index=True); entity_id = Column(String(32), nullable=False, index=True)
    kind = Column(String(20), default="comment")            # comment | review_note
    user_id = Column(String(32)); body = Column(Text); resolved = Column(Boolean, default=False); created_at = Column(String(32), default=lambda: now().isoformat())

class ApprovalEvent(Base):
    __tablename__ = "approval_events"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    entity_type = Column(String(30), nullable=False, index=True); entity_id = Column(String(32), nullable=False, index=True)
    action = Column(String(20), nullable=False); level = Column(Integer); user_id = Column(String(32)); user_role = Column(String(40))
    reason = Column(Text); version = Column(Integer); ts = Column(String(32), default=lambda: now().isoformat())

class EvidenceLink(Base):
    __tablename__ = "evidence_links"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    document_id = Column(String(32), ForeignKey("documents.id"), nullable=False, index=True)
    link_type = Column(String(20), nullable=False)          # account | procedure | finding | workpaper | stage
    link_ref = Column(String(120), nullable=False); note = Column(String(300)); created_by = Column(String(32)); created_at = Column(String(32), default=lambda: now().isoformat())

class ExtractedField(Base):
    __tablename__ = "extracted_fields"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    document_id = Column(String(32), ForeignKey("documents.id"), nullable=False, index=True)
    field = Column(String(40)); value = Column(Text); confidence = Column(Integer); page = Column(Integer)
    status = Column(String(12), default="unverified")       # unverified | verified | rejected
    verified_value = Column(Text); verified_by = Column(String(32)); verified_at = Column(String(32))

class SamplingRun(Base):
    __tablename__ = "sampling_runs"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    name = Column(String(200)); method = Column(String(20)); seed = Column(Integer); params = Column(JSONText); population = Column(JSONText)
    population_hash = Column(String(64)); result = Column(JSONText); evaluation = Column(JSONText); created_by = Column(String(32)); created_at = Column(String(32), default=lambda: now().isoformat())

class AdjustingEntry(Base):
    __tablename__ = "adjusting_entries"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    engagement_id = Column(String(32), ForeignKey("engagements.id"), nullable=False, index=True)
    ref = Column(String(20)); description = Column(Text); debit_account = Column(String(120)); credit_account = Column(String(120)); amount = Column(Money)
    evidence_document_id = Column(String(32)); finding_id = Column(String(32))
    status = Column(String(20), default="proposed")         # proposed, submitted, approved, rejected
    classification = Column(String(20), default="adjusted") # adjusted | unadjusted (passed) | waived
    posting_status = Column(String(24), default="not_posted")  # not_posted | posted_to_audit_schedule  (never an external system)
    created_by = Column(String(32)); approved_by = Column(String(32)); created_at = Column(String(32), default=lambda: now().isoformat())

class AccountMap(Base):
    __tablename__ = "account_maps"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    code = Column(String(40), nullable=False); category = Column(String(40), nullable=False); fs_caption = Column(String(200))
    created_by = Column(String(32))

class FxRate(Base):
    __tablename__ = "fx_rates"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    rate_date = Column(String(10), nullable=False, index=True); base = Column(String(3), nullable=False); quote = Column(String(3), nullable=False)
    rate = Column(Rate, nullable=False)                      # 1 base = rate quote
    source = Column(String(200), nullable=False); created_by = Column(String(32)); created_at = Column(String(32), default=lambda: now().isoformat())

class Message(Base):
    __tablename__ = "messages"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    client_id = Column(String(32), ForeignKey("clients.id"), nullable=False, index=True)
    engagement_id = Column(String(32)); sender_id = Column(String(32)); sender_role = Column(String(40)); body = Column(Text); created_at = Column(String(32), default=lambda: now().isoformat())

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), nullable=False, index=True)
    user_id = Column(String(32), index=True); client_id = Column(String(32)); text = Column(String(400)); read = Column(Boolean, default=False)
    created_at = Column(String(32), default=lambda: now().isoformat())

class SchemaMigration(Base):
    __tablename__ = "schema_migrations"
    version = Column(String(40), primary_key=True)
    applied_at = Column(String(32))

# ---------------------------------------------------------------- v1.2.0 production-readiness models
class BackupRecord(Base):
    """One row per backup operation (manual or scheduled, success or failure)."""
    __tablename__ = "backup_records"
    id = Column(String(32), primary_key=True, default=uid)
    created_at = Column(String(32), default=lambda: now().isoformat(), index=True)
    created_by = Column(String(64))                            # user id, "scheduler" or "system"
    kind = Column(String(20), default="manual")               # manual | scheduled
    dialect = Column(String(20))                              # sqlite | postgresql
    path = Column(String(400)); size = Column(Integer); sha256 = Column(String(64))
    encrypted = Column(Boolean, default=False)
    status = Column(String(10), default="ok")                 # ok | failed
    error = Column(Text)

class LoginAttempt(Base):
    """Every login attempt (success or failure) for rate limiting and security review."""
    __tablename__ = "login_attempts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    ts = Column(String(32), default=lambda: now().isoformat(), index=True)
    email = Column(String(200), index=True)
    ip = Column(String(64), index=True)
    success = Column(Boolean, default=False)
    tenant_id = Column(String(32))

class SystemSetting(Base):
    """Server-wide tunables editable from the admin UI (login-protection limits, AI consent, ...)."""
    __tablename__ = "system_settings"
    key = Column(String(60), primary_key=True)
    value = Column(Text)
    updated_by = Column(String(32)); updated_at = Column(String(32))

class MfaRecoveryCode(Base):
    """One-time MFA recovery codes, stored as SHA-256 hashes, single use."""
    __tablename__ = "mfa_recovery_codes"
    id = Column(String(32), primary_key=True, default=uid)
    user_id = Column(String(32), ForeignKey("users.id"), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(String(32), default=lambda: now().isoformat())

class AiUsage(Base):
    """AI provider usage log: tokens, cost estimate, status, per request."""
    __tablename__ = "ai_usage"
    id = Column(String(32), primary_key=True, default=uid)
    ts = Column(String(32), default=lambda: now().isoformat(), index=True)
    tenant_id = Column(String(32), index=True); user_id = Column(String(32))
    provider = Column(String(40)); kind = Column(String(60))
    prompt_tokens = Column(Integer); completion_tokens = Column(Integer)
    cost_usd = Column(Numeric(12, 6))
    status = Column(String(20), default="ok")                 # ok | offline | error | refused
    error = Column(Text)

# ---------------------------------------------------------------- v1.2.1 email + password reset models
class EmailQueue(Base):
    """Durable outbound email queue. Status: queued (never sent), sent (SMTP accepted it), failed (retries exhausted),
    suppressed (user preference or duplicate). 'sent' means the SMTP server accepted the message; end-to-end delivery
    is only confirmed by the provider and is never claimed without it."""
    __tablename__ = "email_queue"
    id = Column(String(32), primary_key=True, default=uid)
    tenant_id = Column(String(32), index=True)
    user_id = Column(String(32), index=True)
    event = Column(String(60)); template = Column(String(60)); locale = Column(String(5), default="ar")
    to_email = Column(String(200), nullable=False); to_name = Column(String(200))
    subject = Column(String(300)); body_html = Column(Text); body_text = Column(Text)
    dedupe_key = Column(String(120), unique=True)
    status = Column(String(20), default="queued", index=True)
    attempts = Column(Integer, default=0); max_attempts = Column(Integer, default=5)
    last_error = Column(Text); next_retry_at = Column(String(32), index=True)
    created_at = Column(String(32), default=lambda: now().isoformat()); sent_at = Column(String(32))

class NotificationPreference(Base):
    """Per-user email notification preferences. Transactional security mail (password reset, security alerts) always sends."""
    __tablename__ = "notification_preferences"
    user_id = Column(String(32), ForeignKey("users.id"), primary_key=True)
    tenant_id = Column(String(32), index=True)
    email_enabled = Column(Boolean, default=True)
    events = Column(JSONText)                      # optional list of event names to receive; null = all
    locale = Column(String(5), default="ar")
    updated_at = Column(String(32))

class PasswordResetToken(Base):
    """Self-service password reset tokens: SHA-256 hashed at rest, 30-minute expiry, single use."""
    __tablename__ = "password_reset_tokens"
    id = Column(String(32), primary_key=True, default=uid)
    user_id = Column(String(32), ForeignKey("users.id"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(String(32), default=lambda: now().isoformat())
    expires_at = Column(String(32), index=True)
    used = Column(Boolean, default=False); used_at = Column(String(32)); ip = Column(String(64))

def make_engine(url):
    if url.startswith("sqlite"):
        path = url.replace("sqlite:///", "", 1)
        if path and path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        eng = create_engine(url, connect_args={"check_same_thread": False})
        @event.listens_for(eng, "connect")
        def _fk(dbapi_con, rec):
            dbapi_con.execute("PRAGMA foreign_keys=ON")
        return eng
    return create_engine(url, pool_pre_ping=True)

def make_sessionmaker(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)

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

class SchemaMigration(Base):
    __tablename__ = "schema_migrations"
    version = Column(String(40), primary_key=True)
    applied_at = Column(String(32))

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

"""Versioned documents and alert rules / acknowledgements."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import UTCDateTime
from .base import ArchivableMixin, AuditedMixin, Base, IdType, code_column, id_column, user_fk

DOC_TYPES = ("REPORT", "SPECIFICATION", "CONTRACT", "TEST_REPORT", "MANUAL", "CERTIFICATE", "CORRESPONDENCE",
             "PRESENTATION", "DATASHEET", "OTHER",
             # attached scans with a fixed place on a page (document_service.SLOTS)
             "GOLDEN_TRIAL", "DIRECTIVE_LETTER", "OFFICIAL_TRIAL_FORM", "INVESTIGATION", "CAPABILITY_DEED",
             "LIVE_DEMO_REPORT",
             # the library (entity LIBRARY): the culture references, and the files of Studies, Acquisition (plan,
             # mechanism) and Concept of use (USER_GUIDE) entries (LibraryEntry)
             "REFERENCE", "USER_GUIDE", "ACQUISITION_PLAN", "STUDY", "ACQ_MECHANISM",
             # the files of a unit's Key models and Budget tabs (PDF, Word or Excel; entity CAPABILITY_UNIT)
             "UNIT_KEY_MODELS", "UNIT_BUDGET",
             # the «attachment» cells of a unit capability's acquisition plan (slots) and its pictures (PNG or JPEG;
             # entity UNIT_CAPABILITY)
             "UCAP_PUBLIC_OPINION", "UCAP_GOLDEN_SAMPLE", "UCAP_TRIAL_FORM", "UCAP_TRIAL_REPORT", "UCAP_DIRECTIVES",
             "UCAP_HANDOVER", "UCAP_PHOTO")
DOC_ENTITIES = ("CAPABILITY_MODEL", "ASSET", "PROJECT", "TEST_EVENT", "MAINTENANCE_ORDER", "ORGANIZATION", "CONTRACT",
                "CAPABILITY_REQUIREMENT", "GOLDEN_SAMPLE_TRIAL", "LIBRARY",
                # attachments chosen in their add forms (owner, 10 Dec 2026)
                "MILESTONE", "RISK", "ISSUE", "DEVELOPMENT_OPPORTUNITY",
                # Unit abilities (owner, 10 Dec 2026) and a capability being added to a unit (14 Dec 2026)
                "CAPABILITY_UNIT", "UNIT_CAPABILITY")
# The kinds a person picks for a document of a record (+ Document, the attachments of an add form): not the slots'
# scans nor the library's kinds, which have their own place.
GENERAL_DOC_TYPES = DOC_TYPES[:10]
# The files of a unit's tabs: PDF, Word or Excel only (owner: "import attachments as excel, pdf and word").
UNIT_DOC_TYPES = ("UNIT_KEY_MODELS", "UNIT_BUDGET")
# A unit capability's acquisition plan: its «attachment» cells (document_service.SLOTS) and its pictures (PNG or JPEG).
UCAP_PHOTO = "UCAP_PHOTO"
UCAP_DOC_TYPES = ("UCAP_PUBLIC_OPINION", "UCAP_GOLDEN_SAMPLE", "UCAP_TRIAL_FORM", "UCAP_TRIAL_REPORT",
                  "UCAP_DIRECTIVES", "UCAP_HANDOVER", UCAP_PHOTO)
# The library is not a record: its documents use entity LIBRARY with this fixed id.
LIBRARY_ID = 1
LIBRARY_TYPES = ("REFERENCE", "USER_GUIDE", "ACQUISITION_PLAN", "STUDY", "ACQ_MECHANISM")
# Library kinds that belong to an entry of Studies, Acquisition or Concept of use: added only through those pages
# (services/library_service.py), never as a loose document.
ENTRY_DOC_TYPES = ("USER_GUIDE", "ACQUISITION_PLAN", "STUDY", "ACQ_MECHANISM")


class Document(AuditedMixin, ArchivableMixin, Base):
    __tablename__ = "document"

    id: Mapped[int] = id_column("document_seq")
    code: Mapped[str] = code_column()
    title_en: Mapped[str] = mapped_column(String(200), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    entity_id: Mapped[int] = mapped_column(IdType, nullable=False)
    department_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("department.id"))
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Deleted (owner, 10 Dec 2026): archived too, so every list leaves it out, and never found again by its address;
    # the row and its files stay for the audit history.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deleted_by: Mapped[int | None] = user_fk(nullable=True)


class LibraryEntry(AuditedMixin, ArchivableMixin, Base):
    """An entry of Studies, Acquisition (plan, mechanism) or Concept of use (services/library_service.py): a Word or Excel
    file (document_id, a versioned library document) or a written paragraph (body_text), with an optional reference
    number; a concept-of-use entry may name the capability (model_id) it explains."""

    __tablename__ = "library_entry"

    id: Mapped[int] = id_column("library_entry_seq")
    code: Mapped[str] = code_column()
    section: Mapped[str] = mapped_column(String(30), nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    reference_no: Mapped[str | None] = mapped_column(String(100))
    model_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("capability_model.id"))
    body_text: Mapped[str | None] = mapped_column(Text)
    document_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("document.id"))
    # Deleted (owner, 8 Dec 2026): hidden for good from every list and address, the row kept for the audit history.
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deleted_by: Mapped[int | None] = user_fk(nullable=True)


class DocumentVersion(Base):
    __tablename__ = "document_version"

    id: Mapped[int] = id_column("document_version_seq")
    document_id: Mapped[int] = mapped_column(IdType, ForeignKey("document.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    uploaded_by: Mapped[int] = user_fk()


class DocumentVersionDeletion(Base):
    """An old file of a document that was deleted (owner, 10 Dec 2026): DOCUMENT_VERSION stays append-only, so the
    deletion is a row of its own (append-only too). The version is hidden from the document and never served again;
    the row and the audit history keep what it was and who deleted it."""

    __tablename__ = "document_version_deletion"

    id: Mapped[int] = id_column("document_version_deletion_seq")
    document_version_id: Mapped[int] = mapped_column(IdType, ForeignKey("document_version.id"), nullable=False,
                                                     unique=True)
    deleted_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    deleted_by: Mapped[int] = user_fk()
    reason: Mapped[str | None] = mapped_column(String(2000))


class AlertRule(AuditedMixin, Base):
    __tablename__ = "alert_rule"

    id: Mapped[int] = id_column("alert_rule_seq")
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    role_codes: Mapped[str] = mapped_column(String(500), nullable=False)
    is_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    days_ahead: Mapped[int | None] = mapped_column(Integer)

    @property
    def roles(self) -> list[str]:
        return [r for r in self.role_codes.split(",") if r]


class AlertAck(Base):
    __tablename__ = "alert_ack"

    alert_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    user_id: Mapped[int] = mapped_column(IdType, ForeignKey("app_user.id"), primary_key=True)
    acked_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)

"""Versioned documents attached to capabilities, assets, projects, tests, maintenance, suppliers and contracts.

A document is visible to whoever may see the record it is attached to (that record's department scope). Every upload
is a new, immutable version; the file's type is decided from its bytes, never from the name or the browser's claim.
Files are stored once per content under data/files/<sha256>."""
from __future__ import annotations

import hashlib
import re
import zipfile
from io import BytesIO
from pathlib import Path

from sqlalchemy import func, or_, select

from ..core.config import DATA_DIR
from ..core.clock import iso_utc
from ..exceptions import Conflict, NotFound, PayloadTooLarge, ValidationFailed
from ..models import (AppUser, Asset, CapabilityModel, CapabilityRequirement, CapabilityUnit, Contract, Department,
                      DevelopmentOpportunity, Document, DocumentVersion, GoldenSampleTrial, Issue, MaintenanceOrder,
                      Milestone, Organization, Project, Risk, TestEvent, UnitCapability)
from ..models.documents import (ENTRY_DOC_TYPES, GENERAL_DOC_TYPES, LIBRARY_ID, LIBRARY_TYPES, UCAP_DOC_TYPES,
                                UCAP_PHOTO, UNIT_DOC_TYPES, DocumentVersionDeletion, LibraryEntry)
from ..repositories import common as repo
from ..schemas.dto import record_meta, sid
from ..security.auth import ALL_DEPARTMENTS, PERM_EDIT_DOCUMENTS, department_scope, require_department_access
from . import audit_service, context, crud, lookup_service as lk

MAX_BYTES = 20 * 1024 * 1024


def files_dir() -> Path:
    """data/files (demo and Oracle); the test profile keeps its files apart."""
    return DATA_DIR / ("files-test" if context.settings().profile == "test" else "files")

_ENTITIES = {
    "CAPABILITY_MODEL": (CapabilityModel, lambda e: None, lambda e: (e.code, e.name_en, e.name_ar)),
    "ASSET": (Asset, lambda e: e.department_id, lambda e: (e.code, e.code, e.code)),
    "PROJECT": (Project, lambda e: e.department_id, lambda e: (e.code, e.name_en, e.name_ar)),
    "TEST_EVENT": (TestEvent, lambda e: e.department_id, lambda e: (e.code, e.title_en, e.title_ar)),
    "MAINTENANCE_ORDER": (MaintenanceOrder, lambda e: context.session().get(Asset, e.asset_id).department_id,
                          lambda e: (e.code, e.title_en, e.title_ar)),
    "ORGANIZATION": (Organization, lambda e: None, lambda e: (e.code, e.name_en, e.name_ar)),
    "CONTRACT": (Contract, lambda e: None, lambda e: (e.code, e.title_en, e.title_ar)),
    "CAPABILITY_REQUIREMENT": (CapabilityRequirement, lambda e: e.department_id, lambda e: (e.code, e.name_en, e.name_ar)),
    "GOLDEN_SAMPLE_TRIAL": (GoldenSampleTrial, lambda e: None, lambda e: (e.code, e.title_en, e.title_ar)),
    # A project's milestones, risks and issues are seen within the project's department; a development opportunity
    # (of a capability model) by everyone, like the models.
    "MILESTONE": (Milestone, lambda e: _project_department(e), lambda e: (_project_code(e), e.name_en, e.name_ar)),
    "RISK": (Risk, lambda e: _project_department(e), lambda e: (e.code, e.title_en[:200], e.title_ar[:200])),
    "ISSUE": (Issue, lambda e: _project_department(e), lambda e: (e.code, e.title_en[:200], e.title_ar[:200])),
    "DEVELOPMENT_OPPORTUNITY": (DevelopmentOpportunity, lambda e: None, lambda e: (e.code, e.title_en, e.title_ar)),
    # Unit abilities: the files of a unit's Key models and Budget tabs, seen by everyone like the units.
    "CAPABILITY_UNIT": (CapabilityUnit, lambda e: None, lambda e: (e.code, e.name_en, e.name_ar)),
    # A capability being added to a unit: the «attachment» cells of its acquisition plan and its pictures.
    "UNIT_CAPABILITY": (UnitCapability, lambda e: None, lambda e: (_unit_capability_code(e), e.title_en, e.title_ar)),
    # The culture library is not a record (entity id LIBRARY_ID); seen by everyone, like the capability models.
    "LIBRARY": (None, lambda e: None, lambda e: ("LIB", "Culture library", "مكتبة الثقافة")),
}
def _unit_capability_code(e):
    unit = context.session().get(CapabilityUnit, e.unit_id)
    return f"{unit.code if unit else '?'}/{e.id}"


def _project_department(e):
    project = context.session().get(Project, e.project_id)
    return project.department_id if project else None


def _project_code(e):
    project = context.session().get(Project, e.project_id)
    return project.code if project else "?"


_LIBRARY_LINKS = {"REFERENCE": "/culture/references", "USER_GUIDE": "/concept-of-use",
                  "ACQUISITION_PLAN": "/acquisition/plan", "ACQ_MECHANISM": "/acquisition/mechanism",
                  "STUDY": "/studies"}

# Scans with a fixed place on a record's page: entity type -> {document type: (English, Arabic) title}. One document
# per record and slot; each new scan is a new version of it (attach()).
SLOTS = {
    "GOLDEN_SAMPLE_TRIAL": {"GOLDEN_TRIAL": ("Trial", "التجربة"),
                            "DIRECTIVE_LETTER": ("Higher-level directive letter", "كتاب توجيه المستوى الأعلى"),
                            "OFFICIAL_TRIAL_FORM": ("Official trial form", "نموذج التجربة الرسمي")},
    "MAINTENANCE_ORDER": {"INVESTIGATION": ("Investigation board", "هيئة التحقيق")},
    "TEST_EVENT": {"CAPABILITY_DEED": ("Capability deed", "سند القدرة"),
                   "LIVE_DEMO_REPORT": ("Live demonstration report for inspection",
                                        "تقرير نموذج العرض الحي لغرض التفتيش")},
    # The red «attachment» cells of the owner's acquisition-plan table (14 Dec 2026): five in phase one, one in three.
    "UNIT_CAPABILITY": {"UCAP_PUBLIC_OPINION": ("Public opinion", "الرأي العام"),
                        "UCAP_GOLDEN_SAMPLE": ("Golden sample", "العينة الذهبية"),
                        "UCAP_TRIAL_FORM": ("Trial form", "نموذج التجربة"),
                        "UCAP_TRIAL_REPORT": ("Trial report", "تقرير التجربة"),
                        "UCAP_DIRECTIVES": ("Higher-level directives", "توجيهات المستوى الأعلى"),
                        "UCAP_HANDOVER": ("Receipt and handover form (beneficiary)",
                                          "نموذج الاستلام والتسليم (المستفيد)")},
}
# A record's documents are on its Documents tab (pages/record-documents.js); a milestone's, risk's or issue's on its
# project's tab of them; a development opportunity's on the development page; a unit's on its Key models or Budget
# tab. A callable takes the record and the document.
_LINKS = {"CAPABILITY_MODEL": "/models/{id}?tab=documents", "ASSET": "/assets/{id}?tab=documents",
          "PROJECT": "/projects/{id}?tab=documents", "TEST_EVENT": "/testing", "MAINTENANCE_ORDER": "/maintenance",
          "ORGANIZATION": "/settings", "CONTRACT": "/settings", "CAPABILITY_REQUIREMENT": "/requirements/{id}",
          "GOLDEN_SAMPLE_TRIAL": "/golden-samples", "DEVELOPMENT_OPPORTUNITY": "/development",
          "MILESTONE": lambda e, d: f"/projects/{e.project_id}?tab=milestones",
          "RISK": lambda e, d: f"/projects/{e.project_id}?tab=risks",
          "ISSUE": lambda e, d: f"/projects/{e.project_id}?tab=issues",
          "CAPABILITY_UNIT": lambda e, d: f"/units/{e.id}?tab={'budget' if d.doc_type == 'UNIT_BUDGET' else 'models'}",
          "UNIT_CAPABILITY": lambda e, d: f"/units/{e.unit_id}/capabilities/{e.id}"}


WORD_EXCEL = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "application/msword", "application/vnd.ms-excel")
# Older Word and Excel files (.doc, .xls): an OLE2 compound file. Accepted only where Word or Excel is asked for
# (Studies, Acquisition, Concept of use), the name saying which of the two it is.
_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def sniff(data: bytes, file_name: str, legacy_office: bool = False) -> str:
    """The content type from the bytes. Allowed: PDF, PNG, JPEG, Office (docx/xlsx/pptx) and UTF-8 text/CSV; with
    legacy_office also .doc and .xls."""
    if legacy_office and data.startswith(_OLE2):
        if file_name.lower().endswith(".doc"):
            return "application/msword"
        if file_name.lower().endswith(".xls"):
            return "application/vnd.ms-excel"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"PK\x03\x04"):
        try:
            names = set(zipfile.ZipFile(BytesIO(data)).namelist())
        except zipfile.BadZipFile:
            names = set()
        if "word/document.xml" in names:
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if "xl/workbook.xml" in names:
            return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if "ppt/presentation.xml" in names:
            return "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    if file_name.lower().endswith((".txt", ".csv")):
        try:
            text = data.decode("utf-8")
            if "\x00" not in text:
                return "text/csv" if file_name.lower().endswith(".csv") else "text/plain"
        except UnicodeDecodeError:
            pass
    raise ValidationFailed.field("file", "Only PDF, PNG, JPEG, Word, Excel, PowerPoint, text or CSV files can be added.")


def _target(entity_type: str, entity_id: int):
    spec = _ENTITIES.get(entity_type)
    if spec is None:
        raise ValidationFailed.field("entityType", "Documents cannot be attached to that kind of record.")
    model, dept_of, label = spec
    if model is None:  # the culture library
        if entity_id != LIBRARY_ID:
            raise ValidationFailed.field("entityId", "The record was not found.")
        return _Library(), None, label(None)
    entity = context.session().get(model, entity_id)
    if entity is None:
        raise ValidationFailed.field("entityId", "The record was not found.")
    return entity, dept_of(entity), label(entity)


def _not_deleted():
    """Versions without a deletion row (DOCUMENT_VERSION_DELETION): the ones still shown and served."""
    return DocumentVersion.id.not_in(select(DocumentVersionDeletion.document_version_id))


def _versions(doc: Document) -> list[DocumentVersion]:
    return list(context.session().scalars(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                                        _not_deleted())
                                          .order_by(DocumentVersion.version_no.desc())))


def document_dto(doc: Document, with_versions: bool = False) -> dict:
    session = context.session()
    model = _ENTITIES[doc.entity_type][0]
    entity = session.get(model, doc.entity_id) if model is not None else _Library()
    code, en, ar = _ENTITIES[doc.entity_type][2](entity) if entity else ("?", "?", "?")
    link = _LINKS.get(doc.entity_type, "/documents")
    if model is None:
        link = _LIBRARY_LINKS.get(doc.doc_type, "/culture/references")
    elif callable(link):
        link = link(entity, doc) if entity else "/documents"
    else:
        link = link.format(id=doc.entity_id)
    latest = session.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                          DocumentVersion.version_no == doc.current_version))
    uploader = session.get(AppUser, latest.uploaded_by) if latest else None
    out = {"id": sid(doc.id), "code": doc.code, "titleEn": doc.title_en, "titleAr": doc.title_ar, "docType": doc.doc_type,
           "linked": {"type": doc.entity_type, "id": sid(doc.entity_id), "code": code, "nameEn": en, "nameAr": ar,
                      "link": link},
           "department": lk.ref_id(Department, doc.department_id), "currentVersion": doc.current_version,
           "latest": {"fileName": latest.file_name, "contentType": latest.content_type, "sizeBytes": latest.size_bytes,
                      "uploadedAt": iso_utc(latest.uploaded_at), "uploadedBy": uploader.display_name if uploader else None}
           if latest else None,
           **record_meta(doc)}
    if with_versions:
        out["versions"] = [{"id": sid(v.id), "versionNo": v.version_no, "fileName": v.file_name,
                            "contentType": v.content_type, "sizeBytes": v.size_bytes, "note": v.note,
                            "uploadedAt": iso_utc(v.uploaded_at),
                            "uploadedBy": (session.get(AppUser, v.uploaded_by) or AppUser(display_name="?")).display_name}
                           for v in _versions(doc)]
    return out


def list_documents(actor, f: dict) -> dict:
    query = select(Document).where(Document.archived_at.is_(None))
    scope = department_scope(actor)
    if scope is not ALL_DEPARTMENTS:
        query = query.where(or_(Document.department_id.is_(None), Document.department_id.in_(sorted(scope) or [-1])))
    if f.get("q"):
        pattern = repo.like_pattern(f["q"])
        query = query.where(or_(func.lower(Document.code).like(pattern, escape="\\"),
                                func.lower(Document.title_en).like(pattern, escape="\\"),
                                func.lower(Document.title_ar).like(pattern, escape="\\")))
    if f.get("type"):
        query = query.where(Document.doc_type == f["type"])
    if f.get("entityType"):
        query = query.where(Document.entity_type == f["entityType"])
    if f.get("entityId"):
        query = query.where(Document.entity_id == f["entityId"])
    rows = list(context.session().scalars(query.order_by(Document.updated_at.desc(), Document.id.desc()).limit(500)))
    return {"items": [document_dto(d) for d in rows]}


def _load(actor, document_id: int, for_update: bool = False) -> Document:
    doc = repo.get(context.session(), Document, document_id, for_update=for_update)
    if doc is None or doc.deleted_at is not None or _of_deleted_entry(doc):
        raise NotFound(f"Document {document_id} was not found.")
    if doc.department_id is not None:
        require_department_access(actor, doc.department_id, f"Document {document_id} was not found.")
    return doc


def _of_deleted_entry(doc: Document) -> bool:
    """The file of a deleted Studies / Acquisition / Concept of use entry: kept for the audit history, never served."""
    return (doc.entity_type == "LIBRARY" and doc.doc_type in ENTRY_DOC_TYPES and context.session().scalar(
        select(LibraryEntry.id).where(LibraryEntry.document_id == doc.id, LibraryEntry.deleted_at.is_not(None))
        .limit(1)) is not None)


def get_document(actor, document_id: int) -> dict:
    return document_dto(_load(actor, document_id), with_versions=True)


def _store(data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()
    path = files_dir() / digest[:2] / digest
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)
    return digest


def _clean_name(name: str) -> str:
    name = Path(name or "file").name
    name = re.sub(r"[\x00-\x1f\\/:*?\"<>|]", "_", name).strip() or "file"
    return name[:200]


class _Library:
    """Stands for the culture library where a record would be."""
    id = LIBRARY_ID


def create_document(actor, data) -> dict:
    if (data.entity_type == "LIBRARY") != (data.doc_type in LIBRARY_TYPES):
        raise ValidationFailed.field("docType", "References, user guides and acquisition plans belong in the culture "
                                                "library, and only there.")
    if (data.doc_type in UNIT_DOC_TYPES) != (data.entity_type == "CAPABILITY_UNIT"):
        raise ValidationFailed.field("docType", "A unit's files are added on its Key models and Budget tabs.")
    if (data.doc_type in UCAP_DOC_TYPES) != (data.entity_type == "UNIT_CAPABILITY"):
        raise ValidationFailed.field("docType", "A unit capability's attachments and pictures are added on its "
                                                "acquisition plan.")
    if data.doc_type in ENTRY_DOC_TYPES:
        from ..security.auth import require_edit
        require_edit(actor, PERM_EDIT_DOCUMENTS)
        raise ValidationFailed.field("docType", "Studies, acquisition plans and mechanisms and concept-of-use files are "
                                                "added on their own pages.")
    entity, department_id, _ = _target(data.entity_type, data.entity_id)
    if department_id is not None:
        require_department_access(actor, department_id, "The record was not found.")
    crud.check_unique_code(Document, data.code)
    doc = Document(code=data.code, title_en=data.title_en, title_ar=data.title_ar, doc_type=data.doc_type,
                   entity_type=data.entity_type, entity_id=entity.id, department_id=department_id, current_version=0)
    crud.create(actor, doc, PERM_EDIT_DOCUMENTS, department_id)
    return get_document(actor, doc.id)


def add_version(actor, document_id: int, file_name: str, data: bytes, note: str | None) -> dict:
    doc = _load(actor, document_id, for_update=True)
    from ..security.auth import require_change, require_edit
    # The first file completes a document being added; a later one replaces what everyone sees, so it is a change
    # (records.change: a role that only adds and views cannot replace a file).
    if doc.current_version == 0:
        require_edit(actor, PERM_EDIT_DOCUMENTS, doc.department_id)
    else:
        require_change(actor, PERM_EDIT_DOCUMENTS, doc.department_id)
    if not data:
        raise ValidationFailed.field("file", "The file is empty.")
    if len(data) > MAX_BYTES:
        raise PayloadTooLarge(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    if note is not None and len(note) > 500:
        raise ValidationFailed.field("note", "Must be at most 500 characters.")
    if doc.doc_type in ENTRY_DOC_TYPES:
        # A file of a Studies, Acquisition or Concept of use entry: Word or Excel only, like on its page.
        check_word_excel(file_name, data)
    if doc.doc_type in UNIT_DOC_TYPES:
        check_pdf_word_excel(file_name, data)
    if doc.doc_type == UCAP_PHOTO:
        check_picture(file_name, data)
    name = _clean_name(file_name)
    content_type = sniff(data, name, legacy_office=doc.doc_type in ENTRY_DOC_TYPES + UNIT_DOC_TYPES)
    digest = _store(data)
    session = context.session()
    before = audit_service.snapshot(doc)
    version = DocumentVersion(document_id=doc.id, version_no=doc.current_version + 1, file_name=name,
                              content_type=content_type, size_bytes=len(data), sha256=digest, note=note or None,
                              uploaded_at=context.now(), uploaded_by=actor.id)
    session.add(version)
    doc.current_version = version.version_no
    context.stamp_update(doc, actor, context.now())
    session.flush()
    audit_service.record(actor, "UPLOAD", doc, before, audit_service.snapshot(doc), note,
                         extra={"links": {"fileName": name, "versionNo": version.version_no}})
    session.commit()
    return get_document(actor, doc.id)


def download(actor, document_id: int, version_no: int | None) -> tuple[DocumentVersion, Path]:
    doc = _load(actor, document_id)
    number = version_no or doc.current_version
    version = context.session().scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                                     DocumentVersion.version_no == number,
                                                                     _not_deleted()))
    if version is None:
        raise NotFound("That version was not found.")
    path = files_dir() / version.sha256[:2] / version.sha256
    if not path.is_file():
        raise NotFound("The stored file is missing. Ask an administrator to restore it from backup.")
    return version, path


def delete_version(actor, document_id: int, version_no: int, reason: str | None) -> dict:
    """Delete an old file of a document (owner, 10 Dec 2026; records.change, like archiving). DOCUMENT_VERSION stays
    append-only: the deletion is a DOCUMENT_VERSION_DELETION row, after which the version is no longer listed or served.
    The current file cannot be deleted (409 CURRENT_VERSION): a newer one replaces it first. The stored bytes stay on
    disk (another version or document may hold the same file), and the audit history names the file deleted."""
    from ..security.auth import require_change
    doc = _load(actor, document_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS, doc.department_id)
    session = context.session()
    version = session.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                           DocumentVersion.version_no == version_no, _not_deleted()))
    if version is None:
        raise NotFound("That version was not found.")
    if version.version_no == doc.current_version:
        raise Conflict("This is the current file. Upload a newer one first, then delete this one.",
                       code="CURRENT_VERSION")
    if reason is not None and len(reason) > 2000:
        raise ValidationFailed.field("reason", "Must be at most 2000 characters.")
    now = context.now()
    before = audit_service.snapshot(doc)
    session.add(DocumentVersionDeletion(document_version_id=version.id, deleted_at=now, deleted_by=actor.id,
                                        reason=reason or None))
    context.stamp_update(doc, actor, now)
    session.flush()
    audit_service.record(actor, "DELETE_VERSION", doc, before, audit_service.snapshot(doc), reason,
                         extra={"links": {"fileName": version.file_name, "versionNo": version.version_no}})
    session.commit()
    return get_document(actor, doc.id)


def delete_document(actor, document_id: int, version: int | None, reason: str | None) -> None:
    """Delete a whole document with its files (owner, 10 Dec 2026: "Delete document" in the window Open shows;
    records.change, like archiving). Hidden for good, kept in audit, like a deleted library entry: the document is
    archived (so every list, report and record-page slot leaves it out; a new scan in that slot starts a new document)
    and marked deleted (so its address answers 404 and nothing restores it). The file of a Studies / Acquisition /
    Concept of use entry is deleted with its entry, on its page (409 LIBRARY_ENTRY_FILE)."""
    from ..security.auth import require_change
    doc = _load(actor, document_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS, doc.department_id)
    if version is not None:
        context.check_version(doc, version)
    session = context.session()
    if session.scalar(select(LibraryEntry.id).where(LibraryEntry.document_id == doc.id).limit(1)) is not None:
        raise Conflict("This file belongs to an entry of Studies, Acquisition or Concept of use: delete the entry on "
                       "its page.", code="LIBRARY_ENTRY_FILE")
    now = context.now()
    before = audit_service.snapshot(doc)
    if doc.archived_at is None:
        doc.archived_at, doc.archived_by = now, actor.id
    doc.deleted_at, doc.deleted_by = now, actor.id
    context.stamp_update(doc, actor, now)
    session.flush()
    audit_service.record(actor, "DELETE", doc, before, audit_service.snapshot(doc), reason)
    session.commit()


def update_document(actor, document_id: int, data) -> dict:
    doc = _load(actor, document_id, for_update=True)
    changes = {k: v for k, v in data.changes().items() if k in ("title_en", "title_ar", "doc_type")}
    crud.update(actor, doc, changes, PERM_EDIT_DOCUMENTS, data.version, data.reason, department_ids=(doc.department_id,))
    return get_document(actor, doc.id)


def archive_document(actor, document_id: int, archived: bool, version, reason) -> dict:
    doc = _load(actor, document_id, for_update=True)
    crud.set_archived(actor, doc, archived, PERM_EDIT_DOCUMENTS, version, reason)
    return get_document(actor, doc.id)


def check_word_excel(file_name: str, data: bytes) -> str:
    """A file that must be Word or Excel (.docx, .xlsx, .doc, .xls): its content type, or 400 on the file."""
    if not data:
        raise ValidationFailed.field("file", "The file is empty.")
    if len(data) > MAX_BYTES:
        raise PayloadTooLarge(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        content_type = sniff(data, _clean_name(file_name), legacy_office=True)
    except ValidationFailed:
        content_type = None
    if content_type not in WORD_EXCEL:
        raise ValidationFailed.field("file", "Only Word or Excel files can be added here.")
    return content_type


def check_pdf_word_excel(file_name: str, data: bytes) -> str:
    """A file of a unit's Key models or Budget tab: PDF, Word or Excel (.pdf, .docx, .xlsx, .doc, .xls), or 400."""
    if not data:
        raise ValidationFailed.field("file", "The file is empty.")
    if len(data) > MAX_BYTES:
        raise PayloadTooLarge(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        content_type = sniff(data, _clean_name(file_name), legacy_office=True)
    except ValidationFailed:
        content_type = None
    if content_type not in WORD_EXCEL + ("application/pdf",):
        raise ValidationFailed.field("file", "Only PDF, Word or Excel files can be added here.")
    return content_type


def check_picture(file_name: str, data: bytes) -> str:
    """A picture of a unit capability's acquisition plan: PNG or JPEG, or 400."""
    if not data:
        raise ValidationFailed.field("file", "The file is empty.")
    if len(data) > MAX_BYTES:
        raise PayloadTooLarge(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        content_type = sniff(data, _clean_name(file_name))
    except ValidationFailed:
        content_type = None
    if content_type not in ("image/png", "image/jpeg"):
        raise ValidationFailed.field("file", "Only pictures (PNG or JPEG) can be added here.")
    return content_type


def _check_file(file_name: str, data: bytes) -> None:
    if not data:
        raise ValidationFailed.field("file", "The file is empty.")
    if len(data) > MAX_BYTES:
        raise PayloadTooLarge(f"Files are limited to {MAX_BYTES // (1024 * 1024)} MB.")
    sniff(data, _clean_name(file_name))


def attach(actor, entity_type: str, entity_id: int, doc_type: str, file_name: str, data: bytes,
           note: str | None) -> dict:
    """Put a scan in a record's slot (SLOTS): the slot's document is created with the first scan, and every later scan
    is a new version of it. One transaction: no empty document is left behind if the file is refused."""
    titles = SLOTS.get(entity_type, {}).get(doc_type)
    if titles is None:
        raise ValidationFailed.field("docType", "That kind of attachment does not belong to that kind of record.")
    entity, department_id, (code, _, _) = _target(entity_type, entity_id)
    if department_id is not None:
        require_department_access(actor, department_id, "The record was not found.")
    from ..security.auth import require_edit
    require_edit(actor, PERM_EDIT_DOCUMENTS, department_id)
    _check_file(file_name, data)
    doc = context.session().scalar(select(Document).where(
        Document.entity_type == entity_type, Document.entity_id == entity.id, Document.doc_type == doc_type,
        Document.archived_at.is_(None)).order_by(Document.id))
    if doc is None:
        from .project_service import next_code
        doc = Document(code=next_code(Document, "DOC"), title_en=f"{titles[0]} · {code}"[:200],
                       title_ar=f"{titles[1]} · {code}"[:200], doc_type=doc_type, entity_type=entity_type,
                       entity_id=entity.id, department_id=department_id, current_version=0)
        crud.create(actor, doc, PERM_EDIT_DOCUMENTS, department_id, commit=False)
    return add_version(actor, doc.id, file_name, data, note)


def add_with_file(actor, entity_type: str, entity_id: int, doc_type: str, file_name: str, data: bytes,
                  title_en: str | None = None, title_ar: str | None = None, note: str | None = None) -> dict:
    """A new document of a record with its first file, in one transaction (the attachments chosen in a record's add
    form, + Document on a record's Documents tab; owner, 10 Dec 2026). The same rules as adding the first file of a
    document: edit.documents and access to the record's department; no empty document is left if the file is refused.
    Without a title the file's name is the title."""
    if entity_type == "LIBRARY":
        raise ValidationFailed.field("entityType", "Library files are added on their own pages.")
    allowed = {"CAPABILITY_UNIT": UNIT_DOC_TYPES, "UNIT_CAPABILITY": (UCAP_PHOTO,)}.get(entity_type, GENERAL_DOC_TYPES)
    if doc_type not in allowed:
        raise ValidationFailed.field("docType", "Choose the kind of document.")
    entity, department_id, _ = _target(entity_type, entity_id)
    if department_id is not None:
        require_department_access(actor, department_id, "The record was not found.")
    from ..security.auth import require_edit
    require_edit(actor, PERM_EDIT_DOCUMENTS, department_id)
    if doc_type in UNIT_DOC_TYPES:
        check_pdf_word_excel(file_name, data)
    elif doc_type == UCAP_PHOTO:
        check_picture(file_name, data)
    else:
        _check_file(file_name, data)
    name = _clean_name(file_name)
    default = (Path(name).stem.strip() or name)
    default = (default if len(default) >= 2 else name if len(name) >= 2 else f"{name}_")[:200]
    title_en = (title_en or "").strip()[:200] or None
    title_ar = (title_ar or "").strip()[:200] or None
    for value, field in ((title_en, "titleEn"), (title_ar, "titleAr")):
        if value is not None and len(value) < 2:
            raise ValidationFailed.field(field, "Must be at least 2 characters.")
    from .project_service import next_code
    doc = Document(code=next_code(Document, "DOC"), title_en=title_en or title_ar or default,
                   title_ar=title_ar or title_en or default, doc_type=doc_type, entity_type=entity_type,
                   entity_id=entity.id, department_id=department_id, current_version=0)
    crud.create(actor, doc, PERM_EDIT_DOCUMENTS, department_id, commit=False)
    return add_version(actor, doc.id, file_name, data, note)


def pictures(entity_type: str, entity_id: int, doc_type: str) -> list[dict]:
    """The pictures of a record (one document each, in the order added): {id, fileName, version, uploadedAt}."""
    rows = context.session().execute(
        select(Document, DocumentVersion)
        .join(DocumentVersion, (DocumentVersion.document_id == Document.id)
              & (DocumentVersion.version_no == Document.current_version))
        .where(Document.entity_type == entity_type, Document.entity_id == entity_id, Document.doc_type == doc_type,
               Document.archived_at.is_(None))
        .order_by(Document.id)).all()
    return [{"id": sid(doc.id), "fileName": version.file_name, "version": doc.current_version,
             "uploadedAt": iso_utc(version.uploaded_at)} for doc, version in rows]


def slot_status(entity_type: str, entity_ids: list[int]) -> dict:
    """entity id -> {document type: {id, fileName, version, uploadedAt}} for the slots that hold a file."""
    if not entity_ids:
        return {}
    rows = context.session().execute(
        select(Document, DocumentVersion)
        .join(DocumentVersion, (DocumentVersion.document_id == Document.id)
              & (DocumentVersion.version_no == Document.current_version))
        .where(Document.entity_type == entity_type, Document.entity_id.in_(entity_ids),
               Document.doc_type.in_(list(SLOTS.get(entity_type, {}))), Document.archived_at.is_(None))
        .order_by(Document.id)).all()
    out: dict = {}
    for doc, version in rows:
        out.setdefault(doc.entity_id, {}).setdefault(doc.doc_type, {
            "id": sid(doc.id), "fileName": version.file_name, "version": doc.current_version,
            "uploadedAt": iso_utc(version.uploaded_at)})
    return out

"""Studies, Acquisition (plan and mechanism) and Concept of use (owner, 7 Dec 2026).

Each page holds entries. An entry is either a Word or Excel file, kept as a versioned document of the library (entity
LIBRARY, like the culture references), or a paragraph written on the page and kept as a note; both may carry a
reference number, which is optional. A concept-of-use entry may name the capability (model) it explains: what it is
and how to use it. The user guides and acquisition plans of the culture library were moved here (db V011/V013).

Everyone sees the entries (the library has no department). Adding one needs the "edit documents" permission; changing,
archiving, deleting or giving a file a new version also needs records.change (auth.require_change). Archiving an entry
archives its file's document with it; archived entries are listed on request and can be restored. Deleting one (the
owner's exception to "archive, never delete", 8 Dec 2026) hides it for good but keeps the row for the audit history."""
from __future__ import annotations

from sqlalchemy import select

from ..exceptions import Conflict, NotFound, ValidationFailed
from ..models import AppUser, CapabilityModel, Document, DocumentVersion
from ..models.documents import LIBRARY_ID, LibraryEntry
from ..schemas.common import text_length
from ..schemas.dto import record_meta, sid
from ..security.auth import PERM_EDIT_DOCUMENTS, require_change, require_edit
from . import audit_service, context, document_service
from .project_service import next_code

# section -> (address part, document kind of its files, code prefix)
SECTIONS = {
    "STUDY": ("studies", "STUDY", "STD"),
    "ACQUISITION_PLAN": ("acquisition-plan", "ACQUISITION_PLAN", "ACP"),
    "ACQUISITION_MECHANISM": ("acquisition-mechanism", "ACQ_MECHANISM", "ACM"),
    "CONCEPT_OF_USE": ("concept-of-use", "USER_GUIDE", "COU"),
}
BY_SLUG = {slug: section for section, (slug, _, _) in SECTIONS.items()}
MAX_TEXT = 10000
MAX_REFERENCE = 100
MAX_TITLE = 200


def section_of(slug: str) -> str:
    section = BY_SLUG.get(slug)
    if section is None:
        raise NotFound("That page was not found.")
    return section


# ---- checking what people send ------------------------------------------------------------------------------------
def _clean(value, field: str, max_len: int, multiline: bool = False) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationFailed.field(field, "Must be a text.")
    value = value.strip() if multiline else " ".join(value.split())
    if not value:
        return None
    if text_length(value) > max_len:
        raise ValidationFailed.field(field, f"Must be at most {max_len} characters.")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in value):
        raise ValidationFailed.field(field, "The text contains characters that cannot be shown.")
    return value


def _model(section: str, raw) -> int | None:
    if raw in (None, ""):
        return None
    if section != "CONCEPT_OF_USE":
        raise ValidationFailed.field("modelId", "Only a concept-of-use entry names a capability.")
    try:
        model_id = int(str(raw).strip())
    except ValueError:
        raise ValidationFailed.field("modelId", "Choose a capability.") from None
    model = context.session().get(CapabilityModel, model_id)
    if model is None:
        raise ValidationFailed.field("modelId", "That capability was not found.")
    return model.id


def _titles(title_en: str | None, title_ar: str | None, fallback: str) -> tuple[str, str]:
    """Both titles: the one given stands for the other; with none, the file's name or the first words of the text."""
    fallback = " ".join((fallback or "").split())[:MAX_TITLE] or "—"
    title_en = title_en or title_ar or fallback
    title_ar = title_ar or title_en
    return title_en, title_ar


# ---- reading ------------------------------------------------------------------------------------------------------
def entry_dto(entry: LibraryEntry, people: dict | None = None) -> dict:
    session = context.session()
    model = session.get(CapabilityModel, entry.model_id) if entry.model_id else None
    file = None
    if entry.document_id:
        doc = session.get(Document, entry.document_id)
        latest = session.scalar(select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.version_no == doc.current_version)) if doc else None
        if latest is not None:
            file = {"documentId": sid(doc.id), "documentCode": doc.code, "fileName": latest.file_name,
                    "contentType": latest.content_type, "sizeBytes": latest.size_bytes, "version": doc.current_version,
                    "uploadedAt": record_meta(doc)["updatedAt"]}
    if people is None:
        found = session.get(AppUser, entry.created_by)
        people = {entry.created_by: found.display_name if found else None}
    return {"id": sid(entry.id), "code": entry.code, "section": entry.section, "titleEn": entry.title_en,
            "titleAr": entry.title_ar, "referenceNo": entry.reference_no,
            "model": {"id": sid(model.id), "code": model.code, "nameEn": model.name_en, "nameAr": model.name_ar}
            if model else None,
            "text": entry.body_text, "file": file, "createdBy": people.get(entry.created_by),
            **record_meta(entry)}


def list_entries(actor, slug: str, model_id: int | None = None, archived: bool = False) -> dict:
    """The section's entries; with archived, the archived ones too (they are kept, never deleted, and can be
    restored)."""
    section = section_of(slug)
    query = select(LibraryEntry).where(LibraryEntry.section == section, LibraryEntry.deleted_at.is_(None))
    if not archived:
        query = query.where(LibraryEntry.archived_at.is_(None))
    if model_id is not None:
        query = query.where(LibraryEntry.model_id == model_id)
    rows = list(context.session().scalars(query.order_by(LibraryEntry.updated_at.desc(), LibraryEntry.id.desc())
                                          .limit(1000)))
    ids = {r.created_by for r in rows}
    people = {uid: name for uid, name in context.session().execute(
        select(AppUser.id, AppUser.display_name).where(AppUser.id.in_(ids)))} if ids else {}
    return {"section": section, "items": [entry_dto(r, people) for r in rows]}


def _load(entry_id: int, for_update: bool = False) -> LibraryEntry:
    query = select(LibraryEntry).where(LibraryEntry.id == entry_id)
    if for_update:
        query = query.with_for_update(of=LibraryEntry.id)
    entry = context.session().scalar(query)
    if entry is None or entry.deleted_at is not None:
        raise NotFound(f"Entry {entry_id} was not found.")
    return entry


def get_entry(actor, entry_id: int) -> dict:
    return entry_dto(_load(entry_id))


# ---- adding -------------------------------------------------------------------------------------------------------
def create_entry(actor, slug: str, fields: dict, file_name: str | None, data: bytes | None) -> dict:
    """fields: titleEn, titleAr, referenceNo, modelId, text (all optional). Either a file (Word or Excel) or a text is
    needed. One transaction: no entry or document is left behind if the file is refused."""
    section = section_of(slug)
    require_edit(actor, PERM_EDIT_DOCUMENTS)
    text = _clean(fields.get("text"), "text", MAX_TEXT, multiline=True)
    reference = _clean(fields.get("referenceNo"), "referenceNo", MAX_REFERENCE)
    title_en = _clean(fields.get("titleEn"), "titleEn", MAX_TITLE)
    title_ar = _clean(fields.get("titleAr"), "titleAr", MAX_TITLE)
    model_id = _model(section, fields.get("modelId"))
    has_file = data is not None
    if not has_file and not text:
        raise ValidationFailed.field("text", "Write the text, or choose a Word or Excel file.")
    if has_file:
        document_service.check_word_excel(file_name or "file", data)
    base_name = (file_name or "").rsplit(".", 1)[0] if has_file else (text or "")[:80]
    title_en, title_ar = _titles(title_en, title_ar, base_name)
    session = context.session()
    now = context.now()
    _, doc_type, prefix = SECTIONS[section]
    doc = None
    if has_file:
        doc = Document(code=next_code(Document, "DOC"), title_en=_doc_title(title_en), title_ar=_doc_title(title_ar),
                       doc_type=doc_type, entity_type="LIBRARY", entity_id=LIBRARY_ID, department_id=None,
                       current_version=0)
        context.stamp_create(doc, actor, now)
        session.add(doc)
        session.flush()
        audit_service.record(actor, "CREATE", doc, None, audit_service.snapshot(doc))
    entry = LibraryEntry(code=next_code(LibraryEntry, prefix), section=section, title_en=title_en, title_ar=title_ar,
                         reference_no=reference, model_id=model_id, body_text=text,
                         document_id=doc.id if doc else None)
    context.stamp_create(entry, actor, now)
    session.add(entry)
    session.flush()
    audit_service.record(actor, "CREATE", entry, None, audit_service.snapshot(entry))
    if doc is not None:
        document_service.add_version(actor, doc.id, file_name or "file", data, None)  # commits everything
    else:
        session.commit()
    return entry_dto(entry)


def _doc_title(title: str) -> str:
    """A document title has at least 2 characters."""
    return title if len(title) >= 2 else f"{title} ·"


# ---- changing -----------------------------------------------------------------------------------------------------
def update_entry(actor, entry_id: int, fields: dict, version: int | None, reason: str | None) -> dict:
    """Change the title, the reference number, the capability or the written text (records.change)."""
    entry = _load(entry_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS)
    if version is not None:
        context.check_version(entry, version)
    if entry.archived_at is not None:
        raise Conflict("This entry is archived. Restore it before changing it.", code="ARCHIVED")
    changes = {}
    if "titleEn" in fields or "titleAr" in fields:
        title_en = _clean(fields.get("titleEn", entry.title_en), "titleEn", MAX_TITLE)
        title_ar = _clean(fields.get("titleAr", entry.title_ar), "titleAr", MAX_TITLE)
        if not (title_en or title_ar):
            raise ValidationFailed.field("titleEn", "Write a title.")
        changes["title_en"], changes["title_ar"] = _titles(title_en, title_ar, "")
    if "referenceNo" in fields:
        changes["reference_no"] = _clean(fields.get("referenceNo"), "referenceNo", MAX_REFERENCE)
    if "modelId" in fields:
        changes["model_id"] = _model(entry.section, fields.get("modelId"))
    if "text" in fields:
        text = _clean(fields.get("text"), "text", MAX_TEXT, multiline=True)
        if text is None and entry.document_id is None:
            raise ValidationFailed.field("text", "Write the text: this entry has no file.")
        changes["body_text"] = text
    before = audit_service.snapshot(entry)
    for key, value in changes.items():
        setattr(entry, key, value)
    if audit_service.snapshot(entry) != before:
        session = context.session()
        context.stamp_update(entry, actor, context.now())
        session.flush()
        audit_service.record(actor, "UPDATE", entry, before, audit_service.snapshot(entry), reason)
        session.commit()
    return entry_dto(entry)


def upload_file(actor, entry_id: int, file_name: str, data: bytes) -> dict:
    """A new version of the entry's file, or the first file of a written entry (records.change either way: it changes
    an entry that exists)."""
    entry = _load(entry_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS)
    if entry.archived_at is not None:
        raise Conflict("This entry is archived. Restore it before changing it.", code="ARCHIVED")
    document_service.check_word_excel(file_name, data)
    if entry.document_id is None:
        session = context.session()
        now = context.now()
        _, doc_type, _ = SECTIONS[entry.section]
        doc = Document(code=next_code(Document, "DOC"), title_en=_doc_title(entry.title_en),
                       title_ar=_doc_title(entry.title_ar), doc_type=doc_type, entity_type="LIBRARY",
                       entity_id=LIBRARY_ID, department_id=None, current_version=0)
        context.stamp_create(doc, actor, now)
        session.add(doc)
        session.flush()
        audit_service.record(actor, "CREATE", doc, None, audit_service.snapshot(doc))
        before = audit_service.snapshot(entry)
        entry.document_id = doc.id
        context.stamp_update(entry, actor, now)
        session.flush()
        audit_service.record(actor, "UPDATE", entry, before, audit_service.snapshot(entry))
    document_service.add_version(actor, entry.document_id, file_name, data, None)  # commits
    return entry_dto(_load(entry_id))


def set_archived(actor, entry_id: int, archived: bool, version: int | None, reason: str | None) -> dict:
    """Archive an entry (with its file's document) or restore it."""
    entry = _load(entry_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS)
    if version is not None:
        context.check_version(entry, version)
    if (entry.archived_at is not None) == archived:
        return entry_dto(entry)
    session = context.session()
    now = context.now()
    targets = [entry]
    if entry.document_id:
        doc = session.get(Document, entry.document_id)
        if doc is not None and (doc.archived_at is not None) != archived:
            targets.append(doc)
    for target in targets:
        before = audit_service.snapshot(target)
        target.archived_at = now if archived else None
        target.archived_by = actor.id if archived else None
        context.stamp_update(target, actor, now)
        session.flush()
        audit_service.record(actor, "ARCHIVE" if archived else "RESTORE", target, before,
                             audit_service.snapshot(target), reason)
    session.commit()
    return entry_dto(entry)


def delete_entry(actor, entry_id: int, version: int | None, reason: str | None) -> None:
    """Delete an entry, in use or archived (owner's choice, 8 Dec 2026: "hidden for good, kept in audit"). It leaves
    every list and address, the archived list too, and cannot be restored from the screen; its file's document is
    archived and no longer served (document_service._of_deleted_entry). The row, text and file stay, so the audit
    history (a DELETE event with the entry as it was) still shows what it was and who deleted it."""
    entry = _load(entry_id, for_update=True)
    require_change(actor, PERM_EDIT_DOCUMENTS)
    if version is not None:
        context.check_version(entry, version)
    session = context.session()
    now = context.now()
    if entry.document_id:
        doc = session.get(Document, entry.document_id)
        if doc is not None and doc.archived_at is None:
            before = audit_service.snapshot(doc)
            doc.archived_at, doc.archived_by = now, actor.id
            context.stamp_update(doc, actor, now)
            session.flush()
            audit_service.record(actor, "ARCHIVE", doc, before, audit_service.snapshot(doc), reason)
    before = audit_service.snapshot(entry)
    entry.deleted_at, entry.deleted_by = now, actor.id
    context.stamp_update(entry, actor, now)
    session.flush()
    audit_service.record(actor, "DELETE", entry, before, audit_service.snapshot(entry), reason)
    session.commit()

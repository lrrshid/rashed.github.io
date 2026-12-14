"""Studies, Acquisition (plan, mechanism) and Concept of use (services/library_service.py). Sections in the address:
studies, acquisition-plan, acquisition-mechanism, concept-of-use."""
from __future__ import annotations

from flask import jsonify, request

from ...exceptions import PayloadTooLarge, ValidationFailed
from ...models.documents import LibraryEntry
from ...schemas.capability import ArchiveRequest
from ...schemas.common import ApiModel, Query, Reason, Version
from ...security.auth import PERM_VIEW, permission_required
from ...services import document_service, library_service
from . import body, bp, created, user
from .admin import register_history

register_history("LIBRARY_ENTRY", LibraryEntry, "Entry")
UPLOAD_LIMIT = document_service.MAX_BYTES + 64 * 1024
_FIELDS = ("titleEn", "titleAr", "referenceNo", "modelId", "text")


class EntryUpdate(ApiModel):
    title_en: str | None = None
    title_ar: str | None = None
    reference_no: str | None = None
    model_id: str | int | None = None
    text: str | None = None
    version: Version | None = None
    reason: Reason = None


def _file():
    """The uploaded file of a multipart request (None when there is none), at most 20 MB."""
    upload = request.files.get("file")
    if upload is None or not (upload.filename or "").strip():
        return None, None
    return upload.filename, upload.read(document_service.MAX_BYTES + 1)


def _allow_upload():
    request.max_content_length = UPLOAD_LIMIT
    if request.content_length is not None and request.content_length > UPLOAD_LIMIT:
        raise PayloadTooLarge("Files are limited to 20 MB.")


@bp.get("/library/<section>")
@permission_required(PERM_VIEW)
def list_library(section: str):
    q = Query(request.args, {"modelId", "archived"})
    return jsonify(library_service.list_entries(user(), section, q.id("modelId"), bool(q.boolean("archived"))))


@bp.get("/library/entries/<int:entry_id>")
@permission_required(PERM_VIEW)
def get_library_entry(entry_id: int):
    Query(request.args, set())
    return jsonify(library_service.get_entry(user(), entry_id))


@bp.post("/library/<section>")
def create_library_entry(section: str):
    """multipart/form-data: titleEn, titleAr, referenceNo, modelId, text (all optional) and file (Word or Excel). Either
    a file or a text."""
    _allow_upload()
    unknown = set(request.form) - set(_FIELDS)
    if unknown:
        raise ValidationFailed.field(sorted(unknown)[0], "Unknown field.")
    file_name, data = _file()
    fields = {k: request.form.get(k) for k in _FIELDS if k in request.form}
    result = library_service.create_entry(user(), section, fields, file_name, data)
    return created(result, f"/api/v1/library/entries/{result['id']}")


@bp.patch("/library/entries/<int:entry_id>")
def update_library_entry(entry_id: int):
    payload = body()
    data = EntryUpdate.model_validate(payload)
    fields = {k: payload[k] for k in _FIELDS if k in payload}
    if "modelId" in fields and fields["modelId"] is not None:
        fields["modelId"] = str(fields["modelId"])
    return jsonify(library_service.update_entry(user(), entry_id, fields, data.version, data.reason))


@bp.post("/library/entries/<int:entry_id>/file")
def upload_library_file(entry_id: int):
    """multipart/form-data: file (Word or Excel): the entry's file, or its next version."""
    _allow_upload()
    file_name, data = _file()
    if data is None:
        raise ValidationFailed.field("file", "Choose a Word or Excel file.")
    return created(library_service.upload_file(user(), entry_id, file_name, data),
                   f"/api/v1/library/entries/{entry_id}")


@bp.post("/library/entries/<int:entry_id>/archive")
def archive_library_entry(entry_id: int):
    data = ArchiveRequest.model_validate(body())
    return jsonify(library_service.set_archived(user(), entry_id, data.archived, data.version, data.reason))


class DeleteRequest(ApiModel):
    version: Version | None = None
    reason: Reason = None


@bp.delete("/library/entries/<int:entry_id>")
def delete_library_entry(entry_id: int):
    """Delete an entry, in use or archived: hidden for good, kept for the audit history (library_service.delete_entry)."""
    data = DeleteRequest.model_validate(body())
    library_service.delete_entry(user(), entry_id, data.version, data.reason)
    return "", 204

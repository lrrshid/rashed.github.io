"""Studies, Acquisition (plan, mechanism) and Concept of use (owner, 7 Dec 2026): entries that are a Word or Excel file
or a written paragraph (a note), each with an optional reference number; a concept-of-use entry may name its
capability. The culture library's user guides and acquisition plans moved to these pages (db/sqlite/V011)."""
from __future__ import annotations

import io
import shutil
import sqlite3
import zipfile

from sqlalchemy import create_engine

from app.core.config import SQLITE_MIGRATIONS_DIR
from app.core.database import migrate_sqlite

API = "/api/v1/library"


def _office(part: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(part, "<x/>")
    return buffer.getvalue()


DOCX = _office("word/document.xml")
XLSX = _office("xl/workbook.xml")
OLD_DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600
PDF = b"%PDF-1.4 scanned page"


def _post(api, section, fields, file=None):
    form = dict(fields)
    if file is not None:
        form["file"] = (io.BytesIO(file[1]), file[0])
    return api.client.post(f"{API}/{section}", data=form, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": api.csrf})


def test_a_study_is_a_word_or_excel_file_with_an_optional_reference(admin, viewer):
    res = _post(admin, "studies", {"referenceNo": "  REF / 2026 / 14 "}, ("Air defence study.docx", DOCX))
    assert res.status_code == 201, res.get_json()
    study = res.get_json()
    assert study["code"] == "STD-001" and study["section"] == "STUDY" and study["referenceNo"] == "REF / 2026 / 14"
    assert study["titleEn"] == study["titleAr"] == "Air defence study" and study["text"] is None
    assert study["file"]["fileName"] == "Air defence study.docx" and study["file"]["version"] == 1
    # Without a reference number, an Excel sheet and an older .doc file too.
    assert _post(admin, "studies", {}, ("figures.xlsx", XLSX)).get_json()["referenceNo"] is None
    assert _post(admin, "studies", {"titleAr": "دراسة قديمة"}, ("old.doc", OLD_DOC)).status_code == 201
    # Everyone reads them, and downloads the file.
    items = viewer.json(f"{API}/studies")["items"]
    assert len(items) == 3 and items[-1]["code"] == "STD-001"
    assert viewer.get(f"/api/v1/documents/{study['file']['documentId']}/file").status_code == 200
    # Only Word or Excel.
    refused = _post(admin, "studies", {}, ("scan.pdf", PDF))
    assert refused.status_code == 400 and refused.get_json()["fieldErrors"][0]["field"] == "file"
    assert _post(admin, "studies", {}, ("renamed.doc", PDF)).status_code == 400


def test_a_study_written_as_a_paragraph_is_kept_as_a_note(admin):
    text = "The study recommends two more systems.\nSecond paragraph."
    res = _post(admin, "studies", {"text": text})
    assert res.status_code == 201, res.get_json()
    note = res.get_json()
    assert note["text"] == text and note["file"] is None and note["referenceNo"] is None
    assert note["titleEn"].startswith("The study recommends")
    with_ref = _post(admin, "studies", {"text": "Short note", "referenceNo": "S-7", "titleEn": "Note title"}).get_json()
    assert with_ref["referenceNo"] == "S-7" and with_ref["titleEn"] == "Note title"
    # Neither a file nor a text: refused.
    empty = _post(admin, "studies", {"referenceNo": "S-8", "text": "   "})
    assert empty.status_code == 400 and empty.get_json()["fieldErrors"][0]["field"] == "text"
    assert _post(admin, "studies", {"text": "x" * 10001}).status_code == 400
    assert _post(admin, "nowhere", {"text": "x"}).status_code == 404


def test_acquisition_has_a_plan_and_a_mechanism(admin, viewer):
    plan = _post(admin, "acquisition-plan", {"text": "Buy in 2027", "referenceNo": "AP-1"}).get_json()
    mechanism = _post(admin, "acquisition-mechanism", {}, ("mechanism.xlsx", XLSX)).get_json()
    assert plan["section"] == "ACQUISITION_PLAN" and plan["code"] == "ACP-001"
    assert mechanism["section"] == "ACQUISITION_MECHANISM" and mechanism["code"] == "ACM-001"
    assert [e["id"] for e in viewer.json(f"{API}/acquisition-plan")["items"]] == [plan["id"]]
    assert [e["id"] for e in viewer.json(f"{API}/acquisition-mechanism")["items"]] == [mechanism["id"]]
    doc = viewer.json(f"/api/v1/documents/{mechanism['file']['documentId']}")
    assert doc["docType"] == "ACQ_MECHANISM" and doc["linked"]["link"] == "/acquisition/mechanism"


def test_concept_of_use_explains_a_capability(admin, viewer):
    model = admin.json("/api/v1/models?size=1")["items"][0]
    res = _post(admin, "concept-of-use", {"modelId": model["id"], "text": "What it is and how to use it."})
    assert res.status_code == 201, res.get_json()
    entry = res.get_json()
    assert entry["model"]["id"] == model["id"] and entry["code"] == "COU-001"
    assert [e["id"] for e in viewer.json(f"{API}/concept-of-use?modelId={model['id']}")["items"]] == [entry["id"]]
    # Only concept of use names a capability, and only one that exists.
    assert _post(admin, "studies", {"modelId": model["id"], "text": "x"}).status_code == 400
    assert _post(admin, "concept-of-use", {"modelId": "999999", "text": "x"}).status_code == 400


def test_changing_needs_records_change_and_is_audited(admin, staff, viewer):
    added = _post(staff, "studies", {"text": "Draft by the user"})          # the user adds...
    assert added.status_code == 201, added.get_json()
    entry = added.get_json()
    assert staff.patch(f"{API}/entries/{entry['id']}", json={"text": "Changed", "version": entry["version"]}).status_code == 403
    assert _post(viewer, "studies", {"text": "x"}).status_code == 403          # a reader adds nothing
    changed = admin.patch(f"{API}/entries/{entry['id']}", json={"text": "Final text", "referenceNo": "R-9",
                                                                "version": entry["version"]})
    assert changed.status_code == 200 and changed.get_json()["text"] == "Final text"
    assert changed.get_json()["referenceNo"] == "R-9"
    stale = admin.patch(f"{API}/entries/{entry['id']}", json={"text": "Late", "version": entry["version"]})
    assert stale.status_code == 409
    # A file added to the written entry, then a new version of it.
    up = admin.client.post(f"{API}/entries/{entry['id']}/file", data={"file": (io.BytesIO(DOCX), "final.docx")},
                           content_type="multipart/form-data", headers={"X-CSRF-Token": admin.csrf})
    assert up.status_code == 201 and up.get_json()["file"]["version"] == 1
    up2 = admin.client.post(f"{API}/entries/{entry['id']}/file", data={"file": (io.BytesIO(XLSX), "final.xlsx")},
                            content_type="multipart/form-data", headers={"X-CSRF-Token": admin.csrf})
    assert up2.status_code == 201 and up2.get_json()["file"]["version"] == 2
    history = admin.json(f"/api/v1/audit?entityType=LIBRARY_ENTRY&entityId={entry['id']}")["items"]
    assert {"CREATE", "UPDATE"} <= {e["action"] for e in history}


def test_archiving_hides_the_entry_and_its_file(admin, viewer):
    entry = _post(admin, "acquisition-plan", {}, ("plan.docx", DOCX)).get_json()
    res = admin.post(f"{API}/entries/{entry['id']}/archive", json={"archived": True, "version": entry["version"]})
    assert res.status_code == 200 and res.get_json()["archived"]
    assert viewer.json(f"{API}/acquisition-plan")["items"] == []
    assert viewer.json("/api/v1/documents?entityType=LIBRARY&type=ACQUISITION_PLAN")["items"] == []
    # Kept, not deleted: the archived list shows it (marked), its file still opens, and it can be restored.
    kept = viewer.json(f"{API}/acquisition-plan?archived=true")["items"]
    assert [(e["code"], e["archived"]) for e in kept] == [(entry["code"], True)]
    assert viewer.get(f"/api/v1/documents/{kept[0]['file']['documentId']}/file").status_code == 200
    assert viewer.post(f"{API}/entries/{entry['id']}/archive", json={"archived": False}).status_code == 403
    back = admin.post(f"{API}/entries/{entry['id']}/archive", json={"archived": False})
    assert back.status_code == 200 and not back.get_json()["archived"]
    assert len(viewer.json(f"{API}/acquisition-plan")["items"]) == 1
    assert viewer.json("/api/v1/documents?entityType=LIBRARY&type=ACQUISITION_PLAN")["items"]


def test_deleting_hides_for_good_and_keeps_the_audit(admin, viewer):
    """In use or archived, a deleted entry leaves every list (the archived one too) and every address, its file is no
    longer served, only records.change may delete, and the audit history keeps it."""
    live = _post(admin, "studies", {"text": "Kept for a while", "referenceNo": "R-1"}).get_json()
    old = _post(admin, "studies", {}, ("old.docx", DOCX)).get_json()
    old = admin.post(f"{API}/entries/{old['id']}/archive", json={"archived": True, "version": old["version"]}).get_json()
    def delete(api, entry, version):
        return api.client.delete(f"{API}/entries/{entry['id']}", json={"version": version}, headers=api._headers())

    assert delete(viewer, live, live["version"]).status_code == 403
    assert delete(admin, live, 99).status_code == 409
    for entry in (live, old):
        assert delete(admin, entry, entry["version"]).status_code == 204
        assert viewer.get(f"{API}/entries/{entry['id']}").status_code == 404
        assert admin.post(f"{API}/entries/{entry['id']}/archive", json={"archived": False}).status_code == 404
    assert viewer.json(f"{API}/studies?archived=true")["items"] == []
    assert viewer.get(f"/api/v1/documents/{old['file']['documentId']}/file").status_code == 404
    assert admin.post(f"/api/v1/documents/{old['file']['documentId']}/archive", json={"archived": False}).status_code == 404
    history = admin.json(f"/api/v1/audit?entityType=LIBRARY_ENTRY&entityId={live['id']}")["items"]
    assert [e["action"] for e in history].count("DELETE") == 1


def test_entry_files_are_added_on_their_pages_only(admin):
    loose = {"code": "DOC-901", "titleEn": "Study", "titleAr": "دراسة", "entityType": "LIBRARY", "entityId": "1"}
    for kind in ("STUDY", "ACQ_MECHANISM", "USER_GUIDE", "ACQUISITION_PLAN"):
        assert admin.post("/api/v1/documents", json={**loose, "docType": kind}).status_code == 400
    assert admin.post("/api/v1/documents", json={**loose, "docType": "REFERENCE"}).status_code == 201


def test_the_schema_script_moves_the_culture_guides_and_plans(tmp_path):
    """db/sqlite/V011 on a database of before: every user guide and acquisition plan in use becomes an entry of its new
    page, pointing at the same document; references stay in the culture library."""
    before = tmp_path / "before"
    before.mkdir()
    for script in SQLITE_MIGRATIONS_DIR.glob("V*.sql"):
        if int(script.name[1:4]) < 11:
            shutil.copy(script, before / script.name)
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    migrate_sqlite(engine, before)
    stamp = "2026-11-01 08:00:00.000000"
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO APP_ROLE (code, name_en, name_ar, scope, created_at, updated_at) "
                     "VALUES ('CLERK', 'Clerk', 'Clerk', 'ALL', ?, ?)", (stamp, stamp))
        conn.execute("INSERT INTO APP_USER (username, display_name, password_hash, role_code, created_at, updated_at) "
                     "VALUES ('clerk.one', 'Clerk', 'x', 'CLERK', ?, ?)", (stamp, stamp))
        rows = [("DOC-001", "Guide", "USER_GUIDE", None), ("DOC-002", "Plan", "ACQUISITION_PLAN", None),
                ("DOC-003", "Old plan", "ACQUISITION_PLAN", stamp), ("DOC-004", "Doctrine", "REFERENCE", None)]
        for code, title, kind, archived in rows:
            conn.execute("INSERT INTO DOCUMENT (code, title_en, title_ar, doc_type, entity_type, entity_id, current_version,"
                         " created_at, updated_at, created_by, updated_by, archived_at, archived_by)"
                         " VALUES (?, ?, ?, ?, 'LIBRARY', 1, 1, ?, ?, 1, 1, ?, ?)",
                         (code, title, title, kind, stamp, stamp, archived, 1 if archived else None))
    assert migrate_sqlite(engine, SQLITE_MIGRATIONS_DIR)[0] == "V011__library_entries.sql"
    engine.dispose()
    with sqlite3.connect(path) as conn:
        entries = conn.execute("SELECT code, section, title_en, document_id FROM LIBRARY_ENTRY ORDER BY id").fetchall()
        kinds = dict(conn.execute("SELECT code, doc_type FROM DOCUMENT"))
    assert entries == [("COU-001", "CONCEPT_OF_USE", "Guide", 1), ("ACP-002", "ACQUISITION_PLAN", "Plan", 2)]
    assert kinds["DOC-004"] == "REFERENCE" and len(kinds) == 4

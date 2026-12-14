"""Documents (versioned, type-checked uploads, scope), alerts (rules, roles, acknowledgement), settings administration."""
from __future__ import annotations

import io


def _upload(api, doc_id, data, name="file.pdf", note=None):
    form = {"file": (io.BytesIO(data), name)}
    if note:
        form["note"] = note
    return api.client.post(f"/api/v1/documents/{doc_id}/versions", data=form, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": api.csrf})


def test_document_versions_are_kept_and_downloadable(admin):
    docs = admin.json("/api/v1/documents")["items"]
    assert len(docs) == 8
    doc = next(d for d in docs if d["code"] == "DOC-001")
    assert doc["currentVersion"] == 2
    res = _upload(admin, doc["id"], b"%PDF-1.4 revision three", note="Rev 3")
    assert res.status_code == 201, res.get_json()
    detail = res.get_json()
    assert detail["currentVersion"] == 3 and [v["versionNo"] for v in detail["versions"]] == [3, 2, 1]
    first = admin.get(f"/api/v1/documents/{doc['id']}/file?version=1")
    assert first.status_code == 200 and first.mimetype == "application/pdf" and first.data.startswith(b"%PDF")


def test_old_files_can_be_deleted_but_not_the_current_one(admin, staff, viewer):
    """Open > delete an old file (owner, 10 Dec 2026): hidden for good from the document and never served again, only
    with records.change, never the current file; the audit history names the file. Versions stay append-only."""
    doc = next(d for d in admin.json("/api/v1/documents")["items"] if d["code"] == "DOC-001")
    for n in (3, 4):
        assert _upload(admin, doc["id"], f"%PDF-1.4 revision {n}".encode(), name=f"rev{n}.pdf").status_code == 201
    url = f"/api/v1/documents/{doc['id']}/versions"

    def delete(api, number):
        return api.client.delete(f"{url}/{number}", json={"reason": "Wrong file"}, headers=api._headers())

    assert delete(staff, 1).status_code == 403 and delete(viewer, 1).status_code == 403
    current = delete(admin, 4)
    assert current.status_code == 409 and current.get_json()["code"] == "CURRENT_VERSION"
    res = delete(admin, 1)
    assert res.status_code == 200, res.get_json()
    detail = res.get_json()
    assert detail["currentVersion"] == 4 and [v["versionNo"] for v in detail["versions"]] == [4, 3, 2]
    assert admin.get(f"/api/v1/documents/{doc['id']}/file?version=1").status_code == 404
    assert admin.get(f"/api/v1/documents/{doc['id']}/file?version=2").status_code == 200
    assert delete(admin, 1).status_code == 404                        # already deleted
    # A new upload after a deletion still numbers on from the current version.
    assert _upload(admin, doc["id"], b"%PDF-1.4 revision 5", name="rev5.pdf").get_json()["currentVersion"] == 5
    history = admin.json(f"/api/v1/audit?entityType=DOCUMENT&entityId={doc['id']}")["items"]
    assert [e["action"] for e in history].count("DELETE_VERSION") == 1


def test_a_whole_document_can_be_deleted(admin, staff, viewer):
    """Open > Delete document (owner, 10 Dec 2026): records.change only; it leaves every list and address and its files
    are no longer served, nothing restores it, the audit history keeps it; a library entry's file is refused."""
    doc = next(d for d in admin.json("/api/v1/documents")["items"] if d["code"] == "DOC-001")

    def delete(api, doc_id, version=None):
        return api.client.delete(f"/api/v1/documents/{doc_id}", json={"version": version} if version else {},
                                 headers=api._headers())

    assert delete(staff, doc["id"]).status_code == 403 and delete(viewer, doc["id"]).status_code == 403
    assert delete(admin, doc["id"], 999).status_code == 409
    assert delete(admin, doc["id"], doc["version"]).status_code == 204
    assert all(d["code"] != "DOC-001" for d in admin.json("/api/v1/documents")["items"])
    assert admin.get(f"/api/v1/documents/{doc['id']}").status_code == 404
    assert admin.get(f"/api/v1/documents/{doc['id']}/file?version=1").status_code == 404
    assert admin.post(f"/api/v1/documents/{doc['id']}/archive", json={"archived": False}).status_code == 404
    assert _upload(admin, doc["id"], b"%PDF-1.4 again").status_code == 404
    assert delete(admin, doc["id"]).status_code == 404
    history = admin.json(f"/api/v1/audit?entityType=DOCUMENT&entityId={doc['id']}")["items"]
    assert [e["action"] for e in history].count("DELETE") == 1
    # The file of a Studies entry is deleted with its entry, on its page.
    form = {"text": "A study", "file": (io.BytesIO(_docx()), "study.docx")}
    entry = admin.client.post("/api/v1/library/studies", data=form, content_type="multipart/form-data",
                              headers={"X-CSRF-Token": admin.csrf}).get_json()
    refused = delete(admin, entry["file"]["documentId"])
    assert refused.status_code == 409 and refused.get_json()["code"] == "LIBRARY_ENTRY_FILE"


def test_projects_and_assets_have_their_own_documents(admin, head):
    """The Documents tab of a project or an asset (owner, 10 Dec 2026): documents linked to the record, listed by it,
    linked back to that tab, and kept within the record's department."""
    asset = admin.json("/api/v1/assets")["items"][0]
    project = admin.json("/api/v1/projects")["items"][0]
    for kind, record in (("ASSET", asset), ("PROJECT", project)):
        code = admin.json("/api/v1/documents/next-code")["code"]
        res = admin.post("/api/v1/documents", json={"code": code, "docType": "REPORT", "titleEn": "Inspection report",
                                                    "titleAr": "تقرير الفحص", "entityType": kind, "entityId": record["id"]})
        assert res.status_code == 201, res.get_json()
        doc = res.get_json()
        assert _upload(admin, doc["id"], b"%PDF-1.4 inspection").status_code == 201
        listed = admin.json(f"/api/v1/documents?entityType={kind}&entityId={record['id']}")["items"]
        assert code in [d["code"] for d in listed]
        assert all(d["linked"]["type"] == kind and d["linked"]["id"] == record["id"] for d in listed)
        added = next(d for d in listed if d["code"] == code)
        assert added["linked"]["link"].endswith("?tab=documents") and added["currentVersion"] == 1
    # A head of Group 2 cannot add a document to an asset of another group.
    other = next(a for a in admin.json("/api/v1/assets")["items"] if a["department"]["code"] != "G2")
    code = admin.json("/api/v1/documents/next-code")["code"]
    refused = head.post("/api/v1/documents", json={"code": code, "docType": "REPORT", "titleEn": "Report",
                                                   "titleAr": "تقرير", "entityType": "ASSET", "entityId": other["id"]})
    assert refused.status_code in (403, 404)


def _attach(api, entity_type, entity_id, data=b"%PDF-1.4 attachment", name="Site survey.pdf", doc_type="REPORT", **extra):
    form = {"entityType": entity_type, "entityId": str(entity_id), "docType": doc_type, "file": (io.BytesIO(data), name),
            **extra}
    return api.client.post("/api/v1/documents/upload", data=form, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": api.csrf})


def test_every_add_form_can_attach_files(admin, staff, viewer, head, commander):
    """Attachments in every add form (owner, 10 Dec 2026: "any insert button must include attachment feature with the
    rules that we agreed"): each file chosen with a new record becomes one of its documents in one request, named after
    the file; the first file is adding (edit.documents, the record's department), a later one is a change; milestones,
    risks, issues and development opportunities hold documents too."""
    project = admin.json("/api/v1/projects")["items"][0]
    detail = admin.json(f"/api/v1/projects/{project['id']}")
    milestone = admin.post("/api/v1/milestones", json={
        "projectId": project["id"], "nameEn": "Attachment check", "nameAr": "فحص المرفقات", "statusCode": "NOT_STARTED",
        "plannedStartDate": "2027-01-01", "plannedEndDate": "2027-02-01", "progressPct": 0, "isMajor": False}).get_json()
    records = {"PROJECT": project["id"], "ASSET": admin.json("/api/v1/assets")["items"][0]["id"],
               "CAPABILITY_MODEL": admin.json("/api/v1/models")["items"][0]["id"],
               "CAPABILITY_REQUIREMENT": admin.json("/api/v1/requirements")["items"][0]["id"],
               "MILESTONE": milestone["id"], "RISK": detail["risks"][0]["id"], "ISSUE": detail["issues"][0]["id"],
               "DEVELOPMENT_OPPORTUNITY": admin.json("/api/v1/development")["items"][0]["id"]}
    for kind, record_id in records.items():
        res = _attach(staff, kind, record_id)                              # add-only: the first file is adding
        assert res.status_code == 201, (kind, res.get_json())
        doc = res.get_json()
        assert doc["linked"]["type"] == kind and doc["linked"]["id"] == record_id and doc["currentVersion"] == 1
        assert doc["titleEn"] == doc["titleAr"] == "Site survey" and doc["docType"] == "REPORT"
        listed = admin.json(f"/api/v1/documents?entityType={kind}&entityId={record_id}")["items"]
        assert doc["code"] in [d["code"] for d in listed]
        assert admin.json(f"/api/v1/documents/{doc['id']}")["versions"][0]["fileName"] == "Site survey.pdf"
    assert doc["linked"]["link"] == "/development"
    risk_doc = admin.json(f"/api/v1/documents?entityType=RISK&entityId={records['RISK']}")["items"][0]
    assert risk_doc["linked"]["link"] == f"/projects/{project['id']}?tab=risks"
    assert risk_doc["department"] == detail["department"]
    # Titles when given; a second file of the same document is a change (records.change), as agreed.
    titled = _attach(admin, "PROJECT", project["id"], titleEn="Survey", titleAr="مسح").get_json()
    assert (titled["titleEn"], titled["titleAr"]) == ("Survey", "مسح")
    assert _upload(staff, doc["id"], b"%PDF-1.4 second").status_code == 403
    assert _upload(admin, doc["id"], b"%PDF-1.4 second").status_code == 201
    # Refused: no permission, another group's record, a scan or library kind, the library, a file that is not allowed;
    # nothing is left behind.
    before = len(admin.json(f"/api/v1/documents?entityType=PROJECT&entityId={project['id']}")["items"])
    assert _attach(viewer, "PROJECT", project["id"]).status_code == 403
    other = next(p for p in admin.json("/api/v1/projects")["items"] if p["department"]["code"] != "G2")
    assert _attach(head, "PROJECT", other["id"]).status_code in (403, 404)
    other_risk = admin.json(f"/api/v1/projects/{other['id']}")["risks"]
    if other_risk:
        assert _attach(head, "RISK", other_risk[0]["id"]).status_code in (403, 404)
    assert _attach(admin, "PROJECT", project["id"], doc_type="GOLDEN_TRIAL").status_code == 400
    assert _attach(admin, "PROJECT", project["id"], doc_type="STUDY").status_code == 400
    assert _attach(admin, "LIBRARY", 1).status_code == 400
    assert _attach(admin, "PROJECT", 99999999).status_code == 400
    assert _attach(admin, "PROJECT", project["id"], data=b"MZ\x90 not a pdf", name="tool.pdf").status_code == 400
    assert len(admin.json(f"/api/v1/documents?entityType=PROJECT&entityId={project['id']}")["items"]) == before
    # Kept in the user tracking as an upload of the record, with the file's name.
    uploads = [r for r in commander.json(f"/api/v1/tracking/actions?user={staff.user['id']}&kind=FILES&size=100")["items"]
               if r["action"] == "UPLOAD"]
    assert {r["entityType"] for r in uploads if r["outcome"] == "DONE"} >= {"PROJECT", "RISK", "MILESTONE"}


def _docx() -> bytes:
    import zipfile
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", "<x/>")
    return buffer.getvalue()


def test_upload_type_is_decided_from_the_bytes(admin):
    doc_id = admin.json("/api/v1/documents")["items"][0]["id"]
    assert _upload(admin, doc_id, b"MZ\x90\x00 not a pdf", name="report.pdf").status_code == 400
    assert _upload(admin, doc_id, b"plain text\nline", name="notes.txt").status_code == 201


def test_upload_needs_the_documents_permission(viewer, admin):
    doc_id = admin.json("/api/v1/documents")["items"][0]["id"]
    assert _upload(viewer, doc_id, b"%PDF-1.4 x").status_code == 403


def test_documents_follow_the_department_scope(head, admin):
    project_docs = [d for d in admin.json("/api/v1/documents")["items"] if d["department"]]
    other = next(d for d in project_docs if d["department"]["code"] != "G2")
    assert head.get(f"/api/v1/documents/{other['id']}").status_code == 404
    assert all(d["department"] is None or d["department"]["code"] == "G2" for d in head.json("/api/v1/documents")["items"])


def test_alerts_are_role_based_and_acknowledged_per_user(admin, commander, staff):
    types_admin = {a["type"] for a in admin.json("/api/v1/alerts")["items"]}
    types_user = {a["type"] for a in staff.json("/api/v1/alerts")["items"]}  # the field ones, not the budget
    assert "SPARE_PARTS_SHORTAGE" in types_user and "BUDGET_OVERRUN" not in types_user
    assert "BUDGET_OVERRUN" in types_admin
    before = commander.json("/api/v1/alerts/count")["open"]
    key = commander.json("/api/v1/alerts")["items"][0]["key"]
    assert commander.post("/api/v1/alerts/acknowledge", json={"keys": [key]}).status_code == 200
    assert commander.json("/api/v1/alerts/count")["open"] == before - 1
    assert admin.json("/api/v1/alerts?open=true")["open"] == admin.json("/api/v1/alerts/count")["open"]


def test_alert_rule_change_hides_a_type(admin, commander, staff):
    assert any(a["type"] == "PROJECT_DELAYED" for a in commander.json("/api/v1/alerts")["items"])
    rules = {r["type"]: r for r in admin.json("/api/v1/alert-rules")["items"]}
    rule = rules["PROJECT_DELAYED"]
    res = admin.put("/api/v1/alert-rules/PROJECT_DELAYED", json={"roles": ["SYS_ADMIN"], "enabled": True,
                                                                 "version": rule["version"]})
    assert res.status_code == 200, res.get_json()
    assert not any(a["type"] == "PROJECT_DELAYED" for a in commander.json("/api/v1/alerts")["items"])
    assert staff.put("/api/v1/alert-rules/PROJECT_DELAYED", json={"roles": [], "enabled": False}).status_code == 403


def test_settings_lists_are_admin_only_and_audited(admin, capability):
    assert capability.get("/api/v1/admin/lists/sites").status_code == 403
    res = admin.post("/api/v1/admin/lists/sites", json={"code": "NSB", "nameEn": "New Sea Base", "nameAr": "قاعدة بحرية جديدة"})
    assert res.status_code == 201, res.get_json()
    site = res.get_json()
    upd = admin.patch(f"/api/v1/admin/lists/sites/{site['id']}", json={"nameEn": "North Sea Base", "version": site["version"]})
    assert upd.status_code == 200 and upd.get_json()["nameEn"] == "North Sea Base"
    events = admin.json("/api/v1/audit?entityType=SITE")["items"]
    assert any(e["action"] == "UPDATE" for e in events)
    assert any(s["code"] == "NSB" for s in admin.json("/api/v1/lookups")["sites"])


def test_status_codes_are_fixed_once_created(admin):
    status = next(s for s in admin.json("/api/v1/admin/lists/statuses")["items"] if s["code"] == "READY")
    res = admin.patch(f"/api/v1/admin/lists/statuses/{status['id']}", json={"code": "READY_NOW", "version": status["version"]})
    assert res.status_code == 409


def test_workflow_stages_can_be_reordered(admin):
    types = admin.json("/api/v1/admin/lists/projectTypes")["items"]
    trials = next(ty for ty in types if ty["code"] == "TRIALS")
    stages = [s for s in admin.json("/api/v1/admin/lists/stages")["items"] if s["projectTypeId"] == trials["id"]]
    ids = [s["id"] for s in sorted(stages, key=lambda s: s["sortOrder"])]
    res = admin.put(f"/api/v1/admin/project-types/{trials['id']}/stage-order", json={"stageIds": list(reversed(ids))})
    assert res.status_code == 200
    assert [s["id"] for s in sorted(res.get_json()["items"], key=lambda s: s["sortOrder"])] == list(reversed(ids))


def test_role_permissions_are_editable_and_take_effect(admin, app):
    from tests.conftest import Api
    roles = {r["code"]: r for r in admin.json("/api/v1/admin/roles")["items"]}
    viewer_role = roles["VIEWER"]
    res = admin.patch(f"/api/v1/admin/roles/{viewer_role['id']}", json={"permissions": ["view", "reports.view", "export"],
                                                                        "version": viewer_role["version"]})
    assert res.status_code == 200
    viewer = Api(app, "mock.viewer")
    assert "export" in viewer.user["permissions"]
    assert viewer.get("/api/v1/assets.csv").status_code == 200
    sys_role = roles["SYS_ADMIN"]
    assert admin.patch(f"/api/v1/admin/roles/{sys_role['id']}", json={"permissions": ["view"]}).status_code == 409


def test_appearance_theme_is_public_and_admin_only_to_change(admin, capability, anon):
    theme = anon.json("/api/v1/appearance")["theme"]
    assert theme == {"sidebar": "#142029", "primary": "#142029", "accent": "#b9995a", "background": "#f3f1ec"}
    green = {"sidebar": "#1f2b1d", "primary": "#2c3d29", "accent": "#b5a46a", "background": "#f1f0ea"}
    assert capability.put("/api/v1/settings/ui.theme", json={"value": green, "version": 0}).status_code == 403
    assert admin.put("/api/v1/settings/ui.theme", json={"value": {**green, "accent": "gold"}, "version": 0}).status_code == 400
    res = admin.put("/api/v1/settings/ui.theme", json={"value": green, "version": 0, "reason": "Green theme"})
    assert res.status_code == 200, res.get_json()
    assert anon.json("/api/v1/appearance")["theme"] == green

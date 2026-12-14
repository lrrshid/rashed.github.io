"""Unit abilities «قدرات الوحدات» (owner, 10 Dec 2026): the sixteen units of the circle, renamed on the page, and inside
each unit its key models, budget, the capabilities being added, their daily tracking and their workflow; the Key models
and Budget tabs take PDF, Word or Excel files. 14 Dec 2026: each capability is chosen from the capability list (eleven,
changed by the System administrator only) and has its acquisition plan, the owner's three-phase table with its
«attachment» cells and pictures."""
from __future__ import annotations

import io
import zipfile

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n picture"
SLOTS = ("UCAP_PUBLIC_OPINION", "UCAP_GOLDEN_SAMPLE", "UCAP_TRIAL_FORM", "UCAP_TRIAL_REPORT", "UCAP_DIRECTIVES",
         "UCAP_HANDOVER")


def _unit(api, n=1):
    return next(u for u in api.json(f"{API}/units")["items"] if u["code"] == f"UNIT-{n:02d}")


def _item(api, n=1):
    return next(i for i in api.json(f"{API}/capability-list")["items"] if i["code"] == f"CAP-{n:02d}")


def _slot(api, entity_type, entity_id, doc_type, data, name):
    form = {"entityType": entity_type, "entityId": str(entity_id), "docType": doc_type, "file": (io.BytesIO(data), name)}
    return api.client.post(f"{API}/attachments", data=form, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": api.csrf})


def _docx() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", "<x/>")
    return buffer.getvalue()


def _attach(api, entity_type, entity_id, doc_type, data, name):
    form = {"entityType": entity_type, "entityId": str(entity_id), "docType": doc_type, "file": (io.BytesIO(data), name)}
    return api.client.post(f"{API}/documents/upload", data=form, content_type="multipart/form-data",
                           headers={"X-CSRF-Token": api.csrf})


def _version(api, doc_id, data, name):
    return api.client.post(f"{API}/documents/{doc_id}/versions", data={"file": (io.BytesIO(data), name)},
                           content_type="multipart/form-data", headers={"X-CSRF-Token": api.csrf})


def test_the_sixteen_units_are_there_and_only_the_system_administrator_renames_them(admin, commander, capdev, staff,
                                                                                    viewer):
    """Owner, 14 Dec 2026: "only the admin can edit unit names": not even the other heads holding every permission."""
    units = admin.json(f"{API}/units")["items"]
    assert [u["code"] for u in units] == [f"UNIT-{i:02d}" for i in range(1, 17)]
    assert units[0]["nameEn"] == "Unit 1" and units[0]["nameAr"] == "الوحدة 1"
    assert units[0]["capabilities"] == 0 and units[0]["lastUpdate"] is None
    unit = units[2]
    rename = {"nameEn": "Air Wing", "nameAr": "الجناح الجوي", "version": unit["version"]}
    assert staff.patch(f"{API}/units/{unit['id']}", json=rename).status_code == 403      # add and view only
    assert viewer.patch(f"{API}/units/{unit['id']}", json=rename).status_code == 403
    for head in (commander, capdev):
        refused = head.patch(f"{API}/units/{unit['id']}", json=rename)
        assert refused.status_code == 403 and "system administrator" in refused.get_json()["message"]
    assert admin.patch(f"{API}/units/{unit['id']}", json={"nameEn": "A", "version": unit["version"]}).status_code == 400
    res = admin.patch(f"{API}/units/{unit['id']}", json=rename)
    assert res.status_code == 200, res.get_json()
    assert (res.get_json()["nameEn"], res.get_json()["nameAr"]) == ("Air Wing", "الجناح الجوي")
    assert admin.patch(f"{API}/units/{unit['id']}", json=rename).status_code == 409        # stale version
    history = admin.json(f"{API}/history/CAPABILITY_UNIT/{unit['id']}")["items"]
    assert history[0]["action"] == "UPDATE"


def test_a_units_tabs_hold_its_key_models_budget_capabilities_daily_tracking_and_workflow(admin, staff, commander):
    unit, other = _unit(admin, 1), _unit(admin, 2)
    model = admin.json(f"{API}/models")["items"][0]
    # Key models: added by a role that adds and views; the same model twice is refused.
    res = staff.post(f"{API}/unit-key-models", json={"unitId": unit["id"], "modelId": model["id"], "quantity": 12})
    assert res.status_code == 201, res.get_json()
    key = res.get_json()
    assert key["model"]["id"] == model["id"] and key["quantity"] == 12
    assert staff.post(f"{API}/unit-key-models", json={"unitId": unit["id"], "modelId": model["id"]}).status_code == 409
    # Budget: a title in one language serves both; the allocated amount is needed.
    res = staff.post(f"{API}/unit-budget-lines", json={"unitId": unit["id"], "fiscalYear": 2027, "titleEn": "Spares",
                                                       "allocated": 500000, "spent": 125000})
    assert res.status_code == 201, res.get_json()
    assert res.get_json()["titleAr"] == "Spares" and res.get_json()["remaining"] == 375000
    assert staff.post(f"{API}/unit-budget-lines", json={"unitId": unit["id"], "fiscalYear": 2027, "titleEn": "x y",
                                                        "allocated": None}).status_code == 400
    assert staff.post(f"{API}/unit-budget-lines", json={"unitId": unit["id"], "fiscalYear": 2027,
                                                        "allocated": 5}).status_code == 400      # no title
    # Adding capability: chosen from the list, starts at the first stage of the workflow.
    item = _item(staff, 1)
    new = {"unitId": unit["id"], "titleEn": "Night surveillance", "titleAr": "المراقبة الليلية", "modelId": model["id"],
           "quantity": 4, "targetDate": "2027-06-30"}
    assert staff.post(f"{API}/unit-capabilities", json=new).status_code == 400            # not chosen from the list
    res = staff.post(f"{API}/unit-capabilities", json={**new, "listItemId": item["id"]})
    assert res.status_code == 201, res.get_json()
    cap = res.get_json()
    assert cap["stage"] == "REQUEST" and cap["stageIndex"] == 1 and cap["latest"] is None
    assert cap["listItem"]["id"] == item["id"] and cap["titleEn"] == "Night surveillance"
    # Daily tracking: about one of the unit's capabilities, never another unit's.
    other_cap = staff.post(f"{API}/unit-capabilities", json={"unitId": other["id"], "listItemId": item["id"],
                                                             "titleEn": "Other unit's"}).get_json()
    daily = {"unitId": unit["id"], "unitCapabilityId": cap["id"], "logDate": "2026-12-09", "statusCode": "ON_TRACK",
             "progressPct": 20, "note": "Requirement drafted"}
    assert staff.post(f"{API}/unit-daily-logs", json=daily).status_code == 201
    assert staff.post(f"{API}/unit-daily-logs", json={**daily, "logDate": "2026-12-10", "statusCode": "AT_RISK",
                                                      "progressPct": 25, "note": "Waiting for approval"}).status_code == 201
    assert staff.post(f"{API}/unit-daily-logs", json={**daily, "unitCapabilityId": other_cap["id"]}).status_code == 400
    assert staff.post(f"{API}/unit-daily-logs", json={**daily, "statusCode": "LOST"}).status_code == 400
    # Changing is records.change: the workflow moves on only by the heads.
    move = {"stageCode": "STUDY", "version": cap["version"]}
    assert staff.patch(f"{API}/unit-capabilities/{cap['id']}", json=move).status_code == 403
    assert admin.patch(f"{API}/unit-capabilities/{cap['id']}", json={"stageCode": "NOWHERE"}).status_code == 400
    moved = admin.patch(f"{API}/unit-capabilities/{cap['id']}", json=move)
    assert moved.status_code == 200 and moved.get_json()["stage"] == "STUDY"
    # The page: every figure from these rows.
    page = admin.json(f"{API}/units/{unit['id']}")
    assert page["keyModels"][0]["id"] == key["id"] and page["capabilities"][0]["id"] == cap["id"]
    assert page["capabilities"][0]["latest"] == {"date": "2026-12-10", "status": "AT_RISK", "progressPct": 25}
    assert [d["date"] for d in page["dailyLogs"]] == ["2026-12-10", "2026-12-09"]
    assert page["budget"]["years"] == [{"year": 2027, "allocated": 500000.0, "spent": 125000.0, "lines": 1,
                                        "remaining": 375000.0}]
    assert {s["code"]: s["count"] for s in page["stages"]}["STUDY"] == 1
    assert (page["keyModels"] and page["capabilities"] and page["lastUpdate"]) and page["budgetAllocated"] == 500000.0
    # Archiving a line (records.change) takes it off the page.
    assert staff.post(f"{API}/unit-key-models/{key['id']}/archive", json={"archived": True}).status_code == 403
    assert admin.post(f"{API}/unit-key-models/{key['id']}/archive", json={"archived": True}).status_code == 200
    assert admin.json(f"{API}/units/{unit['id']}")["keyModels"] == []
    # Kept in the user tracking.
    rows = commander.json(f"{API}/tracking/actions?user={staff.user['id']}&size=100")["items"]
    assert {"UNIT_KEY_MODEL", "UNIT_BUDGET_LINE", "UNIT_CAPABILITY", "UNIT_DAILY_LOG"} <= {
        r["entityType"] for r in rows if r["action"] == "CREATE" and r["outcome"] == "DONE"}


def test_key_models_and_budget_take_pdf_word_or_excel_files(admin, staff, viewer):
    unit = _unit(admin, 5)
    project = admin.json(f"{API}/projects")["items"][0]
    res = _attach(staff, "CAPABILITY_UNIT", unit["id"], "UNIT_KEY_MODELS", b"%PDF-1.4 key models", "Key models.pdf")
    assert res.status_code == 201, res.get_json()
    doc = res.get_json()
    assert doc["linked"]["link"] == f"/units/{unit['id']}?tab=models" and doc["department"] is None
    budget = _attach(staff, "CAPABILITY_UNIT", unit["id"], "UNIT_BUDGET", _docx(), "Budget 2027.docx")
    assert budget.status_code == 201 and budget.get_json()["linked"]["link"] == f"/units/{unit['id']}?tab=budget"
    listed = admin.json(f"{API}/documents?entityType=CAPABILITY_UNIT&entityId={unit['id']}&type=UNIT_BUDGET")["items"]
    assert [d["id"] for d in listed] == [budget.get_json()["id"]]
    # Only PDF, Word or Excel; only these two kinds on a unit, and never on another record.
    assert _attach(staff, "CAPABILITY_UNIT", unit["id"], "UNIT_BUDGET", b"\x89PNG\r\n\x1a\nimg", "photo.png").status_code == 400
    assert _attach(staff, "CAPABILITY_UNIT", unit["id"], "UNIT_BUDGET", b"a,b\n1,2", "sheet.csv").status_code == 400
    assert _attach(admin, "CAPABILITY_UNIT", unit["id"], "REPORT", b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _attach(admin, "PROJECT", project["id"], "UNIT_BUDGET", b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _attach(viewer, "CAPABILITY_UNIT", unit["id"], "UNIT_BUDGET", b"%PDF-1.4 x", "x.pdf").status_code == 403
    # The agreed rules: a later file is a change (records.change), and stays PDF, Word or Excel.
    assert _version(staff, doc["id"], b"%PDF-1.4 second", "second.pdf").status_code == 403
    assert _version(admin, doc["id"], b"\x89PNG\r\n\x1a\nimg", "photo.png").status_code == 400
    assert _version(admin, doc["id"], _docx(), "second.docx").status_code == 201


def test_the_capability_list_has_eleven_and_only_the_system_administrator_changes_it(admin, commander, staff, viewer):
    """Owner, 14 Dec 2026: "a tab which consist of 11 capability where the user can choose from, the admin can add or
    delete capability from the capability list menu"."""
    items = viewer.json(f"{API}/capability-list")["items"]
    assert [i["code"] for i in items] == [f"CAP-{i:02d}" for i in range(1, 12)]
    assert (items[0]["nameEn"], items[0]["nameAr"]) == ("Capability 1", "القدرة 1")
    new = {"nameEn": "Counter-drone", "nameAr": "مكافحة الطائرات المسيرة"}
    for refused in (staff, viewer, commander):                       # the other heads too
        assert refused.post(f"{API}/capability-list", json=new).status_code == 403
    res = admin.post(f"{API}/capability-list", json=new)
    assert res.status_code == 201, res.get_json()
    added = res.get_json()
    assert admin.post(f"{API}/capability-list", json={"nameEn": "counter-drone", "nameAr": "x y"}).status_code == 409
    assert commander.patch(f"{API}/capability-list/{added['id']}", json={"nameEn": "C-UAS"}).status_code == 403
    renamed = admin.patch(f"{API}/capability-list/{added['id']}", json={"nameEn": "C-UAS", "version": added["version"]})
    assert renamed.status_code == 200 and renamed.get_json()["nameEn"] == "C-UAS"
    assert [i["id"] for i in admin.json(f"{API}/capability-list")["items"]][-1] == added["id"]
    # Choosing from it: without a title, the capability takes the chosen one's name.
    unit = _unit(admin, 7)
    res = staff.post(f"{API}/unit-capabilities", json={"unitId": unit["id"], "listItemId": added["id"]})
    assert res.status_code == 201, res.get_json()
    cap = res.get_json()
    assert (cap["titleEn"], cap["titleAr"]) == ("C-UAS", "مكافحة الطائرات المسيرة")
    page = admin.json(f"{API}/units/{unit['id']}")
    listed = next(i for i in page["capabilityList"] if i["id"] == added["id"])
    assert [c["id"] for c in listed["capabilities"]] == [cap["id"]]
    # Deleting (archiving) it: off the list and the choices; the capability keeps it.
    assert commander.post(f"{API}/capability-list/{added['id']}/archive", json={"archived": True}).status_code == 403
    assert admin.post(f"{API}/capability-list/{added['id']}/archive", json={"archived": True}).status_code == 200
    assert added["id"] not in [i["id"] for i in admin.json(f"{API}/capability-list")["items"]]
    assert staff.post(f"{API}/unit-capabilities", json={"unitId": unit["id"], "listItemId": added["id"]}).status_code == 400
    kept = admin.json(f"{API}/unit-capabilities/{cap['id']}")
    assert kept["listItem"]["id"] == added["id"] and kept["listItem"]["archived"] is True
    history = admin.json(f"{API}/history/CAPABILITY_LIST_ITEM/{added['id']}")["items"]
    assert {h["action"] for h in history} >= {"CREATE", "UPDATE", "ARCHIVE"}


def test_a_capabilitys_acquisition_plan_has_three_phases_and_its_completion_is_weighted(admin, staff):
    """The owner's table: phase one (studies, trials and golden sample), two (the project's details), three (supply
    status and completion); the plan's completion is each phase's times its share (40 / 20 / 40, a business rule)."""
    unit = _unit(admin, 8)
    first = staff.post(f"{API}/unit-capabilities", json={"unitId": unit["id"], "listItemId": _item(staff, 2)["id"]})
    res = staff.post(f"{API}/unit-capabilities", json={
        "unitId": unit["id"], "listItemId": _item(staff, 3)["id"], "beneficiary": "Group 1", "components": "Development",
        "projectName": "Night watch", "description": "Thermal cameras", "origin": "Country / company",
        "localAgent": "Local agent", "phase1Pct": 100})
    assert first.status_code == 201 and res.status_code == 201, res.get_json()
    cap = res.get_json()
    assert cap["plan"]["projectName"] == "Night watch" and cap["plan"]["pct"] == 40
    phase2 = {"projectStatus": "Contracted", "contractNo": "PO-2027-15", "contractStart": "2027-01-01",
              "contractEnd": "2028-06-30", "maintenanceContract": "Two years", "contractManager": "Manager",
              "contractStatus": "Signed", "projectValue": 1000000, "projectSpent": 250000, "supplyYear": 2027,
              "supplyQ1": "4", "supplyQ2": "4", "supplyQ3": "2", "supplyQ4": "", "phase2Pct": 50,
              "version": cap["version"]}
    # Changing the plan is records.change; the dates and percentages are checked.
    assert staff.patch(f"{API}/unit-capabilities/{cap['id']}", json=phase2).status_code == 403
    assert admin.patch(f"{API}/unit-capabilities/{cap['id']}", json={**phase2, "contractEnd": "2026-12-31"}).status_code == 400
    assert admin.patch(f"{API}/unit-capabilities/{cap['id']}", json={**phase2, "phase2Pct": 101}).status_code == 400
    res = admin.patch(f"{API}/unit-capabilities/{cap['id']}", json=phase2)
    assert res.status_code == 200, res.get_json()
    res = admin.patch(f"{API}/unit-capabilities/{cap['id']}", json={
        "supplyStatus": "First batch delivered", "challenges": "Customs", "phase3Pct": 25, "notes": "On time",
        "version": res.get_json()["version"]})
    assert res.status_code == 200, res.get_json()
    sheet = admin.json(f"{API}/unit-capabilities/{cap['id']}")
    plan = sheet["plan"]
    assert sheet["number"] == 2 and sheet["unit"]["id"] == unit["id"] and sheet["notes"] == "On time"
    assert plan["projectRemaining"] == 750000 and plan["supplyQ4"] is None and plan["contractEnd"] == "2028-06-30"
    assert sheet["weights"] == {"phase1": 40, "phase2": 20, "phase3": 40}
    assert plan["pct"] == round((40 * 100 + 20 * 50 + 40 * 25) / 100)                       # 60
    assert sheet["attachments"] == {slot: None for slot in SLOTS} and sheet["pictures"] == []
    # The shares are a business rule (Settings), adding up to 100.
    rule = next(s for s in admin.json(f"{API}/settings")["items"] if s["key"] == "units.phase_weights")
    assert admin.put(f"{API}/settings/units.phase_weights",
                     json={"value": {"phase1": 50, "phase2": 50, "phase3": 50}, "version": rule["version"]}).status_code == 400
    assert admin.put(f"{API}/settings/units.phase_weights",
                     json={"value": {"phase1": 50, "phase2": 25, "phase3": 25}, "version": rule["version"]}).status_code == 200
    assert admin.json(f"{API}/unit-capabilities/{cap['id']}")["plan"]["pct"] == round((50 * 100 + 25 * 50 + 25 * 25) / 100)
    assert admin.json(f"{API}/units/{unit['id']}")["capabilities"][1]["plan"]["pct"] == 69


def test_the_plans_attachment_cells_and_pictures_follow_the_agreed_rules(admin, staff, viewer):
    unit = _unit(admin, 9)
    cap = staff.post(f"{API}/unit-capabilities", json={"unitId": unit["id"], "listItemId": _item(staff, 4)["id"]}).get_json()
    # An «attachment» cell: the first file is adding (edit.documents), a newer one is a change (records.change).
    res = _slot(staff, "UNIT_CAPABILITY", cap["id"], "UCAP_GOLDEN_SAMPLE", b"%PDF-1.4 golden sample", "Golden sample.pdf")
    assert res.status_code == 201, res.get_json()
    doc = res.get_json()
    assert doc["linked"]["link"] == f"/units/{unit['id']}/capabilities/{cap['id']}"
    assert _slot(staff, "UNIT_CAPABILITY", cap["id"], "UCAP_GOLDEN_SAMPLE", b"%PDF-1.4 second", "second.pdf").status_code == 403
    assert _slot(admin, "UNIT_CAPABILITY", cap["id"], "UCAP_GOLDEN_SAMPLE", b"%PDF-1.4 second", "second.pdf").status_code == 201
    assert _slot(staff, "UNIT_CAPABILITY", cap["id"], "UCAP_HANDOVER", _docx(), "Handover.docx").status_code == 201
    assert _slot(staff, "UNIT_CAPABILITY", cap["id"], "GOLDEN_TRIAL", b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _slot(viewer, "UNIT_CAPABILITY", cap["id"], "UCAP_TRIAL_FORM", b"%PDF-1.4 x", "x.pdf").status_code == 403
    # Pictures: PNG or JPEG only, and only on a capability; nothing else is added to a capability.
    res = _attach(staff, "UNIT_CAPABILITY", cap["id"], "UCAP_PHOTO", PNG, "front.png")
    assert res.status_code == 201, res.get_json()
    picture = res.get_json()
    assert _attach(staff, "UNIT_CAPABILITY", cap["id"], "UCAP_PHOTO", b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _version(admin, picture["id"], b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _attach(staff, "UNIT_CAPABILITY", cap["id"], "REPORT", b"%PDF-1.4 x", "x.pdf").status_code == 400
    assert _attach(staff, "CAPABILITY_UNIT", unit["id"], "UCAP_PHOTO", PNG, "x.png").status_code == 400
    assert admin.post(f"{API}/documents", json={"code": "DOC-UCAP-1", "titleEn": "Loose", "titleAr": "Loose",
                                                "docType": "UCAP_TRIAL_FORM", "entityType": "PROJECT",
                                                "entityId": admin.json(f"{API}/projects")["items"][0]["id"]}).status_code == 400
    sheet = admin.json(f"{API}/unit-capabilities/{cap['id']}")
    assert sheet["attachments"]["UCAP_GOLDEN_SAMPLE"]["version"] == 2
    assert sheet["attachments"]["UCAP_HANDOVER"]["fileName"] == "Handover.docx"
    assert sheet["attachments"]["UCAP_PUBLIC_OPINION"] is None
    assert [p["id"] for p in sheet["pictures"]] == [picture["id"]] and sheet["pictures"][0]["fileName"] == "front.png"

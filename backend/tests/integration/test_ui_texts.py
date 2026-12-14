"""Interface texts edited on the website (owner, 7 Dec 2026: the system administrator edits any text of the website and
it stays edited). Everyone reads them, the sign-in page included; only the System administrator role changes them (not
the other roles holding `admin`); every change
is audited and tracked; going back to the original archives the row, never deletes it."""
from __future__ import annotations

import sqlite3

from app.models import UiText
from tests.conftest import Api

API = "/api/v1/ui-texts"


def test_a_system_administrator_changes_a_text_for_everyone(admin, staff, anon):
    assert anon.json(API) == {"en": {}, "ar": {}}
    res = admin.put(f"{API}/en/nav.home", json={"value": "  Main page  ", "version": 0})
    assert res.status_code == 200, res.get_json()
    saved = res.get_json()
    assert saved["key"] == "nav.home" and saved["lang"] == "en" and saved["value"] == "Main page" and not saved["archived"]
    ar = admin.put(f"{API}/ar/dashboard.kpi.assets", json={"value": "مجموع الأصول", "version": 0})
    assert ar.status_code == 200
    # Everyone sees them: signed in or not (the sign-in page), each language its own.
    expected = {"en": {"nav.home": "Main page"}, "ar": {"dashboard.kpi.assets": "مجموع الأصول"}}
    assert anon.json(API) == expected and staff.json(API) == expected
    # Changed again: the version read last is needed.
    stale = admin.put(f"{API}/en/nav.home", json={"value": "Home page", "version": 0})
    assert stale.status_code == 409
    again = admin.put(f"{API}/en/nav.home", json={"value": "Home page", "version": saved["version"]})
    assert again.status_code == 200 and again.get_json()["version"] > saved["version"]
    listed = admin.json(f"{API}/changed")["items"]
    assert {(r["lang"], r["key"], r["value"]) for r in listed} == {("en", "nav.home", "Home page"),
                                                                   ("ar", "dashboard.kpi.assets", "مجموع الأصول")}
    assert all(r["updatedBy"] for r in listed)


def test_only_the_system_administrator_role_changes_texts(app, admin, commander, capdev, pm, staff, anon):
    # Owner: the System administrator role only. The commander and the heads hold `admin` too, and are still refused.
    for api in (commander, capdev, Api(app, "mock.security"), Api(app, "mock.unmanned"), pm, staff):
        assert api.put(f"{API}/en/nav.home", json={"value": "Hacked", "version": 0}).status_code == 403
        assert api.post(f"{API}/en/nav.home/archive", json={"archived": True}).status_code == 403
        assert api.get(f"{API}/changed").status_code == 403
    assert commander.get("/api/v1/admin/roles").status_code == 200   # the rest of Settings is unchanged for them
    assert anon.client.put(f"{API}/en/nav.home", json={"value": "Hacked"}).status_code in (401, 403)
    # The role preview is read-only, for texts too.
    preview = admin.put(f"{API}/en/nav.home", json={"value": "Previewed", "version": 0}, headers={"X-View-As": "USER"})
    assert preview.status_code == 403
    assert anon.json(API)["en"] == {}


def test_texts_are_checked(admin):
    for value in ("", "   ", 12, None, "x" * 2001, "bad\x00text"):
        res = admin.put(f"{API}/en/nav.home", json={"value": value, "version": 0})
        assert res.status_code == 400 and res.get_json()["fieldErrors"][0]["field"] == "value", value
    assert admin.put(f"{API}/fr/nav.home", json={"value": "Accueil", "version": 0}).status_code == 404
    assert admin.put(f"{API}/en/nav home", json={"value": "Home", "version": 0}).status_code == 404
    assert admin.put(f"{API}/en/nav.home", json={"value": "Line one\nline two", "version": 0}).status_code == 200


def test_back_to_the_original_archives_and_a_new_text_brings_it_back(app, admin, anon):
    first = admin.put(f"{API}/en/nav.reports", json={"value": "Reports", "version": 0}).get_json()
    reset = admin.post(f"{API}/en/nav.reports/archive", json={"archived": True, "version": first["version"]})
    assert reset.status_code == 200 and reset.get_json()["archived"]
    assert anon.json(API)["en"] == {} and admin.json(f"{API}/changed")["items"] == []
    assert admin.post(f"{API}/en/nav.unknown/archive", json={"archived": True}).status_code == 404
    back = admin.put(f"{API}/en/nav.reports", json={"value": "All reports", "version": reset.get_json()["version"]})
    assert back.status_code == 200 and not back.get_json()["archived"]
    assert anon.json(API)["en"] == {"nav.reports": "All reports"}
    with app.app_context():
        from app.extensions import db
        assert db.session().query(UiText).count() == 1   # one row, never deleted
    # Every step is in the audit trail.
    history = admin.json(f"/api/v1/audit?entityType=UI_TEXT&entityId={first['id']}")["items"]
    assert [e["action"] for e in history] == ["UPDATE", "ARCHIVE", "CREATE"]


def test_changes_are_tracked(admin, commander):
    admin.put(f"{API}/en/nav.home", json={"value": "Start", "version": 0})
    rows = commander.json(f"/api/v1/tracking/actions?user={admin.user['id']}&size=100")["items"]
    change = next(r for r in rows if r["entityType"] == "UI_TEXT")
    assert change["action"] == "UPDATE" and change["outcome"] == "DONE" and change["record"]["code"] == "nav.home"


def test_the_database_keeps_one_text_per_label_and_language(app, admin):
    admin.put(f"{API}/en/nav.home", json={"value": "Start", "version": 0})
    path = app.config["SETTINGS"].database_url.removeprefix("sqlite:///")
    with sqlite3.connect(path) as conn:
        user_id = conn.execute("SELECT id FROM APP_USER WHERE username = 'mock.admin'").fetchone()[0]
        stamp = "2026-12-07 08:00:00.000000"
        for lang, key in (("en", "nav.home"), ("fr", "nav.x"), ("en", "bad key")):
            try:
                conn.execute("INSERT INTO UI_TEXT (lang, text_key, value_text, created_at, updated_at, created_by, updated_by)"
                             " VALUES (?, ?, 'x', ?, ?, ?, ?)", (lang, key, stamp, stamp, user_id, user_id))
                raise AssertionError(f"{lang}/{key} was accepted")
            except sqlite3.IntegrityError:
                pass

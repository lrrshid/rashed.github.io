"""Interface texts edited on the website (owner, 7 Dec 2026: "the system administrator can edit any text in the website
and save it; it stays edited"). Every interface string is a label of frontend/js/labels*.js (Arabic twin under the same
key in js/i18n/ar/*.js). A system administrator turns on "Edit texts", clicks a text and writes another one; it is
kept here, one UI_TEXT row per label and language, and every browser shows it instead of the built-in text
(GET /ui-texts, public: the sign-in page uses it too). Going back to the built-in text archives the row: nothing is
deleted, and the audit trail keeps every version.

Names of records (assets, projects, lists...) are data, not labels: they are changed on their own forms."""
from __future__ import annotations

import re

from sqlalchemy import select

from ..core.clock import iso_utc
from ..exceptions import NotFound, StaleVersion, ValidationFailed
from ..models import AppUser, UiText
from ..schemas.common import text_length
from ..security.auth import require_edit_texts
from . import audit_service, context

LANGUAGES = ("en", "ar")
KEY_RE = re.compile(r"[A-Za-z0-9_.-]{1,200}")
MAX_TEXT = 2000
# Control characters other than a line break or a tab would only hide or garble a label.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _check_address(lang: str, key: str) -> None:
    if lang not in LANGUAGES:
        raise NotFound("That language was not found.")
    if not KEY_RE.fullmatch(key):
        raise NotFound("That text was not found.")


def _clean_value(value) -> str:
    if not isinstance(value, str):
        raise ValidationFailed.field("value", "Write the text.")
    value = value.strip()
    if not value:
        raise ValidationFailed.field("value", "Write the text, or go back to the original text.")
    if text_length(value) > MAX_TEXT:
        raise ValidationFailed.field("value", f"Must be at most {MAX_TEXT} characters.")
    if _CONTROL_RE.search(value):
        raise ValidationFailed.field("value", "The text contains characters that cannot be shown.")
    return value


def _row(lang: str, key: str, for_update: bool = False) -> UiText | None:
    query = select(UiText).where(UiText.lang == lang, UiText.text_key == key)
    if for_update:
        query = query.with_for_update(of=UiText.id)
    return context.session().scalar(query)


def dto(row: UiText, names: dict | None = None) -> dict:
    return {"id": str(row.id), "lang": row.lang, "key": row.text_key, "value": row.value_text, "version": row.version,
            "archived": row.archived_at is not None, "updatedAt": iso_utc(row.updated_at),
            "updatedBy": (names or {}).get(row.updated_by)}


def public_texts() -> dict:
    """The texts in effect, per language: {"en": {key: text}, "ar": {...}}. Nothing secret (they are on screen)."""
    out = {lang: {} for lang in LANGUAGES}
    for row in context.session().scalars(select(UiText).where(UiText.archived_at.is_(None))):
        out.setdefault(row.lang, {})[row.text_key] = row.value_text
    return out


def changed_texts(actor) -> dict:
    """Settings > Interface texts: every text changed and still in effect, newest change first."""
    require_edit_texts(actor)
    rows = list(context.session().scalars(
        select(UiText).where(UiText.archived_at.is_(None)).order_by(UiText.updated_at.desc(), UiText.id.desc())))
    ids = {r.updated_by for r in rows}
    names = {uid: name for uid, name in context.session().execute(
        select(AppUser.id, AppUser.display_name).where(AppUser.id.in_(ids)))} if ids else {}
    return {"items": [dto(r, names) for r in rows]}


def save(actor, lang: str, key: str, value, version: int | None) -> dict:
    """Show `value` instead of the built-in text of `key` in `lang`. version: the one last read (0 or None = never
    changed before); a text archived earlier is brought back with the new value."""
    require_edit_texts(actor)
    _check_address(lang, key)
    value = _clean_value(value)
    session = context.session()
    row = _row(lang, key, for_update=True)
    now = context.now()
    if row is None:
        if version not in (None, 0):
            raise StaleVersion()
        row = UiText(lang=lang, text_key=key, value_text=value)
        context.stamp_create(row, actor, now)
        session.add(row)
        session.flush()
        audit_service.record(actor, "CREATE", row, None, audit_service.snapshot(row), "Interface text")
    else:
        if version is not None and version != 0:
            context.check_version(row, version)
        elif version == 0 and row.archived_at is None:
            raise StaleVersion()  # someone changed this text since the page was opened
        if row.value_text != value or row.archived_at is not None:
            before = audit_service.snapshot(row)
            row.value_text = value
            row.archived_at = None
            row.archived_by = None
            context.stamp_update(row, actor, now)
            session.flush()
            audit_service.record(actor, "UPDATE", row, before, audit_service.snapshot(row), "Interface text")
    session.commit()
    return dto(row)


def reset(actor, lang: str, key: str, version: int | None) -> dict:
    """Back to the built-in text: the row is archived (kept for the history)."""
    require_edit_texts(actor)
    _check_address(lang, key)
    session = context.session()
    row = _row(lang, key, for_update=True)
    if row is None:
        raise NotFound("That text has not been changed.")
    if version is not None:
        context.check_version(row, version)
    if row.archived_at is None:
        before = audit_service.snapshot(row)
        now = context.now()
        row.archived_at = now
        row.archived_by = actor.id
        context.stamp_update(row, actor, now)
        session.flush()
        audit_service.record(actor, "ARCHIVE", row, before, audit_service.snapshot(row), "Back to the original text")
    session.commit()
    return dto(row)

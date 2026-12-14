"""Interface texts edited on the website (services/ui_text_service.py). Reading them is public (the sign-in page shows
them too); changing them is for the System administrator role only (security/auth.py can_edit_texts)."""
from __future__ import annotations

from functools import wraps

from flask import jsonify, request

from ...exceptions import ValidationFailed
from ...schemas.common import ApiModel, Query
from ...security import auth
from ...services import ui_text_service
from . import body, bp, user


def text_editor_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        auth.require_edit_texts(user())
        return view(*args, **kwargs)

    return wrapper


class UiTextUpdate(ApiModel):
    value: object
    version: int | None = None  # 0 or absent for a text never changed before


class UiTextArchive(ApiModel):
    archived: bool = True
    version: int | None = None


@bp.get("/ui-texts")
@auth.public
def get_ui_texts():
    Query(request.args, set())
    return jsonify(ui_text_service.public_texts())


@bp.get("/ui-texts/changed")
@text_editor_only
def list_ui_texts():
    Query(request.args, set())
    return jsonify(ui_text_service.changed_texts(user()))


@bp.put("/ui-texts/<lang>/<key>")
@text_editor_only
def update_ui_text(lang: str, key: str):
    data = UiTextUpdate.model_validate(body())
    return jsonify(ui_text_service.save(user(), lang, key, data.value, data.version))


@bp.post("/ui-texts/<lang>/<key>/archive")
@text_editor_only
def archive_ui_text(lang: str, key: str):
    """Back to the built-in text. Bringing a changed text back is done by saving it again (PUT)."""
    data = UiTextArchive.model_validate(body())
    if not data.archived:
        raise ValidationFailed.field("archived", "To show a changed text again, save it.")
    return jsonify(ui_text_service.reset(user(), lang, key, data.version))

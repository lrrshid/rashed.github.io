"""Unit abilities «قدرات الوحدات» (owner, 10 Dec 2026): the units around the "unit abilities" circle and, inside each,
its key models, budget lines, the capabilities being added to it, their daily tracking and their workflow. The files of
the Key models and Budget tabs are documents of the unit (document_service, UNIT_DOC_TYPES: PDF, Word or Excel).

A capability being added is chosen from the capability list (owner, 14 Dec 2026: eleven to start with; only the System
administrator adds, renames or deletes one) and has its acquisition plan: the owner's three-phase table, whose
«attachment» cells are document slots (document_service.SLOTS["UNIT_CAPABILITY"]) and whose pictures are UCAP_PHOTO
documents; its completion is each phase's completion times its share (APP_SETTING units.phase_weights).

Seen by everyone, like the capability models; edit.models adds lines, records.change changes, archives or restores
them (crud); only the System administrator renames a unit. Every figure on the page is computed here from these rows."""
from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import func, select

from ..core.clock import iso_utc
from ..exceptions import Duplicate, ValidationFailed
from ..models import (CapabilityListItem, CapabilityModel, CapabilityUnit, UnitBudgetLine, UnitCapability, UnitDailyLog,
                      UnitKeyModel)
from ..models.documents import UCAP_PHOTO
from ..models.units import DAILY_STATUSES, UNIT_STAGES
from ..schemas.dto import record_meta, sid
from ..security.auth import PERM_EDIT_MODELS, require_system_admin
from . import context, crud, document_service, lookup_service as lk, settings_service

PERMISSION = PERM_EDIT_MODELS
# The columns of a capability's acquisition plan, by phase (the owner's table); phase three's Notes are its notes.
PHASES = {
    1: ("beneficiary", "components", "project_name", "description", "origin", "local_agent", "phase1_pct"),
    2: ("project_status", "contract_no", "contract_start", "contract_end", "maintenance_contract", "contract_manager",
        "contract_status", "project_value", "project_spent", "supply_year", "supply_q1", "supply_q2", "supply_q3",
        "supply_q4", "phase2_pct"),
    3: ("supply_status", "challenges", "phase3_pct"),
}
PLAN_FIELDS = tuple(f for fields in PHASES.values() for f in fields)


def _active(model):
    return select(model).where(model.archived_at.is_(None))


def _unit(actor, unit_id: int, for_update: bool = False) -> CapabilityUnit:
    return crud.load(CapabilityUnit, unit_id, actor, "Unit", for_update=for_update)


def _titles(values: dict, current=None) -> None:
    """A title in English, Arabic or both (the missing one takes the other), 2 to 200 characters."""
    for key in ("title_en", "title_ar"):
        if key in values and values[key] is not None:
            values[key] = values[key].strip() or None
    en = values.get("title_en", current.title_en if current else None)
    ar = values.get("title_ar", current.title_ar if current else None)
    if not en and not ar:
        raise ValidationFailed.field("titleEn", "Write a title in English or Arabic.")
    for key, value in (("title_en", en), ("title_ar", ar)):
        if value is not None and len(value) < 2:
            raise ValidationFailed.field("titleEn" if key == "title_en" else "titleAr", "Must be at least 2 characters.")
    if current is None or "title_en" in values or "title_ar" in values:
        values["title_en"], values["title_ar"] = en or ar, ar or en


# ---------------------------------------------------------------- units

def unit_dto(u: CapabilityUnit, summary: dict | None = None) -> dict:
    return {"id": sid(u.id), "code": u.code, "nameEn": u.name_en, "nameAr": u.name_ar, "sortOrder": u.sort_order,
            **(summary or {}), **record_meta(u)}


def _summaries(unit_ids: list[int]) -> dict:
    """unit id -> the figures shown on its circle and at the top of its page."""
    session = context.session()
    out = {i: {"keyModels": 0, "capabilities": 0, "operational": 0, "budgetAllocated": 0.0, "budgetSpent": 0.0,
               "lastUpdate": None} for i in unit_ids}
    if not unit_ids:
        return out
    for unit_id, n in session.execute(select(UnitKeyModel.unit_id, func.count()).where(
            UnitKeyModel.archived_at.is_(None), UnitKeyModel.unit_id.in_(unit_ids)).group_by(UnitKeyModel.unit_id)):
        out[unit_id]["keyModels"] = n
    for unit_id, stage, n in session.execute(select(UnitCapability.unit_id, UnitCapability.stage_code, func.count()).where(
            UnitCapability.archived_at.is_(None), UnitCapability.unit_id.in_(unit_ids))
            .group_by(UnitCapability.unit_id, UnitCapability.stage_code)):
        out[unit_id]["capabilities"] += n
        if stage == "OPERATIONAL":
            out[unit_id]["operational"] += n
    for unit_id, allocated, spent in session.execute(select(
            UnitBudgetLine.unit_id, func.sum(UnitBudgetLine.allocated), func.sum(UnitBudgetLine.spent)).where(
            UnitBudgetLine.archived_at.is_(None), UnitBudgetLine.unit_id.in_(unit_ids)).group_by(UnitBudgetLine.unit_id)):
        out[unit_id]["budgetAllocated"] = float(allocated or 0)
        out[unit_id]["budgetSpent"] = float(spent or 0)
    for unit_id, last in session.execute(select(UnitDailyLog.unit_id, func.max(UnitDailyLog.log_date)).where(
            UnitDailyLog.archived_at.is_(None), UnitDailyLog.unit_id.in_(unit_ids)).group_by(UnitDailyLog.unit_id)):
        out[unit_id]["lastUpdate"] = last.isoformat() if last else None
    return out


def list_units(actor) -> dict:
    rows = list(context.session().scalars(select(CapabilityUnit).order_by(CapabilityUnit.sort_order, CapabilityUnit.id)))
    summaries = _summaries([u.id for u in rows])
    return {"items": [unit_dto(u, summaries[u.id]) for u in rows]}


def rename_unit(actor, unit_id: int, data) -> dict:
    """Only the System administrator renames a unit (owner, 14 Dec 2026: "only the admin can edit unit names")."""
    require_system_admin(actor, "rename a unit")
    u = _unit(actor, unit_id, for_update=True)
    changes = {k: v for k, v in data.changes().items() if k in ("name_en", "name_ar")}
    crud.update(actor, u, changes, PERMISSION, data.version, data.reason, department_ids=(None,))
    return get_unit(actor, u.id)


def get_unit(actor, unit_id: int) -> dict:
    u = _unit(actor, unit_id)
    session = context.session()
    key_models = list(session.scalars(_active(UnitKeyModel).where(UnitKeyModel.unit_id == u.id).order_by(UnitKeyModel.id)))
    lines = list(session.scalars(_active(UnitBudgetLine).where(UnitBudgetLine.unit_id == u.id)
                                 .order_by(UnitBudgetLine.fiscal_year.desc(), UnitBudgetLine.id)))
    capabilities = list(session.scalars(_active(UnitCapability).where(UnitCapability.unit_id == u.id)
                                        .order_by(UnitCapability.id)))
    logs = list(session.scalars(_active(UnitDailyLog).where(UnitDailyLog.unit_id == u.id)
                                .order_by(UnitDailyLog.log_date.desc(), UnitDailyLog.id.desc()).limit(500)))
    latest: dict = {}
    for log in logs:  # newest first: the first one seen per capability is its latest update
        if log.unit_capability_id is not None and log.unit_capability_id not in latest:
            latest[log.unit_capability_id] = log
    years: dict = defaultdict(lambda: {"allocated": 0.0, "spent": 0.0, "lines": 0})
    for line in lines:
        year = years[line.fiscal_year]
        year["allocated"] += float(line.allocated or 0)
        year["spent"] += float(line.spent or 0)
        year["lines"] += 1
    stages = Counter(c.stage_code for c in capabilities)
    weights = phase_weights()
    caps = [capability_dto(c, latest.get(c.id), weights) for c in capabilities]
    return {**unit_dto(u, _summaries([u.id])[u.id]),
            "keyModels": [key_model_dto(k) for k in key_models],
            "budget": {"lines": [budget_dto(b) for b in lines],
                       "years": [{"year": y, **v, "remaining": v["allocated"] - v["spent"]}
                                 for y, v in sorted(years.items(), reverse=True)]},
            "capabilities": caps,
            # The capability list with what this unit chose from each (the Capability list tab).
            "capabilityList": [{**item_dto(i), "capabilities": [c for c in caps if c["listItem"]
                                                                and c["listItem"]["id"] == sid(i.id)]}
                               for i in _items()],
            "dailyLogs": [daily_dto(log, capabilities) for log in logs],
            "stages": [{"code": s, "count": stages[s]} for s in UNIT_STAGES]}


# ---------------------------------------------------------------- the capability list

def item_dto(i: CapabilityListItem) -> dict:
    return {"id": sid(i.id), "code": i.code, "nameEn": i.name_en, "nameAr": i.name_ar, "sortOrder": i.sort_order,
            **record_meta(i)}


def _items() -> list:
    return list(context.session().scalars(_active(CapabilityListItem)
                                          .order_by(CapabilityListItem.sort_order, CapabilityListItem.id)))


def list_items(actor) -> dict:
    return {"items": [item_dto(i) for i in _items()]}


def _no_duplicate_item(values: dict, exclude_id: int | None = None) -> None:
    for key, field in (("name_en", "nameEn"), ("name_ar", "nameAr")):
        if values.get(key) is None:
            continue
        query = _active(CapabilityListItem).where(func.lower(getattr(CapabilityListItem, key)) == values[key].lower())
        if exclude_id is not None:
            query = query.where(CapabilityListItem.id != exclude_id)
        if context.session().scalars(query).first() is not None:
            raise Duplicate.field(field, "This capability is already on the list.")


def create_item(actor, data) -> dict:
    """Adding a capability to the list: the System administrator only (owner: "the admin can add or delete")."""
    require_system_admin(actor, "change the capability list")
    values = {"name_en": data.name_en.strip(), "name_ar": data.name_ar.strip()}
    _no_duplicate_item(values)
    from .project_service import next_code
    last = context.session().scalar(select(func.max(CapabilityListItem.sort_order))) or 0
    item = CapabilityListItem(code=next_code(CapabilityListItem, "CAP"), sort_order=last + 1, **values)
    crud.create(actor, item, PERMISSION)
    return item_dto(item)


def update_item(actor, item_id: int, data) -> dict:
    require_system_admin(actor, "change the capability list")
    item = crud.load(CapabilityListItem, item_id, actor, "Capability", for_update=True)
    changes = {k: v.strip() for k, v in data.changes().items() if k in ("name_en", "name_ar") and v is not None}
    _no_duplicate_item(changes, item.id)
    crud.update(actor, item, changes, PERMISSION, data.version, data.reason, department_ids=(None,))
    return item_dto(item)


def archive_item(actor, item_id: int, archived: bool, version, reason) -> dict:
    """Deleting a capability from the list archives it: it leaves the list and the choices; the capabilities that
    chose it keep it, and the audit history keeps it."""
    require_system_admin(actor, "change the capability list")
    item = crud.load(CapabilityListItem, item_id, actor, "Capability", for_update=True)
    crud.set_archived(actor, item, archived, PERMISSION, version, reason)
    return item_dto(item)


def _item_ref(item_id: int | None) -> dict | None:
    item = context.session().get(CapabilityListItem, item_id) if item_id is not None else None
    return {"id": sid(item.id), "code": item.code, "nameEn": item.name_en, "nameAr": item.name_ar,
            "archived": item.archived_at is not None} if item else None


# ---------------------------------------------------------------- a capability's acquisition plan

def phase_weights() -> dict:
    return settings_service.get("units.phase_weights")


def plan_pct(c: UnitCapability, weights: dict) -> int:
    """The acquisition plan's completion: each phase's completion times its share (units.phase_weights)."""
    total = sum(weights.values()) or 100
    return round(sum(weights[f"phase{n}"] * (getattr(c, f"phase{n}_pct") or 0) for n in PHASES) / total)


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part.title() for part in rest)


def plan_dto(c: UnitCapability, weights: dict) -> dict:
    out = {}
    for field in PLAN_FIELDS:
        value = getattr(c, field)
        out[_camel(field)] = value.isoformat() if hasattr(value, "isoformat") else value
    out["projectRemaining"] = (None if c.project_value is None and c.project_spent is None
                               else (c.project_value or 0) - (c.project_spent or 0))
    out["pct"] = plan_pct(c, weights)
    return out


def get_capability(actor, cap_id: int) -> dict:
    """A capability being added and its acquisition plan: the three phases, the files of its «attachment» cells, its
    pictures, its number in the unit (the table's No.) and the phases' shares."""
    c = crud.load(UnitCapability, cap_id, actor, "Capability")
    session = context.session()
    unit = session.get(CapabilityUnit, c.unit_id)
    latest = session.scalars(_active(UnitDailyLog).where(UnitDailyLog.unit_capability_id == c.id)
                             .order_by(UnitDailyLog.log_date.desc(), UnitDailyLog.id.desc())).first()
    ids = list(session.scalars(select(UnitCapability.id).where(UnitCapability.unit_id == c.unit_id,
                                                               UnitCapability.archived_at.is_(None))
                               .order_by(UnitCapability.id)))
    weights = phase_weights()
    files = document_service.slot_status("UNIT_CAPABILITY", [c.id]).get(c.id, {})
    return {**capability_dto(c, latest, weights),
            "unit": {"id": sid(unit.id), "code": unit.code, "nameEn": unit.name_en, "nameAr": unit.name_ar},
            "number": ids.index(c.id) + 1 if c.id in ids else None,
            "attachments": {slot: files.get(slot) for slot in document_service.SLOTS["UNIT_CAPABILITY"]},
            "pictures": document_service.pictures("UNIT_CAPABILITY", c.id, UCAP_PHOTO),
            "weights": weights}


# ---------------------------------------------------------------- the lines of a unit's tabs

def key_model_dto(k: UnitKeyModel) -> dict:
    return {"id": sid(k.id), "unitId": sid(k.unit_id), "model": lk.ref_id(CapabilityModel, k.model_id),
            "quantity": k.quantity, "notes": k.notes, **record_meta(k)}


def budget_dto(b: UnitBudgetLine) -> dict:
    return {"id": sid(b.id), "unitId": sid(b.unit_id), "fiscalYear": b.fiscal_year, "titleEn": b.title_en,
            "titleAr": b.title_ar, "allocated": b.allocated, "spent": b.spent,
            "remaining": (b.allocated or 0) - (b.spent or 0), "notes": b.notes, **record_meta(b)}


def capability_dto(c: UnitCapability, latest: UnitDailyLog | None = None, weights: dict | None = None) -> dict:
    return {"id": sid(c.id), "unitId": sid(c.unit_id), "titleEn": c.title_en, "titleAr": c.title_ar,
            "listItem": _item_ref(c.list_item_id),
            "model": lk.ref_id(CapabilityModel, c.model_id) if c.model_id else None, "quantity": c.quantity,
            "targetDate": c.target_date.isoformat() if c.target_date else None, "stage": c.stage_code,
            "stageIndex": UNIT_STAGES.index(c.stage_code) + 1, "stageCount": len(UNIT_STAGES), "notes": c.notes,
            "plan": plan_dto(c, weights or phase_weights()),
            "latest": {"date": latest.log_date.isoformat(), "status": latest.status_code,
                       "progressPct": latest.progress_pct} if latest else None, **record_meta(c)}


def daily_dto(log: UnitDailyLog, capabilities: list | None = None) -> dict:
    cap = next((c for c in capabilities or [] if c.id == log.unit_capability_id), None)
    if cap is None and log.unit_capability_id is not None:
        cap = context.session().get(UnitCapability, log.unit_capability_id)
    return {"id": sid(log.id), "unitId": sid(log.unit_id), "date": log.log_date.isoformat(),
            "capability": {"id": sid(cap.id), "titleEn": cap.title_en, "titleAr": cap.title_ar} if cap else None,
            "status": log.status_code, "progressPct": log.progress_pct, "note": log.note,
            "recordedAt": iso_utc(log.created_at), **record_meta(log)}


def _check_model(values: dict, current=None) -> None:
    if values.get("model_id") is not None:
        crud.check_ref(CapabilityModel, values["model_id"], "modelId", "Model",
                       current is not None and current.model_id == values["model_id"])


def _check_unit_capability(unit_id: int, values: dict, current=None) -> None:
    cap_id = values.get("unit_capability_id")
    if cap_id is None or (current is not None and current.unit_capability_id == cap_id):
        return
    cap = context.session().get(UnitCapability, cap_id)
    if cap is None or cap.unit_id != unit_id or cap.archived_at is not None:
        raise ValidationFailed.field("unitCapabilityId", "Choose a capability being added to this unit.")


def _check_list_item(values: dict, current=None) -> None:
    """A new capability is chosen from the list. Without a title of its own it takes the chosen capability's name, and
    follows a new choice while it still carries the old one's; both names emptied on a change take it again."""
    if (current is not None and ("title_en" in values or "title_ar" in values)
            and not values.get("title_en") and not values.get("title_ar")):
        chosen = values.get("list_item_id", current.list_item_id)
        item = context.session().get(CapabilityListItem, chosen) if chosen is not None else None
        if item is not None:
            values["title_en"], values["title_ar"] = item.name_en, item.name_ar
    if "list_item_id" not in values:
        return
    item_id = values["list_item_id"]
    if item_id is None:
        if current is None:
            raise ValidationFailed.field("listItemId", "Choose the capability from the list.")
        return
    if current is not None and current.list_item_id == item_id:
        return
    item = crud.check_ref(CapabilityListItem, item_id, "listItemId", "Capability")
    if current is None:
        if not values.get("title_en") and not values.get("title_ar"):
            values["title_en"], values["title_ar"] = item.name_en, item.name_ar
    elif "title_en" not in values and "title_ar" not in values and current.list_item_id is not None:
        old = context.session().get(CapabilityListItem, current.list_item_id)
        if old is not None and (current.title_en, current.title_ar) == (old.name_en, old.name_ar):
            values["title_en"], values["title_ar"] = item.name_en, item.name_ar


def _check_plan(values: dict, current=None) -> None:
    start = values.get("contract_start", current.contract_start if current else None)
    end = values.get("contract_end", current.contract_end if current else None)
    if start and end and end < start:
        raise ValidationFailed.field("contractEnd", "The contract cannot end before it starts.")


def _check_codes(values: dict) -> None:
    if "stage_code" in values and values["stage_code"] not in UNIT_STAGES:
        raise ValidationFailed.field("stageCode", "Choose a stage of the workflow.")
    if "status_code" in values and values["status_code"] not in DAILY_STATUSES:
        raise ValidationFailed.field("statusCode", "Choose a status.")


def _no_duplicate_model(unit_id: int, model_id: int, exclude_id: int | None = None) -> None:
    query = _active(UnitKeyModel).where(UnitKeyModel.unit_id == unit_id, UnitKeyModel.model_id == model_id)
    if exclude_id is not None:
        query = query.where(UnitKeyModel.id != exclude_id)
    if context.session().scalars(query).first() is not None:
        raise Duplicate.field("modelId", "This model is already a key model of the unit.")


# kind (address) -> (model, what, fields of the row, dto)
KINDS = {
    "unit-key-models": (UnitKeyModel, "Key model", ("model_id", "quantity", "notes"), key_model_dto),
    "unit-budget-lines": (UnitBudgetLine, "Budget line",
                          ("fiscal_year", "title_en", "title_ar", "allocated", "spent", "notes"), budget_dto),
    "unit-capabilities": (UnitCapability, "Capability",
                          ("list_item_id", "title_en", "title_ar", "model_id", "quantity", "target_date", "stage_code",
                           "notes") + PLAN_FIELDS,
                          capability_dto),
    "unit-daily-logs": (UnitDailyLog, "Daily update",
                        ("unit_capability_id", "log_date", "status_code", "progress_pct", "note"), daily_dto),
}


def _validate(kind: str, unit_id: int, values: dict, current=None) -> None:
    _check_codes(values)
    if kind == "unit-key-models":
        _check_model(values, current)
        if values.get("model_id") is not None:
            _no_duplicate_model(unit_id, values["model_id"], current.id if current else None)
    elif kind in ("unit-budget-lines", "unit-capabilities"):
        if kind == "unit-capabilities":
            _check_list_item(values, current)
            _check_plan(values, current)
        _titles(values, current)
        _check_model(values, current)
        spent = values.get("spent", current.spent if current and kind == "unit-budget-lines" else None)
        if kind == "unit-budget-lines" and values.get("allocated", current.allocated if current else 0) is None:
            raise ValidationFailed.field("allocated", "Write the amount allocated.")
        if spent is not None and spent < 0:
            raise ValidationFailed.field("spent", "Must be 0 or more.")
    elif kind == "unit-daily-logs":
        _check_unit_capability(unit_id, values, current)
        if "note" in values and (values["note"] is None or len(values["note"].strip()) < 2):
            raise ValidationFailed.field("note", "Write what happened (at least 2 characters).")


def create_line(actor, kind: str, data) -> dict:
    """Adding a line to a unit's tab: edit.models (a role that adds and views may add)."""
    model, what, fields, dto = KINDS[kind]
    unit = crud.check_ref(CapabilityUnit, data.unit_id, "unitId", "Unit", allow_archived=True)
    if unit is None:
        raise ValidationFailed.field("unitId", "Choose the unit.")
    values = {k: getattr(data, k) for k in fields}
    _validate(kind, unit.id, values)
    entity = model(unit_id=unit.id, **values)
    crud.create(actor, entity, PERMISSION)
    return dto(entity)


def _load_line(actor, kind: str, line_id: int, for_update: bool = False):
    model, what, _, _ = KINDS[kind]
    return crud.load(model, line_id, actor, what, for_update=for_update)


def update_line(actor, kind: str, line_id: int, data) -> dict:
    """Changing a line (and moving a capability along the workflow): records.change."""
    _, _, fields, dto = KINDS[kind]
    entity = _load_line(actor, kind, line_id, for_update=True)
    changes = {k: v for k, v in data.changes().items() if k in fields}
    _validate(kind, entity.unit_id, changes, entity)
    crud.update(actor, entity, changes, PERMISSION, data.version, data.reason, department_ids=(None,))
    return dto(entity)


def archive_line(actor, kind: str, line_id: int, archived: bool, version, reason) -> dict:
    _, _, _, dto = KINDS[kind]
    entity = _load_line(actor, kind, line_id, for_update=True)
    crud.set_archived(actor, entity, archived, PERMISSION, version, reason)
    return dto(entity)

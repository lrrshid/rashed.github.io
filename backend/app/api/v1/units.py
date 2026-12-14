"""Unit abilities (services/unit_service.py): the units, renaming one, and the lines of a unit's tabs: key models,
budget lines, capabilities being added (with their acquisition plan: GET /unit-capabilities/<id>) and daily updates;
the capability list a capability is chosen from (/capability-list, changed by the System administrator only). The files
of the Key models and Budget tabs go through POST /documents/upload (documentType UNIT_KEY_MODELS or UNIT_BUDGET); a
capability's «attachment» cells through POST /attachments (UCAP_* slots) and its pictures through POST /documents/upload
(UCAP_PHOTO)."""
from __future__ import annotations

from typing import Annotated, ClassVar, Literal

from flask import jsonify, request
from pydantic import BeforeValidator

from ...models import CapabilityListItem, CapabilityUnit, UnitBudgetLine, UnitCapability, UnitDailyLog, UnitKeyModel
from ...models.units import DAILY_STATUSES, UNIT_STAGES
from ...schemas.capability import ArchiveRequest, _upper
from ...schemas.common import (Amount, ApiModel, DateOnly, Id, PatchModel, Percent, Query, Reason, Version, _number,
                               optional_text, required_text)
from ...security.auth import PERM_VIEW, permission_required
from ...services import unit_service
from . import body, bp, created, user
from .admin import register_history

register_history("CAPABILITY_UNIT", CapabilityUnit, "Unit")
register_history("UNIT_KEY_MODEL", UnitKeyModel, "Key model")
register_history("UNIT_BUDGET_LINE", UnitBudgetLine, "Budget line")
register_history("UNIT_CAPABILITY", UnitCapability, "Capability")
register_history("UNIT_DAILY_LOG", UnitDailyLog, "Daily update")
register_history("CAPABILITY_LIST_ITEM", CapabilityListItem, "Capability of the list")

Stage = Annotated[Literal[UNIT_STAGES], BeforeValidator(_upper)]  # type: ignore[valid-type]
DailyStatus = Annotated[Literal[DAILY_STATUSES], BeforeValidator(_upper)]  # type: ignore[valid-type]
Year = Annotated[int, BeforeValidator(_number(2000, 2100, True))]
Name = required_text(2, 200)
Title = optional_text(200)
Notes = optional_text(2000)
OptionalQuantity = Annotated[int | None, BeforeValidator(_number(0, 100000, True))]
Short = optional_text(200)


class UnitRename(PatchModel):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("name_en", "name_ar")
    name_en: Name | None = None
    name_ar: Name | None = None
    reason: Reason = None
    version: Version | None = None


class KeyModelCreate(ApiModel):
    unit_id: Id
    model_id: Id
    quantity: OptionalQuantity = None
    notes: Notes = None


class KeyModelUpdate(PatchModel):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("model_id",)
    model_id: Id | None = None
    quantity: OptionalQuantity = None
    notes: Notes = None
    reason: Reason = None
    version: Version | None = None


class BudgetCreate(ApiModel):
    unit_id: Id
    fiscal_year: Year
    title_en: Title = None
    title_ar: Title = None
    allocated: Amount
    spent: Amount = None
    notes: Notes = None


class BudgetUpdate(PatchModel):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("fiscal_year", "allocated")
    fiscal_year: Year | None = None
    title_en: Title = None
    title_ar: Title = None
    allocated: Amount = None
    spent: Amount = None
    notes: Notes = None
    reason: Reason = None
    version: Version | None = None


class _Plan(ApiModel):
    """A capability's acquisition plan (the owner's table): phase one, two and three."""
    beneficiary: Short = None
    components: Short = None
    project_name: Short = None
    description: Notes = None
    origin: Short = None
    local_agent: Short = None
    phase1_pct: Percent = None
    project_status: Short = None
    contract_no: optional_text(100) = None
    contract_start: DateOnly = None
    contract_end: DateOnly = None
    maintenance_contract: optional_text(500) = None
    contract_manager: Short = None
    contract_status: optional_text(500) = None
    project_value: Amount = None
    project_spent: Amount = None
    supply_year: Year | None = None
    supply_q1: Short = None
    supply_q2: Short = None
    supply_q3: Short = None
    supply_q4: Short = None
    phase2_pct: Percent = None
    supply_status: Notes = None
    challenges: Notes = None
    phase3_pct: Percent = None


class CapabilityCreate(_Plan):
    unit_id: Id
    list_item_id: Id
    title_en: Title = None
    title_ar: Title = None
    model_id: Id | None = None
    quantity: OptionalQuantity = None
    target_date: DateOnly = None
    stage_code: Stage = "REQUEST"
    notes: Notes = None


class CapabilityUpdate(PatchModel, _Plan):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("stage_code", "list_item_id")
    list_item_id: Id | None = None
    title_en: Title = None
    title_ar: Title = None
    model_id: Id | None = None
    quantity: OptionalQuantity = None
    target_date: DateOnly = None
    stage_code: Stage | None = None
    notes: Notes = None
    reason: Reason = None
    version: Version | None = None


class DailyCreate(ApiModel):
    unit_id: Id
    unit_capability_id: Id | None = None
    log_date: DateOnly
    status_code: DailyStatus
    progress_pct: Percent = None
    note: required_text(2, 2000)


class DailyUpdate(PatchModel):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("log_date", "status_code", "note")
    unit_capability_id: Id | None = None
    log_date: DateOnly = None
    status_code: DailyStatus | None = None
    progress_pct: Percent = None
    note: required_text(2, 2000) | None = None
    reason: Reason = None
    version: Version | None = None


class ListItemCreate(ApiModel):
    name_en: Name
    name_ar: Name


class ListItemUpdate(PatchModel):
    REQUIRED_ON_PATCH: ClassVar[tuple[str, ...]] = ("name_en", "name_ar")
    name_en: Name | None = None
    name_ar: Name | None = None
    reason: Reason = None
    version: Version | None = None


# address -> (create body, update body)
_BODIES = {"unit-key-models": (KeyModelCreate, KeyModelUpdate), "unit-budget-lines": (BudgetCreate, BudgetUpdate),
           "unit-capabilities": (CapabilityCreate, CapabilityUpdate), "unit-daily-logs": (DailyCreate, DailyUpdate)}


@bp.get("/units")
@permission_required(PERM_VIEW)
def list_units():
    Query(request.args, set())
    return jsonify(unit_service.list_units(user()))


@bp.get("/units/<int:unit_id>")
@permission_required(PERM_VIEW)
def get_unit(unit_id: int):
    Query(request.args, set())
    return jsonify(unit_service.get_unit(user(), unit_id))


@bp.patch("/units/<int:unit_id>")
def update_unit(unit_id: int):
    """Renaming a unit (records.change)."""
    return jsonify(unit_service.rename_unit(user(), unit_id, UnitRename.model_validate(body())))


@bp.get("/unit-capabilities/<int:cap_id>")
@permission_required(PERM_VIEW)
def get_unit_capability(cap_id: int):
    """A capability being added to a unit and its acquisition plan (the owner's three-phase table)."""
    Query(request.args, set())
    return jsonify(unit_service.get_capability(user(), cap_id))


@bp.get("/capability-list")
@permission_required(PERM_VIEW)
def list_capability_list():
    Query(request.args, set())
    return jsonify(unit_service.list_items(user()))


@bp.post("/capability-list")
def create_capability_list_item():
    """Adding a capability to the list: the System administrator only."""
    result = unit_service.create_item(user(), ListItemCreate.model_validate(body()))
    return created(result, f"/api/v1/capability-list/{result['id']}")


@bp.patch("/capability-list/<int:item_id>")
def update_capability_list_item(item_id: int):
    return jsonify(unit_service.update_item(user(), item_id, ListItemUpdate.model_validate(body())))


@bp.post("/capability-list/<int:item_id>/archive")
def archive_capability_list_item(item_id: int):
    """Deleting a capability from the list (it is archived: the capabilities that chose it keep it)."""
    data = ArchiveRequest.model_validate(body())
    return jsonify(unit_service.archive_item(user(), item_id, data.archived, data.version, data.reason))


def _routes(kind: str, name: str) -> None:
    """POST /<kind>, PATCH /<kind>/<id>, POST /<kind>/<id>/archive, named create_/update_/archive_<name> so the user
    tracking knows them (tracking_service)."""
    create_body, update_body = _BODIES[kind]

    def create():
        result = unit_service.create_line(user(), kind, create_body.model_validate(body()))
        return created(result, f"/api/v1/{kind}/{result['id']}")

    def update(line_id: int):
        return jsonify(unit_service.update_line(user(), kind, line_id, update_body.model_validate(body())))

    def archive(line_id: int):
        data = ArchiveRequest.model_validate(body())
        return jsonify(unit_service.archive_line(user(), kind, line_id, data.archived, data.version, data.reason))

    bp.add_url_rule(f"/{kind}", f"create_{name}", create, methods=["POST"])
    bp.add_url_rule(f"/{kind}/<int:line_id>", f"update_{name}", update, methods=["PATCH"])
    bp.add_url_rule(f"/{kind}/<int:line_id>/archive", f"archive_{name}", archive, methods=["POST"])


for _kind, _name in (("unit-key-models", "unit_key_model"), ("unit-budget-lines", "unit_budget_line"),
                     ("unit-capabilities", "unit_capability"), ("unit-daily-logs", "unit_daily_log")):
    _routes(_kind, _name)

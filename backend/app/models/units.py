"""Unit abilities «قدرات الوحدات» (owner, 10 Dec 2026): the units around the "unit abilities" circle, each with its key
models, budget, the capabilities being added to it, the daily tracking of those capabilities and their workflow.
Units are seen by everyone, like the capability models (services/unit_service.py)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import ArchivableMixin, AuditedMixin, Base, IdType, Money, NamedMixin, code_column, id_column

# The workflow a capability being added to a unit goes through, in order (the Workflow tab's columns).
UNIT_STAGES = ("REQUEST", "STUDY", "APPROVAL", "ACQUISITION", "DELIVERY", "TESTING", "OPERATIONAL")
# How a capability stood on a day (Daily tracking).
DAILY_STATUSES = ("ON_TRACK", "AT_RISK", "DELAYED", "COMPLETED")


class CapabilityUnit(NamedMixin, AuditedMixin, Base):
    """One of the circles: its name is changed on the page (records.change); the units themselves come with the
    installation (seed/reference_data.py CAPABILITY_UNITS)."""

    __tablename__ = "capability_unit"

    id: Mapped[int] = id_column("capability_unit_seq")
    code: Mapped[str] = code_column()
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class UnitKeyModel(AuditedMixin, ArchivableMixin, Base):
    """A key capability model of a unit (Key models tab), with how many the unit holds or needs."""

    __tablename__ = "unit_key_model"

    id: Mapped[int] = id_column("unit_key_model_seq")
    unit_id: Mapped[int] = mapped_column(IdType, ForeignKey("capability_unit.id"), nullable=False)
    model_id: Mapped[int] = mapped_column(IdType, ForeignKey("capability_model.id"), nullable=False)
    quantity: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String(2000))


class UnitBudgetLine(AuditedMixin, ArchivableMixin, Base):
    """A line of a unit's budget (Budget tab): a fiscal year's item, the amount allocated and the amount spent."""

    __tablename__ = "unit_budget_line"

    id: Mapped[int] = id_column("unit_budget_line_seq")
    unit_id: Mapped[int] = mapped_column(IdType, ForeignKey("capability_unit.id"), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    title_en: Mapped[str] = mapped_column(String(200), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    allocated: Mapped[float] = mapped_column(Money, nullable=False)
    spent: Mapped[float | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(String(2000))


class CapabilityListItem(NamedMixin, AuditedMixin, ArchivableMixin, Base):
    """One capability of the list a unit's new capability is chosen from (owner, 14 Dec 2026: "add a tab which consist
    of 11 capability where the user can choose from, the admin can add or delete capability from the capability list
    menu"). Eleven come with the installation (seed/reference_data.py CAPABILITY_LIST); only the System administrator
    adds, renames or deletes one (deleting archives it: the capabilities that chose it keep it)."""

    __tablename__ = "capability_list_item"

    id: Mapped[int] = id_column("capability_list_item_seq")
    code: Mapped[str] = code_column()
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class UnitCapability(AuditedMixin, ArchivableMixin, Base):
    """A capability being added to a unit (Adding capability tab), chosen from the capability list, at a stage of the
    workflow (UNIT_STAGES), with its acquisition plan: the owner's three-phase table (14 Dec 2026), whose «attachment»
    cells are slots of documents (document_service.SLOTS["UNIT_CAPABILITY"]) and whose pictures are UCAP_PHOTO
    documents."""

    __tablename__ = "unit_capability"

    id: Mapped[int] = id_column("unit_capability_seq")
    unit_id: Mapped[int] = mapped_column(IdType, ForeignKey("capability_unit.id"), nullable=False)
    list_item_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("capability_list_item.id"))
    title_en: Mapped[str] = mapped_column(String(200), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    model_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("capability_model.id"))
    quantity: Mapped[int | None] = mapped_column(Integer)
    target_date: Mapped[date | None] = mapped_column(Date)
    stage_code: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(2000))  # also the Notes of phase three
    # Phase one: studies, trials and the golden sample.
    beneficiary: Mapped[str | None] = mapped_column(String(200))
    components: Mapped[str | None] = mapped_column(String(200))
    project_name: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(2000))
    origin: Mapped[str | None] = mapped_column(String(200))
    local_agent: Mapped[str | None] = mapped_column(String(200))
    phase1_pct: Mapped[int | None] = mapped_column(Integer)
    # Phase two: the important details of the project (its contract and supply plan).
    project_status: Mapped[str | None] = mapped_column(String(200))
    contract_no: Mapped[str | None] = mapped_column(String(100))
    contract_start: Mapped[date | None] = mapped_column(Date)
    contract_end: Mapped[date | None] = mapped_column(Date)
    maintenance_contract: Mapped[str | None] = mapped_column(String(500))
    contract_manager: Mapped[str | None] = mapped_column(String(200))
    contract_status: Mapped[str | None] = mapped_column(String(500))
    project_value: Mapped[float | None] = mapped_column(Money)
    project_spent: Mapped[float | None] = mapped_column(Money)
    supply_year: Mapped[int | None] = mapped_column(Integer)
    supply_q1: Mapped[str | None] = mapped_column(String(200))
    supply_q2: Mapped[str | None] = mapped_column(String(200))
    supply_q3: Mapped[str | None] = mapped_column(String(200))
    supply_q4: Mapped[str | None] = mapped_column(String(200))
    phase2_pct: Mapped[int | None] = mapped_column(Integer)
    # Phase three: the supply status and completion.
    supply_status: Mapped[str | None] = mapped_column(String(2000))
    challenges: Mapped[str | None] = mapped_column(String(2000))
    phase3_pct: Mapped[int | None] = mapped_column(Integer)


class UnitDailyLog(AuditedMixin, ArchivableMixin, Base):
    """A day's update on a unit's capabilities (Daily tracking tab): optionally about one capability being added."""

    __tablename__ = "unit_daily_log"

    id: Mapped[int] = id_column("unit_daily_log_seq")
    unit_id: Mapped[int] = mapped_column(IdType, ForeignKey("capability_unit.id"), nullable=False)
    unit_capability_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("unit_capability.id"))
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    status_code: Mapped[str] = mapped_column(String(20), nullable=False)
    progress_pct: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(2000), nullable=False)

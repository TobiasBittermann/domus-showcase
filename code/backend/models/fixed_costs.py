"""Recurring costs and their confirmed transfers."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.mixins import TimestampMixin
from app.core.db import Base


class FixedCost(TimestampMixin, Base):
    """A recurring cost that one member (the payer) transfers for everyone.

    It is due every `interval_months` months, starting with `start_month`
    (e.g. yearly in December), or, if `due_months` is set, in exactly those
    calendar months from `start_month` on (e.g. February and November). On each
    due month the other members owe the payer their share and confirm their
    transfer (`FixedCostPayment`).
    """

    __tablename__ = "fixed_costs"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="amount_positive"),
        CheckConstraint("extract(day from start_month) = 1", name="start_month_first_day"),
        CheckConstraint("interval_months between 1 and 120", name="interval_months_range"),
        CheckConstraint(
            "due_months is null or (cardinality(due_months) > 0"
            " and due_months <@ array[1,2,3,4,5,6,7,8,9,10,11,12]::smallint[]"
            " and interval_months = 1)",
            name="due_months_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    amount_cents: Mapped[int]
    payer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT")
    )
    # First month the cost is due (always the 1st of a month)
    start_month: Mapped[date] = mapped_column(Date)
    # Due every n months from `start_month` on: 1 monthly, 3 quarterly, 12 yearly, …
    interval_months: Mapped[int] = mapped_column(default=1, server_default="1")
    # Alternatively: calendar months (1–12) it is due in every year; overrides the interval
    due_months: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))

    def is_due(self, month: date) -> bool:
        """Whether the cost is due in `month` (1st of a month)."""
        if month < self.start_month:
            return False
        if self.due_months:
            return month.month in self.due_months
        elapsed = (month.year - self.start_month.year) * 12 + month.month - self.start_month.month
        return elapsed % self.interval_months == 0

    @property
    def payments_per_year(self) -> float:
        return len(self.due_months) if self.due_months else 12 / self.interval_months

    shares: Mapped[list[FixedCostShare]] = relationship(
        back_populates="fixed_cost", cascade="all, delete-orphan", lazy="selectin"
    )
    payments: Mapped[list[FixedCostPayment]] = relationship(
        back_populates="fixed_cost", cascade="all, delete-orphan", lazy="selectin"
    )


class FixedCostShare(Base):
    """How much of each payment a member bears (the payer's own share included)."""

    __tablename__ = "fixed_cost_shares"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="amount_positive"),)

    fixed_cost_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fixed_costs.id", ondelete="CASCADE"), primary_key=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT"), primary_key=True
    )
    amount_cents: Mapped[int]

    fixed_cost: Mapped[FixedCost] = relationship(back_populates="shares")


class FixedCostPayment(Base):
    """A member confirmed transferring their share to the payer for one month."""

    __tablename__ = "fixed_cost_payments"
    __table_args__ = (UniqueConstraint("fixed_cost_id", "member_id", "month"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    fixed_cost_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fixed_costs.id", ondelete="CASCADE"), index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="CASCADE")
    )
    month: Mapped[date] = mapped_column(Date)
    # Amount at the time of confirmation, so later price changes keep history intact
    amount_cents: Mapped[int]
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )

    fixed_cost: Mapped[FixedCost] = relationship(back_populates="payments")

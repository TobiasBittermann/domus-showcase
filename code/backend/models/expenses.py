"""Stores, expenses, personal shares and settlements."""

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.mixins import TimestampMixin
from app.core.db import Base


class Store(TimestampMixin, Base):
    """A place where the household buys things (e.g. a supermarket)."""

    __tablename__ = "stores"
    __table_args__ = (UniqueConstraint("household_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))


class Expense(TimestampMixin, Base):
    """One receipt. Whatever is not a personal share is split among all members.

    The amount is zero or negative when returned deposit covers or exceeds the
    purchase (money back).
    """

    __tablename__ = "expenses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id", ondelete="RESTRICT"))
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT")
    )
    amount_cents: Mapped[int]
    booking_date: Mapped[date] = mapped_column(Date, index=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )

    store: Mapped[Store] = relationship(lazy="joined")
    shares: Mapped[list[ExpenseShare]] = relationship(
        back_populates="expense", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def shared_cents(self) -> int:
        # Negative when the personal shares exceed the amount (e.g. deposit refund)
        return self.amount_cents - sum(s.amount_cents for s in self.shares)


class ExpenseShare(Base):
    """Part of an expense that belongs to a single member."""

    __tablename__ = "expense_shares"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="amount_positive"),)

    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), primary_key=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT"), primary_key=True
    )
    amount_cents: Mapped[int]

    expense: Mapped[Expense] = relationship(back_populates="shares")


class Settlement(TimestampMixin, Base):
    """Money one member paid another to settle shopping debts."""

    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="amount_positive"),
        CheckConstraint("from_member_id <> to_member_id", name="different_members"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    from_member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT")
    )
    to_member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="RESTRICT")
    )
    amount_cents: Mapped[int]
    settled_on: Mapped[date] = mapped_column(Date)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )

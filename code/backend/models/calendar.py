"""Appointments, planned meals and subscription links."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    String,
    Table,
    Text,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.mixins import TimestampMixin
from app.common.types import pg_enum
from app.core.db import Base
from app.household.household_models import HouseholdMember
from app.recipes.recipe_models import Recipe

event_participants = Table(
    "calendar_event_participants",
    Base.metadata,
    Column("event_id", ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True),
    Column("member_id", ForeignKey("household_members.id", ondelete="CASCADE"), primary_key=True),
)


class CalendarEvent(TimestampMixin, Base):
    """An appointment in the household calendar.

    All-day events store dates (end exclusive, as in iCalendar), so they never
    shift with time zones or daylight saving time; timed events store instants.
    """

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint(
            "(all_day and start_date is not null and end_date > start_date"
            " and start_at is null and end_at is null)"
            " or (not all_day and start_at is not null and end_at >= start_at"
            " and start_date is null and end_date is null)",
            name="valid_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    all_day: Mapped[bool]
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    location: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    # IANA time zone the event was planned in: a weekly 18:00 stays at 18:00
    # local time across daylight saving changes
    timezone: Mapped[str] = mapped_column(String(64), server_default="Europe/Berlin")
    # Repetition (see schemas.Recurrence), e.g. {"freq": "weekly", "weekdays": [1]}
    recurrence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )

    participants: Mapped[list[HouseholdMember]] = relationship(
        secondary=event_participants, lazy="selectin", order_by=HouseholdMember.created_at
    )

    exceptions: Mapped[list[EventException]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def participant_ids(self) -> list[uuid.UUID]:
        return [m.id for m in self.participants]


class EventException(Base):
    """A single occurrence of a recurring event that was cancelled or changed.

    The occurrence is identified by its original start (`occurrence_key`, as in
    iCalendar's RECURRENCE-ID): "20261208" for all-day events, "20261208T170000Z"
    (UTC) for timed ones.
    """

    __tablename__ = "calendar_event_exceptions"

    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    occurrence_key: Mapped[str] = mapped_column(String(20), primary_key=True)
    cancelled: Mapped[bool] = mapped_column(default=False)
    # Changed fields of this occurrence (title, times, location, notes, participants)
    override: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class CalendarFeed(TimestampMixin, Base):
    """Secret, read-only iCalendar link to subscribe to the household calendar
    in other apps. Only the token's hash is stored; one link per member."""

    __tablename__ = "calendar_feeds"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("household_members.id", ondelete="CASCADE"), unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    include_meals: Mapped[bool] = mapped_column(default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MealSlot(enum.StrEnum):
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"


class Meal(TimestampMixin, Base):
    """A planned meal: a recipe or free text (e.g. "eating out") on a day."""

    __tablename__ = "meals"
    __table_args__ = (
        CheckConstraint("recipe_id is not null or title is not null", name="recipe_or_title"),
        CheckConstraint("servings is null or servings > 0", name="servings_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date, index=True)
    slot: Mapped[MealSlot] = mapped_column(pg_enum(MealSlot, "meal_slot"))
    # Deleting a recipe keeps its title here (see services.recipes.delete_recipe)
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(200))
    servings: Mapped[int | None]
    # Set once the recipe's ingredients were taken from the pantry (after the day)
    stock_deducted: Mapped[bool] = mapped_column(default=False, server_default=false())

    recipe: Mapped[Recipe | None] = relationship(lazy="joined")

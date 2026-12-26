"""Households, their members and login accounts."""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.mixins import TimestampMixin
from app.common.types import pg_enum
from app.core.db import Base

if TYPE_CHECKING:
    from app.auth.auth_models import Passkey


class Role(enum.StrEnum):
    ADMIN = "admin"
    MEMBER = "member"


class Household(TimestampMixin, Base):
    __tablename__ = "households"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    # Deleted households are hidden at once and purged for good after the
    # retention period; until then they can be restored (`domus restore-household`).
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Account that created the household; counts against its household limit
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    created_by: Mapped[User | None] = relationship()
    members: Mapped[list[HouseholdMember]] = relationship(
        back_populates="household", order_by="HouseholdMember.created_at"
    )


class HouseholdMember(TimestampMixin, Base):
    """A person in a household.

    Members exist on their own; an account (`user`) is linked once the person
    accepts an invitation. One account can be a member of several households.
    """

    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint("household_id", "display_name"),
        UniqueConstraint("household_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("households.id", ondelete="CASCADE"), index=True
    )
    display_name: Mapped[str] = mapped_column(String(100))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Color in the calendar, e.g. "#2a78d6"; without one a default by position is used
    color: Mapped[str | None] = mapped_column(String(7))
    # Stored for later; permissions are not enforced yet.
    role: Mapped[Role] = mapped_column(pg_enum(Role, "role"), default=Role.MEMBER)

    household: Mapped[Household] = relationship(back_populates="members")
    user: Mapped[User | None] = relationship(back_populates="memberships")

    @property
    def has_account(self) -> bool:
        return self.user_id is not None


class User(TimestampMixin, Base):
    """A login account. Households are joined via `memberships`."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    # Random WebAuthn "user handle" – deliberately not the internal ID.
    webauthn_user_id: Mapped[bytes] = mapped_column(LargeBinary(64), unique=True)
    # How many households the account may create itself; NULL means unlimited.
    # Set by the server admin (`domus set-household-limit`), later by licenses.
    household_limit: Mapped[int | None] = mapped_column(server_default=text("0"), default=0)

    memberships: Mapped[list[HouseholdMember]] = relationship(
        back_populates="user", order_by="HouseholdMember.created_at"
    )
    passkeys: Mapped[list[Passkey]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="Passkey.created_at"
    )

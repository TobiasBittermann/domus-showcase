"""Authentication: passkeys, sessions, invitation/recovery tokens, challenges."""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.mixins import TimestampMixin
from app.common.types import pg_enum
from app.core.db import Base

if TYPE_CHECKING:
    from app.household.household_models import HouseholdMember, User


class AuthTokenPurpose(enum.StrEnum):
    INVITE = "invite"
    RECOVERY = "recovery"


class ChallengePurpose(enum.StrEnum):
    REGISTRATION = "registration"
    AUTHENTICATION = "authentication"


class AuthToken(TimestampMixin, Base):
    """One-time token for invitations (link an account to a member) and account recovery."""

    __tablename__ = "auth_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[AuthTokenPurpose] = mapped_column(
        pg_enum(AuthTokenPurpose, "auth_token_purpose")
    )
    # Invitation only: the member the new account will be linked to
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="CASCADE")
    )
    # Recovery only: the affected user
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Member who created the token (none for CLI-created tokens)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("household_members.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    member: Mapped[HouseholdMember | None] = relationship(foreign_keys=[member_id])
    user: Mapped[User | None] = relationship(foreign_keys=[user_id])


class Passkey(TimestampMixin, Base):
    """Public key of a registered passkey (WebAuthn credential)."""

    __tablename__ = "passkeys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    credential_id: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    transports: Mapped[list[str]] = mapped_column(JSON, default=list)
    device_type: Mapped[str] = mapped_column(String(20))
    backed_up: Mapped[bool]
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="passkeys")


class Session(TimestampMixin, Base):
    """Login session; the cookie holds the token, the database only its hash."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship()


class WebAuthnChallenge(TimestampMixin, Base):
    """Short-lived WebAuthn challenge between the "options" and "verify" steps."""

    __tablename__ = "webauthn_challenges"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    challenge: Mapped[bytes] = mapped_column(LargeBinary)
    purpose: Mapped[ChallengePurpose] = mapped_column(
        pg_enum(ChallengePurpose, "challenge_purpose")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    auth_token_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("auth_tokens.id", ondelete="CASCADE")
    )
    # Data of the future user when registering via invitation
    pending_user: Mapped[dict | None] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

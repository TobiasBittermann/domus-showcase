"""Daily request limit of the assistant, per household."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assistant.assistant_models import AssistantRequest
from app.core.config import get_settings
from app.household.household_models import Household, HouseholdMember

# The limit starts anew at midnight in this time zone
TIMEZONE = ZoneInfo("Europe/Berlin")


class DailyLimitError(Exception):
    """The household has used up its requests for today."""

    def __init__(self, resets_at: datetime) -> None:
        super().__init__("Daily limit reached")
        self.resets_at = resets_at


def start_request(db: Session, member: HouseholdMember) -> AssistantRequest:
    """Count a request before the model is called; raises DailyLimitError."""
    # Lock the household, so parallel requests cannot exceed the limit together
    db.execute(select(Household.id).where(Household.id == member.household_id).with_for_update())
    today = datetime.now(TIMEZONE).date()
    midnight = datetime.combine(today, time.min, TIMEZONE)
    used = db.scalar(
        select(func.count())
        .select_from(AssistantRequest)
        .where(
            AssistantRequest.household_id == member.household_id,
            AssistantRequest.created_at >= midnight,
        )
    )
    if (used or 0) >= get_settings().assistant_daily_limit:
        db.rollback()
        raise DailyLimitError(datetime.combine(today + timedelta(days=1), time.min, TIMEZONE))
    request = AssistantRequest(household_id=member.household_id, member_id=member.id)
    db.add(request)
    # Also releases the lock, so it is not held while the model answers
    db.commit()
    return request


def finish_request(
    db: Session, request: AssistantRequest, input_tokens: int, output_tokens: int
) -> None:
    request.input_tokens = input_tokens
    request.output_tokens = output_tokens
    db.commit()


def cancel_request(db: Session, request: AssistantRequest) -> None:
    """The model could not be reached: the request does not count."""
    db.delete(request)
    db.commit()
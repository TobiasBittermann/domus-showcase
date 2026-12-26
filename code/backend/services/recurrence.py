"""Expanding recurring events into occurrences.

Repetitions are computed in the event's own time zone on naive local times,
so "every Tuesday 18:00" stays at 18:00 across daylight saving changes.
"""

import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from dateutil.rrule import DAILY, MONTHLY, WEEKLY, YEARLY, rrule

from app.calendar.calendar_models import CalendarEvent
from app.calendar.calendar_schemas import OccurrenceIn

_FREQ = {"daily": DAILY, "weekly": WEEKLY, "monthly": MONTHLY, "yearly": YEARLY}
_ALL_DAY_KEY = "%Y%m%d"
_TIMED_KEY = "%Y%m%dT%H%M%SZ"


@dataclass
class Occurrence:
    """One appearance of an event in the calendar (fields as in schemas.EventOut)."""

    id: uuid.UUID
    occurrence: str | None
    title: str
    all_day: bool
    start_date: date | None
    end_date: date | None
    start_at: datetime | None
    end_at: datetime | None
    location: str | None
    notes: str | None
    participant_ids: list[uuid.UUID]
    timezone: str
    recurrence: dict[str, Any] | None
    is_exception: bool = False
    # For sorting: local start
    sort_key: datetime = field(default=datetime.min, repr=False)


def zone(event: CalendarEvent) -> ZoneInfo:
    return ZoneInfo(event.timezone)


def local_start(event: CalendarEvent) -> datetime:
    """Start of the series as naive local time."""
    if event.all_day:
        return datetime.combine(event.start_date, time())  # type: ignore[arg-type]
    return event.start_at.astimezone(zone(event)).replace(tzinfo=None)  # type: ignore[union-attr]


def duration(event: CalendarEvent) -> timedelta:
    if event.all_day:
        return event.end_date - event.start_date  # type: ignore[operator]
    return event.end_at - event.start_at  # type: ignore[operator]


def build_rule(recurrence: dict[str, Any], dtstart: datetime) -> rrule:
    """A repetition (see schemas.Recurrence) starting at the naive local `dtstart`."""
    until = recurrence.get("until")
    return rrule(
        _FREQ[recurrence["freq"]],
        dtstart=dtstart,
        interval=recurrence.get("interval", 1),
        byweekday=recurrence.get("weekdays") or None,
        count=recurrence.get("count"),
        until=datetime.combine(date.fromisoformat(until), time(23, 59, 59)) if until else None,
    )


def rule(event: CalendarEvent) -> rrule:
    """The event's repetition, starting at its local start."""
    return build_rule(event.recurrence or {}, local_start(event))


def key_for(event: CalendarEvent, local: datetime) -> str:
    if event.all_day:
        return local.strftime(_ALL_DAY_KEY)
    return local.replace(tzinfo=zone(event)).astimezone(UTC).strftime(_TIMED_KEY)


def local_from_key(event: CalendarEvent, key: str) -> datetime | None:
    """Naive local start for an occurrence key; None if the key is malformed."""
    try:
        if event.all_day:
            return datetime.strptime(key, _ALL_DAY_KEY)
        instant = datetime.strptime(key, _TIMED_KEY).replace(tzinfo=UTC)
    except ValueError:
        return None
    return instant.astimezone(zone(event)).replace(tzinfo=None)


def is_occurrence(event: CalendarEvent, key: str) -> bool:
    local = local_from_key(event, key)
    return local is not None and bool(rule(event).between(local, local, inc=True))


def occurrences_before(event: CalendarEvent, local: datetime) -> int:
    """Number of occurrences that start before `local`, the first one included."""
    return len(rule(event).between(local_start(event), local - timedelta(seconds=1), inc=True))


def _base(event: CalendarEvent, local: datetime | None) -> Occurrence:
    """The event itself (local None), or its occurrence starting at `local`."""
    occ = Occurrence(
        id=event.id,
        occurrence=None,
        title=event.title,
        all_day=event.all_day,
        start_date=event.start_date,
        end_date=event.end_date,
        start_at=event.start_at,
        end_at=event.end_at,
        location=event.location,
        notes=event.notes,
        participant_ids=event.participant_ids,
        timezone=event.timezone,
        recurrence=event.recurrence,
        sort_key=local_start(event),
    )
    if local is None:
        return occ
    occ.occurrence = key_for(event, local)
    occ.sort_key = local
    if event.all_day:
        occ.start_date = local.date()
        occ.end_date = local.date() + duration(event)
    else:
        start = local.replace(tzinfo=zone(event))
        occ.start_at = start
        occ.end_at = start + duration(event)
    return occ


def series(event: CalendarEvent) -> Occurrence:
    """The event as stored (for a series: its first occurrence's times)."""
    return _base(event, None)


def override_to_json(data: OccurrenceIn) -> dict[str, Any]:
    return data.model_dump(mode="json")


def _apply_override(
    event: CalendarEvent, occ: Occurrence, override: dict[str, Any], member_ids: set[uuid.UUID]
) -> Occurrence:
    data = OccurrenceIn.model_validate(override)
    start_at = data.start_at.astimezone(zone(event)) if data.start_at else None
    return replace(
        occ,
        title=data.title,
        all_day=data.all_day,
        start_date=data.start_date,
        end_date=data.end_date,
        start_at=start_at,
        end_at=data.end_at,
        location=data.location,
        notes=data.notes,
        # Members may have left the household since
        participant_ids=[i for i in data.participant_ids if i in member_ids],
        is_exception=True,
        sort_key=(
            datetime.combine(data.start_date, time())  # type: ignore[arg-type]
            if data.all_day
            else start_at.replace(tzinfo=None)  # type: ignore[union-attr]
        ),
    )


def overlaps(
    occ: Occurrence, start: datetime, end: datetime, first_day: date, end_day: date
) -> bool:
    """Whether the occurrence lies in [start, end); all-day ones by local dates."""
    if occ.all_day:
        return occ.start_date < end_day and occ.end_date > first_day  # type: ignore[operator]
    return occ.start_at < end and (occ.end_at > start or occ.start_at >= start)  # type: ignore[operator]


def expand(
    event: CalendarEvent,
    start: datetime,
    end: datetime,
    first_day: date,
    end_day: date,
    member_ids: set[uuid.UUID],
) -> list[Occurrence]:
    """Occurrences of the event in the range, with exceptions applied."""
    if not event.recurrence:
        occ = _base(event, None)
        return [occ] if overlaps(occ, start, end, first_day, end_day) else []

    tz = zone(event)
    length = duration(event)
    if event.all_day:
        window_start = datetime.combine(first_day, time()) - length
        window_end = datetime.combine(end_day, time())
    else:
        # A day of slack for time zone differences between viewer and event
        window_start = start.astimezone(tz).replace(tzinfo=None) - length - timedelta(days=1)
        window_end = end.astimezone(tz).replace(tzinfo=None) + timedelta(days=1)

    exceptions = {e.occurrence_key: e for e in event.exceptions}
    result: list[Occurrence] = []
    seen: set[str] = set()
    for local in rule(event).between(window_start, window_end, inc=True):
        occ = _base(event, local)
        seen.add(occ.occurrence)  # type: ignore[arg-type]
        exception = exceptions.get(occ.occurrence)  # type: ignore[arg-type]
        if exception and exception.cancelled:
            continue
        if exception and exception.override:
            occ = _apply_override(event, occ, exception.override, member_ids)
        if overlaps(occ, start, end, first_day, end_day):
            result.append(occ)

    # Occurrences moved into the range from outside it
    for key, exception in exceptions.items():
        if key in seen or exception.cancelled or not exception.override:
            continue
        local = local_from_key(event, key)
        if local is None or not is_occurrence(event, key):
            continue
        occ = _apply_override(event, _base(event, local), exception.override, member_ids)
        if overlaps(occ, start, end, first_day, end_day):
            result.append(occ)
    return result

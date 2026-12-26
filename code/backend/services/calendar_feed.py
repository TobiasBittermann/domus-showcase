"""Read-only iCalendar feed to subscribe to the household calendar elsewhere
(Apple, Google, Outlook). The secret link is the only protection, so it can be
replaced or switched off at any time."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import icalendar
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calendar import calendar_recurrence as recurrence
from app.calendar.calendar_models import CalendarEvent, CalendarFeed, Meal, MealSlot
from app.calendar.calendar_schemas import OccurrenceIn
from app.chores import chore_service as chores
from app.core.config import get_settings
from app.core.security import generate_token, hash_token, utcnow
from app.household.household_models import Household, HouseholdMember

# Past entries in the feed; calendars rarely look further back
HISTORY_DAYS = 365
MEAL_HISTORY_DAYS = 30
MEAL_FUTURE_DAYS = 365
# Chores are listed day by day (whose turn it is can change), so a shorter span
CHORE_HISTORY_DAYS = 30
CHORE_FUTURE_DAYS = 180

_SLOT_LABELS = {
    MealSlot.BREAKFAST: "Frühstück",
    MealSlot.LUNCH: "Mittagessen",
    MealSlot.DINNER: "Abendessen",
    MealSlot.SNACK: "Snack",
}
_WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def feed_url(token: str) -> str:
    return f"{get_settings().app_url.rstrip('/')}/api/calendar/feed/{token}.ics"


def get_feed(db: Session, member: HouseholdMember) -> CalendarFeed | None:
    return db.scalar(select(CalendarFeed).where(CalendarFeed.member_id == member.id))


def create_feed(
    db: Session, member: HouseholdMember, include_meals: bool
) -> tuple[str, CalendarFeed]:
    """A new secret link for the member; an older one stops working."""
    delete_feed(db, member)
    token = generate_token()
    feed = CalendarFeed(
        household_id=member.household_id,
        member_id=member.id,
        token_hash=hash_token(token),
        include_meals=include_meals,
    )
    db.add(feed)
    db.commit()
    return token, feed


def delete_feed(db: Session, member: HouseholdMember) -> None:
    existing = get_feed(db, member)
    if existing:
        db.delete(existing)
        db.commit()


def feed_for_token(db: Session, token: str) -> CalendarFeed | None:
    feed = db.scalar(select(CalendarFeed).where(CalendarFeed.token_hash == hash_token(token)))
    if feed is None:
        return None
    household = db.get(Household, feed.household_id)
    if household is None or household.deleted_at is not None:
        return None
    return feed


# --- iCalendar ---------------------------------------------------------------------


def _start_end(occ: OccurrenceIn | recurrence.Occurrence, tz: ZoneInfo) -> tuple[Any, Any]:
    if occ.all_day:
        return occ.start_date, occ.end_date
    return occ.start_at.astimezone(tz), occ.end_at.astimezone(tz)  # type: ignore[union-attr]


def _original_start(event: CalendarEvent, key: str) -> date | datetime:
    """RECURRENCE-ID / EXDATE value of an occurrence: as DTSTART is written."""
    local = recurrence.local_from_key(event, key)
    if event.all_day:
        return local.date()  # type: ignore[union-attr]
    return local.replace(tzinfo=recurrence.zone(event))  # type: ignore[union-attr]


def _rrule(event: CalendarEvent) -> dict[str, Any]:
    r = event.recurrence or {}
    rule: dict[str, Any] = {"FREQ": r["freq"].upper(), "INTERVAL": r.get("interval", 1)}
    if r.get("weekdays"):
        rule["BYDAY"] = [_WEEKDAYS[d] for d in r["weekdays"]]
    if r.get("count"):
        rule["COUNT"] = r["count"]
    if r.get("until"):
        until = date.fromisoformat(r["until"])
        # With a time zone in DTSTART, UNTIL must be given in UTC
        rule["UNTIL"] = (
            until
            if event.all_day
            else datetime.combine(until, time(23, 59, 59), recurrence.zone(event)).astimezone(UTC)
        )
    return rule


def _describe(notes: str | None, participant_ids: list, names: dict) -> str | None:
    people = [names[i] for i in participant_ids if i in names]
    parts = [p for p in (notes, f"Mit: {', '.join(people)}" if people else None) if p]
    return "\n\n".join(parts) or None


def _vevent(
    uid: str,
    stamp: datetime,
    title: str,
    start: Any,
    end: Any,
    location: str | None,
    description: str | None,
) -> icalendar.Event:
    ev = icalendar.Event()
    ev.add("uid", uid)
    ev.add("dtstamp", stamp)
    ev.add("summary", title)
    ev.add("dtstart", start)
    ev.add("dtend", end)
    if location:
        ev.add("location", location)
    if description:
        ev.add("description", description)
    return ev


def _event_components(event: CalendarEvent, stamp: datetime, names: dict) -> list[icalendar.Event]:
    tz = recurrence.zone(event)
    base = recurrence.series(event)
    uid = f"{event.id}@domus"
    start, end = _start_end(base, tz)
    master = _vevent(
        uid,
        stamp,
        event.title,
        start,
        end,
        event.location,
        _describe(event.notes, event.participant_ids, names),
    )
    components = [master]
    if not event.recurrence:
        return components

    master.add("rrule", _rrule(event))
    for exception in event.exceptions:
        original = _original_start(event, exception.occurrence_key)
        if exception.cancelled:
            master.add("exdate", original)
        elif exception.override:
            data = OccurrenceIn.model_validate(exception.override)
            o_start, o_end = _start_end(data, tz)
            override = _vevent(
                uid,
                stamp,
                data.title,
                o_start,
                o_end,
                data.location,
                _describe(data.notes, data.participant_ids, names),
            )
            override.add("recurrence-id", original)
            components.append(override)
    return components


def _meal_component(meal: Meal, stamp: datetime) -> icalendar.Event:
    name = meal.recipe.title if meal.recipe else (meal.title or "")
    label = "" if meal.slot == MealSlot.DINNER else f"{_SLOT_LABELS[meal.slot]}: "
    ev = _vevent(
        f"meal-{meal.id}@domus",
        stamp,
        f"🍽 {label}{name}",
        meal.date,
        meal.date + timedelta(days=1),
        None,
        None,
    )
    # Meals do not block time in the subscriber's calendar
    ev.add("transp", "TRANSPARENT")
    return ev


def _chore_component(
    chore: chores.ChoreOccurrence, stamp: datetime, names: dict
) -> icalendar.Event:
    person = names.get(chore.assignee_id)
    ev = _vevent(
        f"chore-{chore.chore_id}-{chore.date:%Y%m%d}@domus",
        stamp,
        f"{'✓' if chore.done else '🧹'} {chore.title}{f' – {person}' if person else ''}",
        chore.date,
        chore.date + timedelta(days=1),
        None,
        chore.notes,
    )
    ev.add("transp", "TRANSPARENT")
    return ev


def build_ics(db: Session, feed: CalendarFeed) -> bytes:
    household = db.get(Household, feed.household_id)
    assert household is not None
    now = utcnow()
    today = now.date()
    names = {m.id: m.display_name for m in household.members}

    cal = icalendar.Calendar()
    cal.add("prodid", "-//Domus//Kalender//DE")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("x-wr-calname", f"Domus – {household.name}")
    # Hints for subscribing apps how often to reload
    cal.add("refresh-interval", timedelta(hours=1), parameters={"VALUE": "DURATION"})
    cal.add("x-published-ttl", "PT1H")

    since = today - timedelta(days=HISTORY_DAYS)
    events = db.scalars(select(CalendarEvent).where(CalendarEvent.household_id == household.id))
    for event in events:
        if not event.recurrence:
            last = event.end_date if event.all_day else event.end_at.date()  # type: ignore[union-attr]
            if last < since:  # type: ignore[operator]
                continue
        for component in _event_components(event, now, names):
            cal.add_component(component)

    if feed.include_meals:
        meals = db.scalars(
            select(Meal).where(
                Meal.household_id == household.id,
                Meal.date >= today - timedelta(days=MEAL_HISTORY_DAYS),
                Meal.date < today + timedelta(days=MEAL_FUTURE_DAYS),
            )
        )
        for meal in meals:
            cal.add_component(_meal_component(meal, now))

    for chore in chores.occurrences(
        db,
        household,
        today - timedelta(days=CHORE_HISTORY_DAYS),
        today + timedelta(days=CHORE_FUTURE_DAYS),
    ):
        cal.add_component(_chore_component(chore, now, names))

    cal.add_missing_timezones()
    feed.last_used_at = now
    db.commit()
    return cal.to_ical()

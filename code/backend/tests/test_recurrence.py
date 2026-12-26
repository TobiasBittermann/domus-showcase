"""Recurring events: expansion, single changes, splitting a series."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.household.household_models import Household
from tests.flows import invite_token, register


@pytest.fixture
def members(client: TestClient, db: Session, household: Household) -> dict[str, str]:
    register(client, invite_token(db, household))
    client.post("/api/household/members", json={"display_name": "Anna"})
    return {m["display_name"]: m["id"] for m in client.get("/api/household").json()["members"]}


def create(client: TestClient, **body) -> dict:
    r = client.post("/api/calendar/events", json={"title": "Sport", **body})
    assert r.status_code == 201, r.text
    return r.json()


def get(client: TestClient, start: str, end: str) -> list[dict]:
    r = client.get(
        "/api/calendar", params={"start": f"{start}T00:00:00+01:00", "end": f"{end}T00:00:00+01:00"}
    )
    assert r.status_code == 200, r.text
    return r.json()["events"]


def starts(events: list[dict]) -> list[str]:
    return [e["start_at"] or e["start_date"] for e in events]


WEEKLY_TUESDAY_18 = {
    "start_at": "2026-03-17T18:00:00+01:00",
    "end_at": "2026-03-17T19:30:00+01:00",
    "timezone": "Europe/Berlin",
    "recurrence": {"freq": "weekly"},
}


def test_weekly_keeps_local_time_across_daylight_saving(client, members):
    create(client, **WEEKLY_TUESDAY_18)
    events = get(client, "2026-03-16", "2026-04-06")
    # Summer time starts on March 29th: still 18:00 local, now at UTC+2
    assert starts(events) == [
        "2026-03-17T18:00:00+01:00",
        "2026-03-24T18:00:00+01:00",
        "2026-03-31T18:00:00+02:00",
    ]
    assert [e["end_at"] for e in events][-1] == "2026-03-31T19:30:00+02:00"
    assert events[0]["occurrence"] == "20260317T170000Z"
    assert events[2]["occurrence"] == "20260331T160000Z"
    assert events[0]["recurrence"] == {
        "freq": "weekly",
        "interval": 1,
        "weekdays": [],
        "until": None,
        "count": None,
    }


def test_rules(client, members):
    # Monday and Thursday, every other week, 5 times
    create(
        client,
        title="Kurs",
        all_day=True,
        start_date="2026-12-07",
        recurrence={"freq": "weekly", "interval": 2, "weekdays": [0, 3], "count": 5},
    )
    assert starts(get(client, "2026-12-01", "2027-02-01")) == [
        "2026-12-07",
        "2026-12-10",
        "2026-12-21",
        "2026-12-24",
        "2027-01-04",
    ]
    # Birthday every year, shown in each year it falls into
    create(
        client,
        title="Geburtstag",
        all_day=True,
        start_date="1990-05-04",
        recurrence={"freq": "yearly"},
    )
    assert [e["start_date"] for e in get(client, "2027-05-01", "2027-05-08")] == ["2027-05-04"]
    # Monthly until a day, inclusive
    create(
        client,
        title="Miete",
        all_day=True,
        start_date="2027-01-15",
        recurrence={"freq": "monthly", "until": "2027-03-15"},
    )
    miete = [e for e in get(client, "2027-01-01", "2027-06-01") if e["title"] == "Miete"]
    assert starts(miete) == ["2027-01-15", "2027-02-15", "2027-03-15"]


def test_recurrence_validation(client, members):
    post = lambda **b: client.post(  # noqa: E731
        "/api/calendar/events",
        json={"title": "X", "all_day": True, "start_date": "2026-12-07", **b},
    )
    assert post(recurrence={"freq": "hourly"}).status_code == 422
    assert post(recurrence={"freq": "daily", "until": "2026-12-31", "count": 3}).status_code == 422
    assert post(recurrence={"freq": "daily", "until": "2026-12-01"}).status_code == 422
    assert post(recurrence={"freq": "weekly", "weekdays": [7]}).status_code == 422
    assert post(timezone="Mars/Olympus").status_code == 422


def test_change_and_cancel_single_occurrences(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    url = f"/api/calendar/events/{series['id']}/occurrences"

    # Move the second one to Wednesday with Anna
    r = client.put(
        f"{url}/20260324T170000Z",
        json={
            "title": "Sport (verschoben)",
            "start_at": "2026-03-25T19:00:00+01:00",
            "end_at": "2026-03-25T20:00:00+01:00",
            "participant_ids": [members["Anna"]],
        },
    )
    assert r.status_code == 204, r.text
    # Cancel the third one
    assert client.delete(f"{url}/20260331T160000Z").status_code == 204

    events = get(client, "2026-03-16", "2026-04-13")
    assert [(e["title"], e["start_at"], e["is_exception"]) for e in events] == [
        ("Sport", "2026-03-17T18:00:00+01:00", False),
        ("Sport (verschoben)", "2026-03-25T19:00:00+01:00", True),
        ("Sport", "2026-04-07T18:00:00+02:00", False),
    ]
    assert events[1]["participant_ids"] == [members["Anna"]]
    assert events[1]["occurrence"] == "20260324T170000Z"

    # Not an occurrence of the series
    assert client.delete(f"{url}/20260318T170000Z").status_code == 404
    assert client.delete(f"{url}/garbage").status_code == 404

    # Changing the times of the whole series drops the single changes
    series_body = {**WEEKLY_TUESDAY_18, "start_at": "2026-03-17T17:00:00+01:00"}
    client.put(f"/api/calendar/events/{series['id']}", json={"title": "Sport", **series_body})
    assert len(get(client, "2026-03-16", "2026-04-13")) == 4


def test_moved_occurrence_appears_in_its_new_week(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    client.put(
        f"/api/calendar/events/{series['id']}/occurrences/20260324T170000Z",
        json={
            "title": "Sport",
            "start_at": "2026-04-02T18:00:00+02:00",
            "end_at": "2026-04-02T19:00:00+02:00",
        },
    )
    april = get(client, "2026-03-30", "2026-04-06")
    assert starts(april) == ["2026-03-31T18:00:00+02:00", "2026-04-02T18:00:00+02:00"]
    assert starts(get(client, "2026-03-23", "2026-03-30")) == []


def test_change_this_and_following_splits_the_series(client, members):
    series = create(
        client,
        title="Kurs",
        all_day=True,
        start_date="2026-12-07",
        recurrence={"freq": "weekly", "count": 6},
    )
    url = f"/api/calendar/events/{series['id']}/occurrences"
    client.put(
        f"{url}/20261214", json={"title": "Old", "all_day": True, "start_date": "2026-12-14"}
    )

    r = client.put(
        f"{url}/20261221",
        params={"scope": "following"},
        json={
            "title": "Kurs (neu)",
            "all_day": True,
            "start_date": "2026-12-22",
            "recurrence": {"freq": "weekly", "count": 6},
        },
    )
    assert r.status_code == 204, r.text
    events = get(client, "2026-12-01", "2027-02-01")
    assert [(e["title"], e["start_date"]) for e in events] == [
        ("Kurs", "2026-12-07"),
        ("Old", "2026-12-14"),
        ("Kurs (neu)", "2026-12-22"),
        ("Kurs (neu)", "2026-12-29"),
        ("Kurs (neu)", "2027-01-05"),
        ("Kurs (neu)", "2027-01-12"),
    ]
    old, new = events[0], events[2]
    assert old["id"] != new["id"]
    assert old["recurrence"]["until"] == "2026-12-20"
    assert old["recurrence"]["count"] is None
    # 6 in total: 2 before the split, 4 after
    assert new["recurrence"]["count"] == 4


def test_delete_following_and_from_the_first(client, members):
    series = create(
        client, title="Kurs", all_day=True, start_date="2026-12-07", recurrence={"freq": "daily"}
    )
    url = f"/api/calendar/events/{series['id']}/occurrences"
    assert client.delete(f"{url}/20261210", params={"scope": "following"}).status_code == 204
    assert starts(get(client, "2026-12-01", "2027-01-01")) == [
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    ]
    # Deleting "this and following" from the first occurrence removes the series
    assert client.delete(f"{url}/20261207", params={"scope": "following"}).status_code == 204
    assert get(client, "2026-12-01", "2027-01-01") == []
    assert client.get(f"/api/calendar/events/{series['id']}").status_code in (404, 405)


def test_editing_this_and_following_from_the_first_changes_the_series(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    r = client.put(
        f"/api/calendar/events/{series['id']}/occurrences/20260317T170000Z",
        params={"scope": "following"},
        json={
            "title": "Yoga",
            "start_at": "2026-03-17T07:00:00+01:00",
            "end_at": "2026-03-17T08:00:00+01:00",
            "recurrence": {"freq": "weekly"},
        },
    )
    assert r.status_code == 204
    events = get(client, "2026-03-16", "2026-03-30")
    assert {e["id"] for e in events} == {series["id"]}
    assert [(e["title"], e["start_at"]) for e in events] == [
        ("Yoga", "2026-03-17T07:00:00+01:00"),
        ("Yoga", "2026-03-24T07:00:00+01:00"),
    ]


def test_change_all_from_a_later_occurrence_moves_the_series(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    # Edited from the third occurrence: one hour later, from now on biweekly
    r = client.put(
        f"/api/calendar/events/{series['id']}/occurrences/20260331T160000Z",
        params={"scope": "all"},
        json={
            "title": "Sport",
            "start_at": "2026-03-31T19:00:00+02:00",
            "end_at": "2026-03-31T20:00:00+02:00",
            "recurrence": {"freq": "weekly", "interval": 2},
        },
    )
    assert r.status_code == 204, r.text
    # The series keeps its first day
    assert starts(get(client, "2026-03-16", "2026-04-20")) == [
        "2026-03-17T19:00:00+01:00",
        "2026-03-31T19:00:00+02:00",
        "2026-04-14T19:00:00+02:00",
    ]


def test_without_repetition_following_ones_become_a_single_event(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    client.put(
        f"/api/calendar/events/{series['id']}/occurrences/20260324T170000Z",
        params={"scope": "following"},
        json={
            "title": "Letztes Mal",
            "start_at": "2026-03-24T18:00:00+01:00",
            "end_at": "2026-03-24T19:00:00+01:00",
        },
    )
    events = get(client, "2026-03-16", "2026-04-20")
    assert [(e["title"], e["recurrence"] is None) for e in events] == [
        ("Sport", False),
        ("Letztes Mal", True),
    ]


def test_delete_all_from_an_occurrence(client, members):
    series = create(client, **WEEKLY_TUESDAY_18)
    r = client.delete(
        f"/api/calendar/events/{series['id']}/occurrences/20260331T160000Z",
        params={"scope": "all"},
    )
    assert r.status_code == 204
    assert get(client, "2026-03-16", "2026-04-20") == []

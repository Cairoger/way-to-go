"""Local inbox, voting eligibility, owner authorization and reminder delivery."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone

from conftest import browser
from sqlalchemy import select
from test_decisions import ballot, create_poll
from test_guest_merge import callback

from app import decisions, poll_reminders
from app.core import make_session
from app.models import as_utc, utcnow
from app.notice_models import PollReminder
from app.realtime import hub

INBOX = "/api/v1/notifications"
MANAGED = INBOX + "/managed-polls"


def items(client):
    return client.get(INBOX).json()["items"]


def send(client, poll, **overrides):
    return client.post(
        f"/api/v1/polls/{poll['id']}/remind",
        json={"version": poll["version"], "round_id": poll["rounds"][0]["id"], **overrides},
    )


def join(client, invitation, nickname):
    result = client.post(
        "/api/v1/auth/guest", json={"code": invitation["code"], "nickname": nickname}
    )
    assert result.is_success, result.text
    return result.json()["joined_user_id"]


def test_deadline_window_is_per_voter_and_ends_exactly_at_deadline(owner, trip, guest, monkeypatch):
    deadline = utcnow() + timedelta(hours=25)
    create_poll(owner, trip)
    poll = create_poll(owner, trip, deadline=deadline.isoformat())
    assert items(guest) == []
    now = deadline - timedelta(hours=24)
    monkeypatch.setattr(poll_reminders, "utcnow", lambda: now)
    monkeypatch.setattr(decisions, "utcnow", lambda: now)
    [card] = items(guest)
    assert card["kind"] == "poll" and card["source"] == "deadline"
    assert card["poll_id"] == poll["id"] and card["trip"] == trip["title"]
    assert card["created_at"] == now.isoformat() and card["deadline"] == deadline.isoformat()
    assert not card["read"]
    with make_session() as db:
        assert db.scalar(select(PollReminder)) is None  # GET is read-only.
    path = f"{INBOX}/{card['id']}/read"
    assert guest.post(path).status_code == 204
    now += timedelta(minutes=1)
    assert guest.post(path).status_code == 204
    with make_session() as db:
        assert as_utc(db.scalar(select(PollReminder.read_at))) == deadline - timedelta(hours=24)
    assert items(guest)[0]["read"] and not items(owner)[0]["read"]
    assert ballot(guest, poll, 0).is_success
    assert items(guest) == [] and guest.post(path).status_code == 404
    assert owner.get(MANAGED).json()[0]["eligible_count"] == 0
    now = deadline
    assert items(owner) == []
    assert send(owner, poll).status_code == 409
    assert len(owner.get(MANAGED).json()) == 1


def test_only_owner_can_remind_and_rechecks_eligible_members(
    owner, trip, guest, invitation, monkeypatch
):
    poll = create_poll(guest, trip)
    assert guest.get(MANAGED).json() == []
    assert send(guest, poll).status_code == 403
    assert send(owner, poll, round_id="old-round").status_code == 409
    assert send(owner, poll, version=2).status_code == 409
    assert send(owner, poll, user_ids=[trip["owner_id"]]).status_code == 422
    with browser() as voter, browser() as opted_out, browser() as departed, browser() as outsider:
        assert send(outsider, poll).status_code == 401
        join(voter, invitation, "已投票")
        join(opted_out, invitation, "不收提醒")
        uid = join(departed, invitation, "已離開")
        assert owner.delete(f"/api/v1/trips/{trip['id']}/members/{uid}").is_success
        settings = {"mentions": True, "push": False}
        assert opted_out.put(
            INBOX + "/preferences", json={**settings, "poll_reminders": False, "version": 0}
        ).is_success
        # An older client editing mentions must preserve the separate reminder preference.
        result = opted_out.put(INBOX + "/preferences", json={**settings, "version": 1})
        assert result.json()["poll_reminders"] is False
        [preview] = owner.get(MANAGED).json()
        assert preview["eligible_count"] == 2
        assert set(preview) == {
            "trip_id",
            "trip",
            "title",
            "deadline",
            "number",
            "round_id",
            "poll_id",
            "version",
            "eligible_count",
        }
        assert ballot(voter, poll, 0).is_success
        sent = []

        async def capture(*args):
            sent.append(args)

        monkeypatch.setattr(hub, "publish_to", capture)
        assert send(owner, poll).json() == {"sent_count": 1}
        assert sent == [
            (
                trip["id"],
                guest.get("/api/v1/auth/me").json()["id"],
                {"type": "notifications.changed"},
            )
        ]
        [notice] = items(guest)
        assert notice["source"] == "manual" and notice["deadline"] is None
        assert not notice["read"]
        path = f"{INBOX}/{notice['id']}/read"
        for client in (owner, voter, opted_out, departed):
            assert items(client) == []
            assert client.post(path).status_code == 404
        assert owner.get(MANAGED).json()[0]["eligible_count"] == 0
        assert send(owner, poll).json() == {"sent_count": 0}
        assert len(sent) == 1


def test_manual_and_deadline_share_one_entry_with_per_recipient_cooldown(
    owner, guest, trip, invitation, monkeypatch
):
    deadline = utcnow() + timedelta(hours=26)
    poll = create_poll(owner, trip, deadline=deadline.isoformat())
    now = deadline - timedelta(hours=25, minutes=30)
    monkeypatch.setattr(poll_reminders, "utcnow", lambda: now)
    assert send(owner, poll).json() == {"sent_count": 1}
    [manual] = items(guest)
    path = f"{INBOX}/{manual['id']}/read"
    assert guest.post(path).is_success
    now += timedelta(minutes=59)
    with browser() as late:
        join(late, invitation, "新旅伴")
        # Joining after the first reminder does not block the new member.
        assert send(owner, poll).json() == {"sent_count": 1}
        assert items(guest)[0]["read"] and not items(late)[0]["read"]
        now += timedelta(minutes=1)
        assert send(owner, poll).json() == {"sent_count": 1}
        assert not items(guest)[0]["read"]
        assert guest.post(path).is_success
        now = deadline - timedelta(hours=24)
        [automatic] = items(guest)
        assert automatic["source"] == "deadline" and automatic["id"] == manual["id"]
        assert not automatic["read"]
        assert guest.post(path).is_success and items(guest)[0]["read"]
        now += timedelta(hours=1)
        assert send(owner, poll).json() == {"sent_count": 2}
        [recent] = items(guest)
        assert recent["source"] == "manual" and not recent["read"]


def test_closed_reopened_and_deleted_rounds_are_isolated(owner, guest, trip):
    poll = create_poll(owner, trip)
    path = f"/api/v1/polls/{poll['id']}"
    assert send(owner, poll).is_success
    assert ballot(guest, poll, 1).is_success
    updated = owner.post(path + "/options", json={"version": 1, "text": "老街"}).json()
    assert items(guest) == []
    closed = owner.post(path + "/close", json={"version": updated["version"]}).json()
    assert send(owner, closed).status_code == 409 and not owner.get(MANAGED).json()
    fresh = owner.post(path + "/reopen", json={"version": closed["version"]}).json()
    assert not items(guest) and owner.get(MANAGED).json()[0]["eligible_count"] == 1
    assert send(owner, fresh, round_id=poll["rounds"][0]["id"]).status_code == 409
    assert send(owner, fresh).json() == {"sent_count": 1}
    assert items(guest)[0]["number"] == 2
    assert owner.request("DELETE", path, json={"version": fresh["version"]}).is_success
    assert not items(guest) and not owner.get(MANAGED).json()
    with make_session() as db:
        assert db.scalar(select(PollReminder)) is None


def test_only_current_members_and_owner_can_access_reminders(owner, guest, trip):
    poll = create_poll(owner, trip)
    uid = guest.get("/api/v1/auth/me").json()["id"]
    path = "/api/v1/trips/" + trip["id"]
    assert send(owner, poll).json() == {"sent_count": 1}
    assert owner.post(path + "/transfer", json={"user_id": uid, "version": 1}).is_success
    assert owner.get(MANAGED).json() == [] and send(owner, poll).status_code == 403
    assert send(guest, poll).json() == {"sent_count": 1}
    assert items(owner)
    assert guest.delete(path + "/members/" + trip["owner_id"]).is_success
    assert not items(owner)
    assert guest.delete(path + "?version=2").is_success
    assert not items(guest) and not guest.get(MANAGED).json()


def test_edits_and_preferences_refresh_deadlines_without_changing_mentions(owner, guest, trip):
    now = utcnow()
    poll = create_poll(owner, trip)
    path = "/api/v1/polls/" + poll["id"]
    assert owner.post(
        f"/api/v1/trips/{trip['id']}/comments", json={"content": "@同行旅伴 記得投票"}
    ).is_success
    soon = (now + timedelta(hours=2)).astimezone(timezone(timedelta(hours=8)))
    rule = {"version": 1, "mode": "single", "title": "下午行程", "deadline": soon.isoformat()}
    assert owner.patch(path, json=rule).is_success
    two = items(guest)
    assert {n["kind"] for n in two} == {"poll", "mention"}
    reminder = next(n for n in two if n["kind"] == "poll")
    assert reminder["deadline"] == as_utc(soon).isoformat()
    prefs = {"version": 0, "mentions": True, "push": False, "poll_reminders": False}
    assert guest.put(INBOX + "/preferences", json=prefs).is_success
    assert guest.post(f"{INBOX}/{reminder['id']}/read").status_code == 404
    assert send(owner, {**poll, "version": 2}).json() == {"sent_count": 0}
    [mention] = items(guest)
    assert mention["kind"] == "mention"
    prefs.update(version=1, poll_reminders=True)
    assert guest.put(INBOX + "/preferences", json=prefs).is_success
    assert len(items(guest)) == 2
    rule.update(version=2, deadline=(now + timedelta(days=3)).isoformat())
    assert owner.patch(path, json=rule).is_success
    assert items(guest) == [mention]


def test_departure_hides_manual_reminders_even_after_rejoining(owner, guest, trip, invitation):
    poll = create_poll(owner, trip)
    assert send(owner, poll).json() == {"sent_count": 1}
    [old] = items(guest)
    uid = guest.get("/api/v1/auth/me").json()["id"]
    assert owner.delete(f"/api/v1/trips/{trip['id']}/members/{uid}").is_success
    assert not items(guest)
    assert join(guest, invitation, "同行旅伴") == uid
    assert items(guest) == []
    assert guest.post(f"{INBOX}/{old['id']}/read").status_code == 404
    assert send(owner, poll).json() == {"sent_count": 0}


def test_simultaneous_sends_only_create_one_reminder(owner, guest, trip):
    poll = create_poll(owner, trip)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: send(owner, poll).json()["sent_count"], range(2)))
    assert sorted(results) == [0, 1]
    assert len(items(guest)) == 1


def test_guest_reminder_merges_into_existing_account(owner, guest, trip, monkeypatch):
    poll = create_poll(owner, trip, deadline=(utcnow() + timedelta(hours=1)).isoformat())
    path = f"{INBOX}/{items(owner)[0]['id']}/read"
    assert owner.post(path).is_success
    assert send(owner, poll).is_success
    callback(guest, trip["owner_id"], monkeypatch)
    [card] = items(guest)
    assert card["source"] == "manual" and not card["read"]
    with make_session() as db:
        assert len(db.scalars(select(PollReminder)).all()) == 1

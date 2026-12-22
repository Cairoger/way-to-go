"""An in-app reminder is actionable only while this member can still cast a first ballot."""

from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from .core import audit, begin_sqlite_write, fail
from .decisions_models import Ballot, Poll, PollRound
from .models import Membership, Trip, as_utc, utcnow
from .notice_models import NoticePreference, PollReminder

LEAD_TIME = timedelta(hours=24)
RESEND_WAIT = timedelta(hours=1)
PREFIX = "poll-"


def open_rounds(user_id, now):
    newer = aliased(PollRound)
    return (
        select(
            Trip.id.label("trip_id"),
            Trip.title.label("trip"),
            Poll.id.label("poll_id"),
            Poll.version,
            PollRound.id.label("round_id"),
            PollRound.number,
            PollRound.title,
            PollRound.deadline,
        )
        .select_from(Membership)
        .join(Trip, Trip.id == Membership.trip_id)
        .join(Poll, Poll.trip_id == Trip.id)
        .join(PollRound, PollRound.poll_id == Poll.id)
        .where(
            Membership.user_id == user_id,
            Membership.left_at.is_(None),
            Trip.deleted_at.is_(None),
            PollRound.closed_at.is_(None),
            or_(PollRound.deadline.is_(None), PollRound.deadline > now),
            ~select(newer.id)
            .where(newer.poll_id == Poll.id, newer.number > PollRound.number)
            .exists(),
        )
    )


def fields(row):
    return {
        "trip_id": row.trip_id,
        "trip": row.trip,
        "poll_id": row.poll_id,
        "round_id": row.round_id,
        "number": row.number,
        "title": row.title,
        "deadline": as_utc(row.deadline).isoformat() if row.deadline else None,
    }


# No scheduled worker or writes on GET. The same query protects the read endpoint.
def pending(user_id, now):
    return (
        open_rounds(user_id, now)
        .add_columns(Poll.created_at, Membership.joined_at, PollReminder)
        .outerjoin(
            PollReminder,
            (PollReminder.round_id == PollRound.id) & (PollReminder.user_id == user_id),
        )
        .where(
            or_(
                PollRound.deadline <= now + LEAD_TIME, PollReminder.sent_at >= Membership.joined_at
            ),
            ~select(Ballot.id)
            .where(Ballot.round_id == PollRound.id, Ballot.user_id == user_id)
            .exists(),
        )
    )


def latest_event(row, now):
    state = row.PollReminder
    joined = as_utc(row.joined_at)
    sent = as_utc(state.sent_at) if state and state.sent_at else None
    # A manual reminder and the 24-hour window share one entry. The more
    # recent event can make a previously read entry unread again.
    due = as_utc(row.deadline) - LEAD_TIME if row.deadline else None
    if sent and sent >= joined and (not due or due > now or sent >= due):
        return "manual", sent
    # pending() guarantees a deadline inside the window without a valid manual send.
    return "deadline", max(due, joined, as_utc(row.created_at))


def inbox_reminders(db, user_id):
    now = utcnow()
    for row in db.execute(pending(user_id, now)):
        state = row.PollReminder
        source, created = latest_event(row, now)
        yield {
            **fields(row),
            "id": PREFIX + row.round_id,
            "kind": "poll",
            "source": source,
            "read": bool(state and state.read_at and as_utc(state.read_at) >= created),
            "created_at": created.isoformat(),
        }


def read_reminder(db, user_id, round_id):
    # Serialize first reads with sends to keep the single row per recipient.
    begin_sqlite_write(db)
    db.scalar(
        select(Trip.id)
        .join(Poll, Poll.trip_id == Trip.id)
        .join(PollRound, PollRound.poll_id == Poll.id)
        .join(Membership, Membership.trip_id == Trip.id)
        .where(
            PollRound.id == round_id, Membership.user_id == user_id, Membership.left_at.is_(None)
        )
        .with_for_update(of=Trip)
    )
    now = utcnow()
    pref = db.get(NoticePreference, user_id)
    row = db.execute(pending(user_id, now).where(PollRound.id == round_id)).first()
    if not row or (pref and not pref.poll_reminders):
        fail(404, "NOTICE_MISSING", "此投票提醒已失效。")
    state = row.PollReminder or PollReminder(user_id=user_id, round_id=round_id)
    _, created = latest_event(row, now)
    if state.read_at and as_utc(state.read_at) >= created:
        return
    state.read_at = now
    db.add(state)
    db.commit()


# Both the owner preview and the actual send exclude the sender, existing
# ballots, opt-outs, former members and recently reminded recipients.
def recipients(trip_id, round_id, owner_id, now):
    member = aliased(Membership)
    return (
        select(member.user_id, PollReminder)
        .select_from(member)
        .outerjoin(NoticePreference, NoticePreference.user_id == member.user_id)
        .outerjoin(
            PollReminder,
            (PollReminder.user_id == member.user_id) & (PollReminder.round_id == round_id),
        )
        .outerjoin(Ballot, (Ballot.user_id == member.user_id) & (Ballot.round_id == round_id))
        .where(
            member.trip_id == trip_id,
            member.left_at.is_(None),
            member.user_id != owner_id,
            NoticePreference.poll_reminders.is_not(False),
            Ballot.id.is_(None),
            or_(
                PollReminder.sent_at.is_(None),
                PollReminder.sent_at <= now - RESEND_WAIT,
            ),
        )
    )


def managed_polls(db, user_id):
    now = utcnow()
    count = (
        recipients(Poll.trip_id, PollRound.id, user_id, now)
        .with_only_columns(func.count())
        .correlate(Poll, PollRound)
        .scalar_subquery()
    )
    rows = db.execute(
        open_rounds(user_id, now)
        .add_columns(count.label("eligible_count"))
        .where(Trip.owner_id == user_id)
        .order_by(PollRound.deadline.asc().nulls_last(), Poll.created_at.desc(), Poll.id)
    )
    return [
        {**fields(row), "version": row.version, "eligible_count": row.eligible_count}
        for row in rows
    ]


def send_reminders(db, poll, round_id, owner_id):
    now = utcnow()
    users = []
    for user_id, state in db.execute(recipients(poll.trip_id, round_id, owner_id, now)):
        reminder = state or PollReminder(user_id=user_id, round_id=round_id)
        reminder.sent_at = now
        reminder.read_at = None
        db.add(reminder)
        users.append(user_id)
    if users:
        audit(
            db,
            poll.trip_id,
            owner_id,
            "poll",
            poll.id,
            "poll.reminded",
            {"round_id": round_id, "sent_count": len(users)},
        )
    db.commit()
    return users

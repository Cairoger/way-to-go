# Trip members use these routes to vote on places or dates and discuss the plan.

import logging
from collections import Counter, defaultdict
from datetime import date, datetime
from itertools import batched
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header
from httpx import HTTPError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .core import (
    audit,
    begin_sqlite_write,
    current_user,
    digest,
    fail,
    get_db,
    require_member,
    require_owner,
)
from .decisions_models import (
    Ballot,
    BallotChoice,
    Comment,
    Poll,
    PollAdoption,
    PollOption,
    PollRound,
)
from .file_access import bind_files, bound_files
from .models import CreationKey, User, as_utc, uid, utcnow
from .notices import deliver_mentions, queue_mentions
from .planning_models import ItineraryItem
from .poll_reminders import send_reminders
from .realtime import hub

router = APIRouter(tags=["投票與討論"])
Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[User, Depends(current_user)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
CommentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]
PollMode = Literal["single", "multiple", "rating", "ranked"]
Rating = Annotated[int, Field(strict=True, ge=1, le=5)]


class Version(BaseModel):
    version: int = Field(ge=1)


class Remind(Version):
    model_config = ConfigDict(extra="forbid")
    round_id: str = Field(min_length=1, max_length=36)


class OptionInput(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    place_id: str | None = None


class NewPoll(BaseModel):
    title: Label
    kind: Literal["place", "date"]
    mode: PollMode
    options: list[OptionInput] = Field(min_length=2, max_length=60)
    deadline: datetime | None = None


class PollEdit(Version):
    title: Label
    mode: PollMode
    deadline: datetime | None = None


class NewOption(Version, OptionInput):
    pass


# Track the voter's ballot version separately from the poll version shared by everyone.
class Vote(Version):
    ballot_version: int = Field(ge=0)
    option_ids: list[str] = Field(default_factory=list, max_length=60)
    ratings: dict[str, Rating] = Field(default_factory=dict, max_length=60)


class Adopt(Version):
    option_id: str
    day_id: str


class NewComment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: CommentText
    parent_id: str | None = None
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)


class CommentEdit(Version):
    model_config = ConfigDict(extra="forbid")
    content: CommentText
    attachment_ids: list[str] | None = Field(None, max_length=10)


def validate_deadline(deadline: datetime | None):
    if deadline and (deadline.tzinfo is None or deadline <= utcnow()):
        fail(422, "invalid_deadline", "截止時間需含時區，並晚於現在。")
    return as_utc(deadline) if deadline else None


def is_closed(round_: PollRound):
    return bool(round_.closed_at or (round_.deadline and as_utc(round_.deadline) <= utcnow()))


def check_version(current: int, expected: int):
    if current != expected:
        fail(409, "version_conflict", "資料已變更，請重新整理後再試一次。")


# Check membership, editing rights when needed, and the poll version before changing a round.
def poll_for_write(
    db: Session, poll_id: str, actor: User, body: Version, *, author=False, owner=False
):
    trip_id = db.scalar(select(Poll.trip_id).where(Poll.id == poll_id))
    if trip_id is None:
        fail(404, "poll_not_found", "找不到這個投票。")
    authorize = require_owner if owner else require_member
    authorize(db, trip_id, actor.id, lock=True)
    poll = db.get(Poll, poll_id)
    if not poll:
        fail(404, "poll_not_found", "找不到這個投票。")
    if author and poll.editable_by != actor.id:
        fail(403, "poll_author_required", "你沒有管理這個投票的權限。")
    check_version(poll.version, body.version)
    round_ = db.scalar(
        select(PollRound)
        .where(PollRound.poll_id == poll_id)
        .order_by(PollRound.number.desc())
        .limit(1)
    )
    return poll, round_


def require_open(round_: PollRound):
    if is_closed(round_):
        fail(409, "poll_closed", "這一輪投票已結束。")


def get_options(db: Session, round_: PollRound):
    return list(
        db.scalars(
            select(PollOption).where(PollOption.round_id == round_.id).order_by(PollOption.ordinal)
        )
    )


# Check linked places against the trip and normalize date ranges before comparing options.
def validate_option(db: Session, trip_id: str, kind: str, option: OptionInput):
    if option.place_id:
        from .planning_models import Place

        if kind != "place" or not db.scalar(
            select(Place.id).where(
                Place.id == option.place_id, Place.trip_id == trip_id, Place.deleted_at.is_(None)
            )
        ):
            fail(422, "invalid_place", "請選擇這個旅程中的景點。")
    if kind == "date":
        try:
            parts = [date.fromisoformat(s.strip()) for s in option.text.split("~")]
        except ValueError:
            fail(422, "invalid_date_option", "日期請使用 YYYY-MM-DD，區間以 ~ 連接。")
        if len(parts) > 2 or parts[0] > parts[-1]:
            fail(422, "invalid_date_option", "請確認日期區間的起訖順序。")
        return " ~ ".join(p.isoformat() for p in parts)
    return option.text


# Decide visibility once per round. Only fetch other members' ballots for closed rounds.
def round_views(db, rounds, viewer):
    result = {}
    for batch in batched(rounds, 500):
        ids = [r.id for r in batch]
        closed = {r.id for r in batch if is_closed(r)}
        options = defaultdict(list)
        ballots = defaultdict(list)
        selections = defaultdict(list)
        for option in db.execute(
            select(PollOption.id, PollOption.round_id, PollOption.option_text, PollOption.place_id)
            .where(PollOption.round_id.in_(ids))
            .order_by(PollOption.ordinal)
        ):
            options[option.round_id].append(option)
        visible = Ballot.round_id.in_(closed) | (
            Ballot.round_id.in_(set(ids) - closed) & (Ballot.user_id == viewer)
        )
        for ballot in db.execute(
            select(
                Ballot.id,
                Ballot.round_id,
                Ballot.user_id,
                Ballot.version,
                Ballot.options_version,
                User.nickname,
            )
            .join(User, User.id == Ballot.user_id)
            .where(visible)
            .order_by(Ballot.submitted_at, Ballot.id)
        ):
            ballots[ballot.round_id].append(ballot)
        ballot_ids = (b.id for group in ballots.values() for b in group)
        for group in batched(ballot_ids, 500):
            for choice in db.execute(
                select(
                    BallotChoice.ballot_id,
                    BallotChoice.option_id,
                    BallotChoice.rank,
                    BallotChoice.value,
                )
                .join(PollOption, PollOption.id == BallotChoice.option_id)
                .where(BallotChoice.ballot_id.in_(group))
                .order_by(BallotChoice.rank, PollOption.ordinal)
            ):
                selections[choice.ballot_id].append(choice)
        for r in batch:
            result[r.id] = round_fields(
                r, viewer, r.id in closed, options[r.id], ballots[r.id], selections
            )
    return result


def round_view(db: Session, round_: PollRound, viewer: str):
    return round_views(db, [round_], viewer)[round_.id]


def round_fields(round_, viewer, closed, options, ballots, selections):
    choices = defaultdict(list)
    ratings = defaultdict(dict)
    counts = Counter()
    for ballot in ballots:
        for choice in selections[ballot.id]:
            choices[choice.ballot_id].append(choice.option_id)
            if choice.value is not None:
                ratings[choice.ballot_id][choice.option_id] = choice.value
            if closed:
                # Count picks, sum ratings, or give one fewer point for each lower rank.
                points = 1
                if round_.mode == "rating":
                    points = choice.value
                elif round_.mode == "ranked":
                    points = len(options) - choice.rank + 1
                counts[choice.option_id] += points
    mine = next((b for b in ballots if b.user_id == viewer), None)
    result = {
        "id": round_.id,
        "number": round_.number,
        "title": round_.title,
        "kind": round_.kind,
        "mode": round_.mode,
        "deadline": as_utc(round_.deadline).isoformat() if round_.deadline else None,
        "closed": closed,
        "options": [{"id": o.id, "text": o.option_text, "place_id": o.place_id} for o in options],
        "my_choices": choices[mine.id] if mine else [],
        "my_ratings": ratings[mine.id] if mine else {},
        "ballot_version": mine.version if mine else 0,
        "review_needed": bool(
            mine and not closed and mine.options_version != round_.options_version
        ),
    }
    if closed:
        high = max(counts.values(), default=0)
        result["results"] = {
            "counts": {o.id: counts[o.id] for o in options},
            "winners": [o.id for o in options if high and counts[o.id] == high],
            "ballots": [
                {
                    "user_id": b.user_id,
                    "nickname": b.nickname,
                    "option_ids": choices[b.id],
                    "ratings": ratings[b.id],
                }
                for b in ballots
            ],
        }
    return result


def poll_views(db, polls, viewer):
    result = []
    for batch in batched(polls, 500):
        rounds = db.scalars(
            select(PollRound)
            .where(PollRound.poll_id.in_([poll.id for poll in batch]))
            .order_by(PollRound.number.desc())
        ).all()
        views = round_views(db, rounds, viewer)
        by_poll = defaultdict(list)
        for r in rounds:
            by_poll[r.poll_id].append(views[r.id])
        result.extend(
            {
                "id": poll.id,
                "created_by": poll.created_by,
                "editable_by": poll.editable_by,
                "version": poll.version,
                "rounds": by_poll[poll.id],
            }
            for poll in batch
        )
    return result


def poll_view(db: Session, poll: Poll, viewer: str):
    return poll_views(db, [poll], viewer)[0]


async def changed(db, poll, actor, action):
    trip_id, poll_id = poll.trip_id, poll.id
    audit(db, trip_id, actor.id, "poll", poll_id, action)
    db.commit()
    await hub.publish(trip_id, {"type": action, "id": poll_id})


# Return each poll with its newest round first and results tailored to this member.
@router.get("/trips/{trip_id}/polls")
def list_polls(trip_id: str, db: Db, actor: Actor) -> list[dict]:
    require_member(db, trip_id, actor.id)
    polls = db.scalars(select(Poll).where(Poll.trip_id == trip_id).order_by(Poll.created_at.desc()))
    return poll_views(db, polls, actor.id)


def creation_id(db: Session, model, actor: User, trip_id: str, body: BaseModel, key: str | None):
    """Reserve an ID in the same transaction as the object and its audit entry."""
    new_id = uid()
    if not key:
        return new_id, None
    kind = model.__tablename__
    fingerprint = digest(trip_id + body.model_dump_json())
    record = db.scalar(
        select(CreationKey).where(
            CreationKey.user_id == actor.id, CreationKey.operation == kind, CreationKey.key == key
        )
    )
    if record:
        if record.request_hash != fingerprint:
            fail(409, "idempotency_conflict", "這個請求識別碼已用於其他資料。")
        existing = db.get(model, record.resource_id)
        if not existing:
            fail(410, "resource_deleted", "先前建立的資料已刪除。")
        return record.resource_id, existing
    db.add(
        CreationKey(
            user_id=actor.id, operation=kind, key=key, request_hash=fingerprint, resource_id=new_id
        )
    )
    return new_id, None


# Start the first round with distinct option labels, ignoring differences in letter case.
@router.post("/trips/{trip_id}/polls", status_code=201)
async def create_poll(
    trip_id: str,
    body: NewPoll,
    db: Db,
    actor: Actor,
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
):
    require_member(db, trip_id, actor.id, lock=True)
    poll_id, existing = creation_id(db, Poll, actor, trip_id, body, idempotency_key)
    if existing:
        return poll_view(db, existing, actor.id)
    deadline = validate_deadline(body.deadline)
    poll = Poll(id=poll_id, trip_id=trip_id, created_by=actor.id, editable_by=actor.id)
    db.add(poll)
    db.flush()
    round_ = PollRound(
        poll_id=poll.id,
        number=1,
        title=body.title,
        kind=body.kind,
        mode=body.mode,
        deadline=deadline,
    )
    db.add(round_)
    db.flush()
    labels = set()
    for i, opt in enumerate(body.options):
        label = validate_option(db, trip_id, body.kind, opt)
        if label.casefold() in labels:
            fail(422, "duplicate_option", "選項不可重複。")
        labels.add(label.casefold())
        db.add(
            PollOption(
                round_id=round_.id,
                created_by=actor.id,
                option_text=label,
                place_id=opt.place_id,
                ordinal=i,
            )
        )
    await changed(db, poll, actor, "poll.created")
    return poll_view(db, poll, actor.id)


# Once anyone votes, the editor must open a new round to change the rules.
@router.patch("/polls/{poll_id}")
async def edit_poll(poll_id: str, body: PollEdit, db: Db, actor: Actor):
    poll, round_ = poll_for_write(db, poll_id, actor, body, author=True)
    require_open(round_)
    if db.scalar(select(Ballot.id).where(Ballot.round_id == round_.id).limit(1)):
        fail(409, "new_round_required", "已有成員投票，請結束本輪並開啟新一輪再修改規則。")
    round_.title, round_.mode, round_.deadline = (
        body.title,
        body.mode,
        validate_deadline(body.deadline),
    )
    poll.version += 1
    await changed(db, poll, actor, "poll.updated")
    return poll_view(db, poll, actor.id)


# Change the option version so earlier voters know to review their choices.
@router.post("/polls/{poll_id}/options")
async def add_option(poll_id: str, body: NewOption, db: Db, actor: Actor):
    poll, round_ = poll_for_write(db, poll_id, actor, body)
    require_open(round_)
    options = get_options(db, round_)
    label = validate_option(db, poll.trip_id, round_.kind, body)
    if len(options) >= 60 or any(o.option_text.casefold() == label.casefold() for o in options):
        fail(422, "invalid_option", "選項不可重複，每輪最多 60 個。")
    db.add(
        PollOption(
            round_id=round_.id,
            created_by=actor.id,
            option_text=label,
            place_id=body.place_id,
            ordinal=options[-1].ordinal + 1,
        )
    )
    round_.options_version += 1
    poll.version += 1
    await changed(db, poll, actor, "poll.options_added")
    return poll_view(db, poll, actor.id)


# Only the trip owner may contact non-voters. Re-evaluate recipients under the
# trip lock, without returning identities, publishing ballot details or changing versions.
@router.post("/polls/{poll_id}/remind")
def remind_nonvoters(poll_id: str, body: Remind, db: Db, actor: Actor, background: BackgroundTasks):
    begin_sqlite_write(db)
    poll, round_ = poll_for_write(db, poll_id, actor, body, owner=True)
    if round_.id != body.round_id:
        fail(409, "round_changed", "投票輪次已變更，請重新整理。")
    require_open(round_)
    recipients = send_reminders(db, poll, round_.id, actor.id)
    for user_id in recipients:
        background.add_task(
            hub.publish_to, poll.trip_id, user_id, {"type": "notifications.changed"}
        )
    return {"sent_count": len(recipients)}


# Validate the voting rules before replacing this member's ballot for the round.
@router.put("/polls/{poll_id}/ballot")
def cast_vote(poll_id: str, body: Vote, db: Db, actor: Actor, background: BackgroundTasks):
    begin_sqlite_write(db)
    poll, round_ = poll_for_write(db, poll_id, actor, body)
    require_open(round_)
    options = {o.id for o in get_options(db, round_)}
    if round_.mode == "rating":
        if set(body.ratings) != options or body.option_ids:
            fail(422, "invalid_rating", "請為本輪每個選項評定 1 到 5 分。")
        choices = [BallotChoice(option_id=oid, value=score) for oid, score in body.ratings.items()]
    else:
        selected = set(body.option_ids)
        if (
            body.ratings
            or not selected
            or len(selected) != len(body.option_ids)
            or not selected.issubset(options)
            or (round_.mode == "single" and len(selected) != 1)
            or (round_.mode == "ranked" and selected != options)
        ):
            fail(
                422,
                "invalid_ballot",
                "請依照本輪投票方式選擇有效選項，排序時每個選項都要有唯一名次。",
            )
        choices = [
            BallotChoice(option_id=oid, rank=i if round_.mode == "ranked" else None)
            for i, oid in enumerate(body.option_ids, 1)
        ]
    ballot = db.scalar(
        select(Ballot).where(Ballot.round_id == round_.id, Ballot.user_id == actor.id)
    )
    check_version(ballot.version if ballot else 0, body.ballot_version)
    if ballot:
        db.execute(delete(BallotChoice).where(BallotChoice.ballot_id == ballot.id))
        ballot.version += 1
        ballot.submitted_at = utcnow()
    else:
        ballot = Ballot(round_id=round_.id, user_id=actor.id)
        db.add(ballot)
    ballot.options_version = round_.options_version
    db.flush()
    for choice in choices:
        choice.ballot_id = ballot.id
    db.add_all(choices)
    # Keep votes private by skipping shared notifications and poll version changes.
    db.commit()
    background.add_task(hub.publish_to, poll.trip_id, actor.id, {"type": "notifications.changed"})
    return poll_view(db, poll, actor.id)


# Let the poll editor end voting early and make the results visible to members.
@router.post("/polls/{poll_id}/close")
async def close_poll(poll_id: str, body: Version, db: Db, actor: Actor):
    poll, round_ = poll_for_write(db, poll_id, actor, body, author=True)
    require_open(round_)
    round_.closed_at = utcnow()
    poll.version += 1
    await changed(db, poll, actor, "poll.closed")
    return poll_view(db, poll, actor.id)


# Start a new round with only the tied winners, or all options if there was no tie.
@router.post("/polls/{poll_id}/reopen")
async def reopen_poll(poll_id: str, body: Version, db: Db, actor: Actor):
    poll, previous = poll_for_write(db, poll_id, actor, body, author=True)
    if not is_closed(previous):
        fail(409, "poll_open", "請先結束本輪投票。")
    result = round_view(db, previous, actor.id)["results"]
    winners = result["winners"]
    next_round = PollRound(
        poll_id=poll.id,
        number=previous.number + 1,
        title=previous.title,
        kind=previous.kind,
        mode=previous.mode,
    )
    db.add(next_round)
    db.flush()
    for o in get_options(db, previous):
        if len(winners) <= 1 or o.id in winners:
            db.add(
                PollOption(
                    round_id=next_round.id,
                    option_text=o.option_text,
                    place_id=o.place_id,
                    created_by=o.created_by,
                    ordinal=o.ordinal,
                )
            )
    poll.version += 1
    await changed(db, poll, actor, "poll.reopened")
    return poll_view(db, poll, actor.id)


# Add the sole winner of a closed round to the selected day at most once.
@router.post("/polls/{poll_id}/adopt")
async def adopt_poll(poll_id: str, body: Adopt, db: Db, actor: Actor):
    from .planning import append_item

    begin_sqlite_write(db)
    poll, round_ = poll_for_write(db, poll_id, actor, body)
    if not is_closed(round_):
        fail(409, "poll_open", "請先等待投票結束。")
    if round_view(db, round_, actor.id)["results"]["winners"] != [body.option_id]:
        fail(409, "winner_required", "僅有明確勝出選項時才能採用，平票可開啟新一輪。")
    option = db.get(PollOption, body.option_id)
    previous = db.execute(
        select(ItineraryItem.id, ItineraryItem.deleted_at, ItineraryItem.day_id)
        .select_from(PollAdoption)
        .outerjoin(ItineraryItem, ItineraryItem.id == PollAdoption.item_id)
        .where(PollAdoption.option_id == option.id, PollAdoption.day_id == body.day_id)
    ).one_or_none()
    if previous:
        # Do not recreate a winning activity that someone moved or deleted.
        if previous.id is None or previous.deleted_at is not None:
            fail(409, "adopted_item_removed", "先前採用的活動已刪除，請查看每日行程的變更紀錄。")
        if previous.day_id != body.day_id:
            fail(409, "adopted_item_moved", "先前採用的活動已移至其他日期，請查看每日行程。")
        return {"item_id": previous.id}
    item = append_item(
        db,
        poll.trip_id,
        actor.id,
        body.day_id,
        option.option_text,
        item_type="place" if round_.kind == "place" else "custom",
        place_id=option.place_id,
    )
    db.flush()
    db.add(PollAdoption(option_id=option.id, day_id=body.day_id, item_id=item.id))
    await changed(db, poll, actor, "poll.adopted")
    return {"item_id": item.id}


# Record the removal before deleting the poll and notifying the trip.
@router.delete("/polls/{poll_id}")
async def delete_poll(poll_id: str, body: Version, db: Db, actor: Actor):
    poll, _ = poll_for_write(db, poll_id, actor, body, author=True)
    trip_id = poll.trip_id
    audit(db, trip_id, actor.id, "poll", poll_id, "poll.deleted")
    db.delete(poll)
    db.commit()
    await hub.publish(trip_id, {"type": "poll.deleted", "id": poll_id})
    return {"ok": True}


# Give the owner control of polls managed by a departing member.
def transfer_poll_edits(db: Session, trip_id: str, departed_id: str, owner_id: str):
    db.execute(
        update(Poll)
        .where(Poll.trip_id == trip_id, Poll.editable_by == departed_id)
        .values(editable_by=owner_id, version=Poll.version + 1)
    )


def serialize_comment(comment, nickname, images=()):
    return {
        "id": comment.id,
        "author_id": comment.author_id,
        "nickname": nickname,
        "parent_id": comment.parent_id,
        "content": comment.content,
        "attachments": [] if comment.deleted else images,
        "deleted": comment.deleted,
        "version": comment.version,
        "created_at": as_utc(comment.created_at).isoformat(),
        "updated_at": as_utc(comment.updated_at).isoformat() if comment.updated_at else None,
    }


# Return the discussion in posting order with only attachments this member can read.
@router.get("/trips/{trip_id}/comments")
def list_comments(trip_id: str, db: Db, actor: Actor) -> list[dict]:
    require_member(db, trip_id, actor.id)
    rows = db.execute(
        select(Comment, User.nickname)
        .join(User, User.id == Comment.author_id)
        .where(Comment.trip_id == trip_id)
        .order_by(Comment.created_at, Comment.id)
    )
    images = bound_files(db, trip_id, "comment", actor.id)
    return [serialize_comment(c, name, images[c.id]) for c, name in rows]


async def notify_comment(ids):
    try:
        await deliver_mentions(ids)
    except (HTTPError, SQLAlchemyError, OSError, RuntimeError, ValueError):
        logging.getLogger(__name__).warning("Mention delivery unavailable; inbox records retained")


# Save the comment, linked files, and mentions together before sending notifications.
def save_comment(db, comment, actor, action, background, previous_text="", attachment_ids=None):
    db.flush()
    trip_id, comment_id = comment.trip_id, comment.id
    audit(db, trip_id, actor.id, "comment", comment_id, action)
    notices = queue_mentions(db, comment, actor, previous_text) if not comment.deleted else []
    if attachment_ids is not None:
        bind_files(db, trip_id, "comment", comment_id, attachment_ids, actor.id)
        db.flush()
    images = (
        bound_files(db, trip_id, "comment", actor.id, [comment_id]) if not comment.deleted else {}
    )
    result = serialize_comment(
        comment, db.get(User, comment.author_id).nickname, images.get(comment_id, [])
    )
    db.commit()
    background.add_task(hub.publish, trip_id, {"type": action, "id": comment_id})
    if notices:
        background.add_task(notify_comment, notices)
    return result


# Accept replies only to existing comments in this trip that have not been deleted.
@router.post("/trips/{trip_id}/comments", status_code=201)
def post_comment(
    trip_id: str,
    body: NewComment,
    background: BackgroundTasks,
    db: Db,
    actor: Actor,
    idempotency_key: Annotated[str | None, Header(max_length=128)] = None,
):
    require_member(db, trip_id, actor.id, lock=True)
    comment_id, existing = creation_id(db, Comment, actor, trip_id, body, idempotency_key)
    if existing:
        return serialize_comment(
            existing,
            actor.nickname,
            bound_files(db, trip_id, "comment", actor.id, [existing.id])[existing.id],
        )
    if body.parent_id:
        parent = db.get(Comment, body.parent_id)
        if not parent or parent.trip_id != trip_id or parent.deleted:
            fail(422, "invalid_parent", "回覆的留言已刪除或不存在。")
    comment = Comment(
        id=comment_id,
        trip_id=trip_id,
        author_id=actor.id,
        content=body.content,
        parent_id=body.parent_id,
    )
    db.add(comment)
    return save_comment(
        db, comment, actor, "comment.created", background, attachment_ids=body.attachment_ids
    )


# Only authors may edit comments, but the trip owner can also remove them.
def comment_for_write(db, comment_id, actor, body, *, removing=False):
    trip_id = db.scalar(select(Comment.trip_id).where(Comment.id == comment_id))
    if not trip_id:
        fail(404, "comment_not_found", "找不到此留言。")
    trip = require_member(db, trip_id, actor.id, lock=True)
    comment = db.get(Comment, comment_id)
    if not comment or comment.deleted:
        fail(404, "comment_not_found", "此留言已刪除。")
    if comment.author_id != actor.id and not (removing and trip.owner_id == actor.id):
        fail(403, "comment_forbidden", "你沒有管理此留言的權限。")
    check_version(comment.version, body.version)
    return comment


# Compare the previous text with the edit so only new mentions trigger notifications.
@router.patch("/comments/{comment_id}")
def edit_comment(
    comment_id: str, body: CommentEdit, db: Db, actor: Actor, background: BackgroundTasks
):
    comment = comment_for_write(db, comment_id, actor, body)
    previous = comment.content
    comment.content, comment.updated_at = body.content, utcnow()
    comment.version += 1
    return save_comment(
        db, comment, actor, "comment.updated", background, previous, body.attachment_ids
    )


# Clear the text and keep the comment ID so replies stay connected.
@router.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: str, body: Version, db: Db, actor: Actor, background: BackgroundTasks
):
    comment = comment_for_write(db, comment_id, actor, body, removing=True)
    comment.deleted, comment.content, comment.updated_at = True, "", utcnow()
    comment.version += 1
    return save_comment(db, comment, actor, "comment.deleted", background)

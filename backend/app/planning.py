# Trip members can shortlist places, schedule activities, and restore earlier plans here.

from datetime import timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Request
from fastapi.encoders import jsonable_encoder
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)
from sqlalchemy import delete, func, select, update

from app.core import DB, Actor, audit, digest, fail, require_member
from app.models import AuditLog, CreationKey, Trip, User, as_utc, utcnow
from app.place_search import search_public_places
from app.planning_models import Candidate, EditLease, EntityRevision, ItineraryItem, Place, TripDay
from app.planning_time import annotate_schedule, validate_item_clocks, validate_zone
from app.planning_weather import forecast
from app.realtime import hub

router = APIRouter(tags=["行程與景點"])
Key = Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
ItemType = Literal["place", "food", "transit", "stay", "flight", "custom"]
Status = Literal["must", "want", "maybe", "skip"]
Clock = Annotated[str, StringConstraints(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
Duration = Annotated[int, Field(gt=0, le=1440)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DayInput(Input):
    title: str = Field("", max_length=150)
    timezone: str = Field("Asia/Taipei", max_length=64)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        return validate_zone(value)


class PlaceFields(Input):
    address: str = Field("", max_length=800)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    country: str = Field("", max_length=100)
    city: str = Field("", max_length=100)
    category: ItemType = "place"
    status: Status = "want"
    tags: list[Annotated[str, StringConstraints(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=20
    )
    duration: Duration | None = None
    cost: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    opening_hours: str = Field("", max_length=400)
    website: str = Field("", max_length=2000)
    photo_url: str = Field("", max_length=2000)
    notes: str = Field("", max_length=4000)

    @field_validator("website", "photo_url")
    @classmethod
    def valid_url(cls, value):
        if value:
            TypeAdapter(HttpUrl).validate_python(value)
        return value


class PlaceInput(PlaceFields):
    name: Name

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("請一起填寫經度與緯度。")
        return self


# A change needs both the version the editor saw and the temporary lock held by that tab.
class Mutation(Input):
    version: int = Field(gt=0)
    lease_id: str = Field(min_length=1, max_length=36)


class PlaceEdit(PlaceFields, Mutation):
    name: Name | None = None


class CandidateRestore(Mutation):
    place_id: str


class ItemFields(Input):
    timezone: str | None = Field(None, max_length=64)
    _valid_zone = field_validator("timezone")(validate_zone)
    item_type: ItemType = "custom"
    place_id: str | None = None
    start_time: Clock | None = None
    end_time: Clock | None = None
    duration: Duration | None = None
    notes: str = Field("", max_length=4000)


# An activity can use an end time or a duration once it has a start time.
class ItemInput(ItemFields):
    title: Name

    @model_validator(mode="after")
    def time_range(self):
        if (self.end_time or self.duration) and not self.start_time:
            raise ValueError("設定結束或停留時間時，請先填寫開始時間。")
        if self.end_time and (self.duration or self.end_time <= self.start_time):
            raise ValueError("結束時間須晚於開始時間，請擇一填寫結束或停留時間。")
        return self


class ItemEdit(ItemFields, Mutation):
    title: Name | None = None


class ItemMove(Mutation):
    day_id: str
    position: int = Field(ge=0)


class LeaseInput(Input):
    resource_type: Literal["place", "item"]
    resource_id: str


# Move a departing member's editing rights and release their temporary locks.
def transfer_edits(db, trip_id, from_user_id, to_user_id):
    for model in (ItineraryItem, Place):
        db.execute(
            update(model)
            .where(model.trip_id == trip_id, model.editable_by == from_user_id)
            .values(editable_by=to_user_id, version=model.version + 1)
        )
    db.execute(
        delete(EditLease).where(EditLease.trip_id == trip_id, EditLease.user_id == from_user_id)
    )


# Check membership through the record's own trip before returning a fresh copy.
def access(db, model, resource_id, user_id, lock=False):
    trip_id = db.scalar(select(model.trip_id).where(model.id == resource_id))
    if not trip_id:
        fail(404, "not_found", "找不到這筆旅程資料。")
    require_member(db, trip_id, user_id, lock=lock)
    row = db.get(model, resource_id, populate_existing=True)
    if row is None:
        fail(404, "not_found", "這筆資料已移除。")
    return row


def require_editor(row, user_id):
    if row.editable_by != user_id:
        fail(403, "not_editor", "只有目前的編輯權持有人可以修改這筆資料。")


# Commit the change and its history before asking members to reload it.
async def finish(db, trip_id, event, actor, kind, entity_id, changes=None):
    audit(db, trip_id, actor, kind, entity_id, event, changes)
    db.commit()
    await hub.publish(trip_id, {"type": event, "resource_id": entity_id})


def creation_request(db, model, user_id, parent_id, key, payload):
    """Callers that may create a record must lock the trip before checking for a retry."""
    if not key:
        return None, None
    operation = model.__tablename__
    fingerprint = digest(parent_id + payload.model_dump_json())
    previous = db.scalar(
        select(CreationKey).where(
            CreationKey.user_id == user_id,
            CreationKey.operation == operation,
            CreationKey.key == key,
        )
    )
    if previous:
        if previous.request_hash != fingerprint:
            fail(409, "idempotency_conflict", "相同請求識別碼已用於其他資料。")
        row = db.get(model, previous.resource_id)
        if row is None or getattr(row, "deleted_at", None):
            fail(409, "resource_removed", "該請求建立的資料已被移除。")
        return row, None
    # When creating a record, call record_creation() to save the key in the same transaction.
    return None, CreationKey(
        user_id=user_id, operation=operation, key=key, request_hash=fingerprint
    )


def record_creation(db, key, resource_id):
    if key is not None:
        key.resource_id = resource_id
        db.add(key)


# Validate the full record so an edit to one field cannot conflict with a saved value.
def merge_patch(schema, original, patch):
    supplied = patch.model_dump(exclude_unset=True, exclude={"lease_id", "version"})
    try:
        return schema.model_validate(original | supplied).model_dump()
    except ValidationError as exc:
        message = exc.errors()[0]["msg"].removeprefix("Value error, ")
        fail(
            422,
            "invalid_edit",
            message if any("\u4e00" <= c <= "\u9fff" for c in message) else "請檢查修改的欄位。",
        )


def lease_for(db, kind, resource_id):
    return db.scalar(
        select(EditLease).where(
            EditLease.resource_type == kind, EditLease.resource_id == resource_id
        )
    )


def active(lease):
    return lease is not None and as_utc(lease.expires_at) > utcnow()


# Check the editor, version, and session lock before saving a copy of the previous version.
def authorize_write(db, request, row, kind, user_id, mutation, *, restoring=False):
    require_editor(row, user_id)
    if row.version != mutation.version:
        fail(409, "stale_version", "資料已更新，請重新開啟最新內容。")
    lease = lease_for(db, kind, row.id)
    if not active(lease) or (lease.id, lease.user_id, lease.session_id) != (
        mutation.lease_id,
        user_id,
        request.state.session_id,
    ):
        fail(423, "lease_required", "編輯鎖定已失效，請重新開啟編輯。")
    db.delete(lease)
    if isinstance(row, ItineraryItem) and row.deleted_at and not restoring:
        fail(409, "item_removed", "這個活動已移除，請先復原。")
    if kind == "place":
        if row.deleted_at and not restoring:
            fail(409, "place_removed", "原始景點已移除，請先從變更紀錄復原。")
        candidate = db.scalar(select(Candidate).where(Candidate.place_id == row.id))
        data = fields(row, set(PlaceInput.model_fields) - {"status"}) | {"status": candidate.status}
        snapshot = PlaceInput.model_validate(data).model_dump(mode="json") | {
            "candidate": not candidate.removed_at,
            "removed": bool(row.deleted_at),
        }
    else:
        snapshot = ItemInput.model_validate(fields(row, ItemInput.model_fields)).model_dump(
            mode="json"
        )
        snapshot.update(day_id=row.day_id, position=row.position, removed=bool(row.deleted_at))
    db.add(
        EntityRevision(
            trip_id=row.trip_id,
            actor_id=user_id,
            resource_id=row.id,
            kind=kind,
            version=row.version,
            snapshot=snapshot,
        )
    )


# Reserve one place or activity for this editing session for 90 seconds.
@router.post("/edit-leases")
async def acquire_lease(payload: LeaseInput, request: Request, db: DB, user: Actor):
    model = Place if payload.resource_type == "place" else ItineraryItem
    resource = access(db, model, payload.resource_id, user.id, lock=True)
    require_editor(resource, user.id)
    previous = lease_for(db, payload.resource_type, resource.id)
    if active(previous):
        editor = db.get(User, previous.user_id)
        fail(423, "already_editing", f"{editor.nickname} 正在編輯這筆資料。")
    if previous:
        db.delete(previous)
        db.flush()
    lease = EditLease(
        trip_id=resource.trip_id,
        resource_id=resource.id,
        resource_type=payload.resource_type,
        user_id=user.id,
        session_id=request.state.session_id,
        expires_at=utcnow() + timedelta(seconds=90),
    )
    db.add(lease)
    db.commit()
    await hub.publish(resource.trip_id, {"type": "locks", "resource_type": lease.resource_type})
    return {"id": lease.id, "expires_at": lease.expires_at, "version": resource.version}


# Only the session that obtained the lock can renew or release it.
def owned_lease(db, lease_id, request, user):
    lease = access(db, EditLease, lease_id, user.id, lock=True)
    if (lease.user_id, lease.session_id) != (user.id, request.state.session_id):
        fail(403, "not_editor", "這個編輯鎖定屬於其他工作階段。")
    return lease


# Extend an active lock without reviving an expired one.
@router.post("/edit-leases/{lease_id}/renew")
def renew_lease(lease_id: str, request: Request, db: DB, user: Actor):
    lease = owned_lease(db, lease_id, request, user)
    if not active(lease):
        fail(423, "lease_expired", "鎖定已到期，請重新開啟編輯。")
    lease.expires_at = utcnow() + timedelta(seconds=90)
    db.commit()
    return {"expires_at": lease.expires_at}


# Tell other tabs when the editor gives up the lock.
@router.delete("/edit-leases/{lease_id}")
async def release_lease(lease_id: str, request: Request, db: DB, user: Actor):
    lease = owned_lease(db, lease_id, request, user)
    trip_id = lease.trip_id
    db.delete(lease)
    db.commit()
    await hub.publish(trip_id, {"type": "locks", "resource_type": lease.resource_type})
    return {"released": True}


def editors(db, trip_id):
    return dict(
        db.execute(
            select(EditLease.resource_id, User.nickname)
            .join(User, User.id == EditLease.user_id)
            .where(EditLease.trip_id == trip_id, EditLease.expires_at > utcnow())
        ).all()
    )


def fields(row, names):
    return {name: getattr(row, name) for name in names}


# Use the same allowlists for list queries and individual write responses.
PLACE_FIELDS = tuple(name for name in PlaceInput.model_fields if name != "status") + (
    "id",
    "created_by",
    "editable_by",
    "version",
    "created_at",
    "updated_at",
)
ITEM_FIELDS = (
    *ItemInput.model_fields,
    "id",
    "day_id",
    "created_by",
    "editable_by",
    "position",
    "version",
)


def place_dict(place, candidate):
    return {
        **fields(place, PLACE_FIELDS),
        "candidate": not candidate.removed_at,
        "status": candidate.status,
        "candidate_id": candidate.id,
        "editing_by": None,
    }


# Return all remaining places, including those taken off the shortlist.
@router.get("/trips/{trip_id}/places")
def list_places(trip_id: str, db: DB, user: Actor) -> list[dict]:
    require_member(db, trip_id, user.id)
    editing = editors(db, trip_id)
    rows = db.execute(
        select(
            *(getattr(Place, name) for name in PLACE_FIELDS),
            Candidate.id.label("candidate_id"),
            Candidate.status,
            Candidate.removed_at.is_(None).label("candidate"),
        )
        .join(Candidate, Candidate.place_id == Place.id)
        .where(Place.trip_id == trip_id, Place.deleted_at.is_(None))
        .order_by(Place.created_at, Place.id)
    )
    # Keep the same numeric cost and UTC offset as individual write responses.
    return [
        dict(
            row,
            created_at=row["created_at"].isoformat(),
            updated_at=row["updated_at"].isoformat(),
            cost=jsonable_encoder(row["cost"]),
            editing_by=editing.get(row["id"]),
        )
        for row in rows.mappings()
    ]


# Check trip access before sending the search text to the place provider.
@router.get("/trips/{trip_id}/place-search")
async def search_places(
    trip_id: str, db: DB, user: Actor, q: Annotated[str, Query(min_length=1, max_length=120)]
):
    require_member(db, trip_id, user.id)
    return await search_public_places(q, user.id)


# Show who changed this place and which fields changed, newest first.
@router.get("/places/{place_id}/history")
def place_history(place_id: str, db: DB, user: Actor):
    place = access(db, Place, place_id, user.id)
    rows = db.execute(
        select(AuditLog, User.nickname)
        .join(User, User.id == AuditLog.actor_id)
        .where(
            AuditLog.trip_id == place.trip_id,
            AuditLog.entity_type == "place",
            AuditLog.entity_id == place_id,
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    )
    return [
        {
            "actor": nickname,
            "action": entry.action,
            "changes": entry.changes,
            "created_at": as_utc(entry.created_at),
        }
        for entry, nickname in rows
    ]


# Add the place and its shortlist entry together, with the creator as editor.
@router.post("/trips/{trip_id}/places", status_code=201)
async def create_place(trip_id: str, payload: PlaceInput, db: DB, user: Actor, key: Key = None):
    require_member(db, trip_id, user.id, lock=True)
    previous, record = creation_request(db, Place, user.id, trip_id, key, payload)
    if previous:
        return place_dict(
            previous, db.scalar(select(Candidate).where(Candidate.place_id == previous.id))
        )
    place = Place(
        trip_id=trip_id,
        created_by=user.id,
        editable_by=user.id,
        **payload.model_dump(exclude={"status"}),
    )
    db.add(place)
    db.flush()
    candidate = Candidate(trip_id=trip_id, place_id=place.id, status=payload.status)
    db.add(candidate)
    record_creation(db, record, place.id)
    await finish(db, trip_id, "place.created", user.id, "place", place.id)
    return place_dict(place, candidate)


# Hide the place and remove it from the shortlist while preserving scheduled references.
@router.delete("/places/{place_id}")
async def delete_place(place_id: str, payload: Mutation, request: Request, db: DB, user: Actor):
    place = access(db, Place, place_id, user.id, lock=True)
    authorize_write(db, request, place, "place", user.id, payload)
    candidate = db.scalar(select(Candidate).where(Candidate.place_id == place.id))
    place.deleted_at = place.updated_at = utcnow()
    candidate.removed_at = candidate.removed_at or place.deleted_at
    place.version += 1
    await finish(db, place.trip_id, "place.deleted", user.id, "place", place.id)
    return {"deleted": True, "version": place.version}


# Record the old and new values of each changed field for the place history.
@router.patch("/places/{place_id}")
async def edit_place(place_id: str, payload: PlaceEdit, request: Request, db: DB, user: Actor):
    place = access(db, Place, place_id, user.id, lock=True)
    authorize_write(db, request, place, "place", user.id, payload)
    candidate = db.scalar(select(Candidate).where(Candidate.place_id == place_id))
    delta = {}
    original = fields(place, set(PlaceInput.model_fields) - {"status"}) | {
        "status": candidate.status
    }
    for key, value in merge_patch(PlaceInput, original, payload).items():
        target = candidate if key == "status" else place
        if getattr(target, key) != value:
            delta[key] = {"before": str(getattr(target, key)), "after": str(value)}
            setattr(target, key, value)
    place.version += 1
    place.updated_at = utcnow()
    await finish(db, place.trip_id, "place.updated", user.id, "place", place.id, delta)
    return place_dict(place, candidate)


# Remove or restore a shortlist entry without deleting the place or its scheduled visits.
async def update_candidate(trip_id, place_id, payload, request, db, user, restore):
    require_member(db, trip_id, user.id, lock=True)
    place = db.get(Place, place_id)
    if not place or place.trip_id != trip_id:
        fail(404, "not_found", "找不到景點。")
    authorize_write(db, request, place, "place", user.id, payload)
    candidate = db.scalar(select(Candidate).where(Candidate.place_id == place.id))
    candidate.removed_at = None if restore else utcnow()
    place.updated_at = utcnow()
    place.version += 1
    event = "candidate.restored" if restore else "candidate.removed"
    await finish(db, trip_id, event, user.id, "place", place.id)
    return place_dict(place, candidate)


@router.post("/trips/{trip_id}/candidates")
async def restore_candidate(
    trip_id: str, payload: CandidateRestore, request: Request, db: DB, user: Actor
):
    return await update_candidate(trip_id, payload.place_id, payload, request, db, user, True)


@router.delete("/trips/{trip_id}/candidates/{candidate_id}")
async def remove_candidate(
    trip_id: str, candidate_id: str, payload: Mutation, request: Request, db: DB, user: Actor
):
    require_member(db, trip_id, user.id, lock=True)
    candidate = db.get(Candidate, candidate_id)
    if not candidate or candidate.trip_id != trip_id:
        fail(404, "not_found", "找不到這筆候選景點。")
    return await update_candidate(trip_id, candidate.place_id, payload, request, db, user, False)


def item_dict(item):
    return {**fields(item, ITEM_FIELDS), "editing_by": None}


def minutes(clock):
    hour, minute = map(int, clock.split(":"))
    return hour * 60 + minute


# Flag activities with overlapping clock times when returning a previously created day.
def mark_overlaps(items):
    intervals = []
    for item in items:
        item["overlap"] = False
        if item["start_time"]:
            start = minutes(item["start_time"])
            end = minutes(item["end_time"]) if item["end_time"] else start + (item["duration"] or 1)
            for other_start, other_end, other in intervals:
                if start < other_end and other_start < end:
                    other["overlap"] = item["overlap"] = True
            intervals.append((start, end, item))


def day_dict(day, trip, items):
    date = trip.start_date + timedelta(days=day.day_number - 1) if trip.start_date else None
    return {**fields(day, ("id", "day_number", "title", "timezone")), "date": date, "items": items}


# Group activities by day and add time suggestions and conflicts to the response.
@router.get("/trips/{trip_id}/days")
def list_days(trip_id: str, db: DB, user: Actor) -> list[dict]:
    trip = require_member(db, trip_id, user.id)
    days = db.scalars(
        select(TripDay).where(TripDay.trip_id == trip_id).order_by(TripDay.day_number)
    )
    editing = editors(db, trip_id)
    grouped = {}
    durations = {}
    rows = db.execute(
        select(
            *(getattr(ItineraryItem, name) for name in ITEM_FIELDS),
            Place.duration.label("place_duration"),
            Place.deleted_at,
            Place.name,
            Place.address,
        )
        .outerjoin(Place, (Place.id == ItineraryItem.place_id) & (Place.trip_id == trip_id))
        .where(ItineraryItem.trip_id == trip_id, ItineraryItem.deleted_at.is_(None))
        .order_by(ItineraryItem.position, ItineraryItem.id)
    )
    for row in rows.mappings():
        data = {name: row[name] for name in ITEM_FIELDS}
        data["editing_by"] = editing.get(data["id"])
        # Keep the name and address available after the original place is removed.
        if row["deleted_at"]:
            data["archived_place"] = {"name": row["name"], "address": row["address"]}
        if row["place_duration"] is not None:
            durations[data["place_id"]] = row["place_duration"]
        grouped.setdefault(data["day_id"], []).append(data)
    result = [day_dict(day, trip, grouped.get(day.id, [])) for day in days]
    annotate_schedule(result, durations)
    return result


# Append the next numbered day or return the existing day on a retry.
@router.post("/trips/{trip_id}/days", status_code=201)
async def add_day(trip_id: str, payload: DayInput, db: DB, user: Actor, key: Key = None):
    trip = require_member(db, trip_id, user.id, lock=True)
    previous, record = creation_request(db, TripDay, user.id, trip_id, key, payload)
    if previous:
        items = [item_dict(row) for row in day_items(db, previous.id, "")]
        mark_overlaps(items)
        return day_dict(previous, trip, items)
    highest = db.scalar(select(func.max(TripDay.day_number)).where(TripDay.trip_id == trip_id)) or 0
    day = TripDay(trip_id=trip_id, day_number=highest + 1, **payload.model_dump())
    db.add(day)
    db.flush()
    record_creation(db, record, day.id)
    await finish(db, trip_id, "day.created", user.id, "day", day.id)
    return day_dict(day, trip, [])


def validate_place(db, trip_id, place_id, *, historical=False):
    if place_id:
        place = db.get(Place, place_id)
        if not place or place.trip_id != trip_id or (place.deleted_at and not historical):
            fail(404, "not_found", "找不到旅程中的景點。")


def append_item(db, trip_id, user_id, day_id, title, item_type="custom", place_id=None):
    """Append an activity to the day's schedule while the caller holds the trip lock."""
    day = db.get(TripDay, day_id)
    if not day or day.trip_id != trip_id:
        fail(404, "not_found", "找不到旅程中的日期。")
    validate_place(db, trip_id, place_id)
    last = db.scalar(
        select(func.max(ItineraryItem.position)).where(
            ItineraryItem.day_id == day_id, ItineraryItem.deleted_at.is_(None)
        )
    )
    item = ItineraryItem(
        trip_id=trip_id,
        day_id=day_id,
        title=title,
        item_type=item_type,
        place_id=place_id,
        created_by=user_id,
        editable_by=user_id,
        position=0 if last is None else last + 1,
    )
    db.add(item)
    db.flush()
    return item


# Check that the local times exist on this date before scheduling the activity.
@router.post("/days/{day_id}/items", status_code=201)
async def add_item(day_id: str, payload: ItemInput, db: DB, user: Actor, key: Key = None):
    day = access(db, TripDay, day_id, user.id, lock=True)
    previous, record = creation_request(db, ItineraryItem, user.id, day_id, key, payload)
    if previous:
        return item_dict(previous)
    validate_item_clocks(
        db.get(Trip, day.trip_id).start_date,
        day,
        payload.timezone,
        payload.start_time,
        payload.end_time,
        payload.title,
    )
    item = append_item(
        db, day.trip_id, user.id, day_id, payload.title, payload.item_type, payload.place_id
    )
    record_creation(db, record, item.id)
    for field in ("start_time", "end_time", "duration", "notes", "timezone"):
        setattr(item, field, getattr(payload, field))
    await finish(db, day.trip_id, "item.created", user.id, "item", item.id)
    return item_dict(item)


# An activity can keep its existing link to a removed place but cannot switch to one.
@router.patch("/itinerary-items/{item_id}")
async def edit_item(item_id: str, payload: ItemEdit, request: Request, db: DB, user: Actor):
    item = access(db, ItineraryItem, item_id, user.id, lock=True)
    authorize_write(db, request, item, "item", user.id, payload)
    merged = merge_patch(ItemInput, fields(item, ItemInput.model_fields), payload)
    validate_place(
        db, item.trip_id, merged["place_id"], historical=item.place_id == merged["place_id"]
    )
    validate_item_clocks(
        db.get(Trip, item.trip_id).start_date,
        db.get(TripDay, item.day_id),
        merged["timezone"],
        merged["start_time"],
        merged["end_time"],
        merged["title"],
    )
    for key, value in merged.items():
        setattr(item, key, value)
    item.version += 1
    await finish(db, item.trip_id, "item.updated", user.id, "item", item.id)
    return item_dict(item)


def day_items(db, day_id, exclude_id):
    return list(
        db.scalars(
            select(ItineraryItem)
            .where(
                ItineraryItem.day_id == day_id,
                ItineraryItem.id != exclude_id,
                ItineraryItem.deleted_at.is_(None),
            )
            .order_by(ItineraryItem.position, ItineraryItem.id)
        )
    )


def renumber(items):
    for position, item in enumerate(items):
        item.position = position


# Check local times on the destination day and renumber the activities on each affected day.
@router.post("/itinerary-items/{item_id}/move")
async def move_item(item_id: str, payload: ItemMove, request: Request, db: DB, user: Actor):
    item = access(db, ItineraryItem, item_id, user.id, lock=True)
    authorize_write(db, request, item, "item", user.id, payload)
    destination = db.get(TripDay, payload.day_id)
    if not destination or destination.trip_id != item.trip_id:
        fail(404, "not_found", "目的日期不在這趟旅程中。")
    validate_item_clocks(
        db.get(Trip, item.trip_id).start_date,
        destination,
        item.timezone,
        item.start_time,
        item.end_time,
        item.title,
    )
    if item.day_id != destination.id:
        renumber(day_items(db, item.day_id, item.id))
    ordered = day_items(db, destination.id, item.id)
    ordered.insert(min(payload.position, len(ordered)), item)
    item.day_id = destination.id
    renumber(ordered)
    item.version += 1
    await finish(db, item.trip_id, "item.moved", user.id, "item", item.id)
    return item_dict(item)


# Close the gap in the day's order and keep the removed record for recovery.
@router.delete("/itinerary-items/{item_id}")
async def delete_item(item_id: str, payload: Mutation, request: Request, db: DB, user: Actor):
    item = access(db, ItineraryItem, item_id, user.id, lock=True)
    authorize_write(db, request, item, "item", user.id, payload)
    renumber(day_items(db, item.day_id, item.id))
    item.deleted_at = utcnow()
    item.version += 1
    await finish(db, item.trip_id, "item.deleted", user.id, "item", item_id)
    return {"deleted": True}


class RestoreVersion(Mutation):
    restore_version: int = Field(ge=1)


# List earlier versions alongside the current version and the member's editing rights.
@router.get("/trips/{trip_id}/planner-history")
def planner_history(trip_id: str, db: DB, user: Actor) -> list[dict]:
    require_member(db, trip_id, user.id)
    # Join by both resource kind and trip. Deleted records are still restorable.
    version = func.coalesce(Place.version, ItineraryItem.version)
    editor = func.coalesce(Place.editable_by, ItineraryItem.editable_by)
    rows = db.execute(
        select(
            EntityRevision.id,
            EntityRevision.resource_id,
            EntityRevision.kind,
            func.coalesce(
                EntityRevision.snapshot["name"].as_string(),
                EntityRevision.snapshot["title"].as_string(),
            ).label("title"),
            EntityRevision.version,
            version.label("current_version"),
            (editor == user.id).label("editable"),
            User.nickname.label("actor"),
            EntityRevision.created_at.label("at"),
        )
        .select_from(EntityRevision)
        .join(User, User.id == EntityRevision.actor_id)
        .outerjoin(
            Place,
            (EntityRevision.kind == "place")
            & (Place.id == EntityRevision.resource_id)
            & (Place.trip_id == trip_id),
        )
        .outerjoin(
            ItineraryItem,
            (EntityRevision.kind == "item")
            & (ItineraryItem.id == EntityRevision.resource_id)
            & (ItineraryItem.trip_id == trip_id),
        )
        .where(EntityRevision.trip_id == trip_id, version.is_not(None))
        .order_by(EntityRevision.created_at.desc())
    )
    return [dict(row, at=as_utc(row["at"]).isoformat()) for row in rows.mappings()]


# Apply an earlier snapshot as a new version so the restore can also be undone.
@router.post("/planner-history/{kind}/{resource_id}/restore")
async def restore_version(
    kind: Literal["place", "item"],
    resource_id: str,
    payload: RestoreVersion,
    request: Request,
    db: DB,
    user: Actor,
):
    model = Place if kind == "place" else ItineraryItem
    row = access(db, model, resource_id, user.id, lock=True)
    revision = db.scalar(
        select(EntityRevision).where(
            EntityRevision.kind == kind,
            EntityRevision.resource_id == resource_id,
            EntityRevision.trip_id == row.trip_id,
            EntityRevision.version == payload.restore_version,
        )
    )
    if not revision:
        fail(404, "no_revision", "找不到這個歷史版本。")
    authorize_write(db, request, row, kind, user.id, payload, restoring=True)
    snapshot = dict(revision.snapshot)
    if kind == "place":
        candidate = db.scalar(select(Candidate).where(Candidate.place_id == row.id))
        row.deleted_at = utcnow() if snapshot.pop("removed", False) else None
        candidate.removed_at = None if snapshot.pop("candidate") else utcnow()
        values = PlaceInput.model_validate(snapshot).model_dump()
        candidate.status = values.pop("status")
        row.updated_at = utcnow()
    else:
        # If the original position no longer exists, put the activity last.
        previous_day = snapshot.pop("day_id")
        previous_position = snapshot.pop("position")
        removed = snapshot.pop("removed")
        if previous_day != row.day_id and not row.deleted_at:
            renumber(day_items(db, row.day_id, row.id))
        ordered = day_items(db, previous_day, row.id)
        if not removed:
            ordered.insert(min(previous_position, len(ordered)), row)
        renumber(ordered)
        row.day_id, row.deleted_at = previous_day, utcnow() if removed else None
        values = ItemInput.model_validate(snapshot).model_dump()
        validate_place(db, row.trip_id, values["place_id"], historical=True)
        if not removed:
            validate_item_clocks(
                db.get(Trip, row.trip_id).start_date,
                db.get(TripDay, previous_day),
                values["timezone"],
                values["start_time"],
                values["end_time"],
                values["title"],
            )
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    await finish(
        db,
        row.trip_id,
        f"{kind}.restored",
        user.id,
        kind,
        row.id,
        {"restored_version": {"before": payload.version, "after": payload.restore_version}},
    )
    return {"id": row.id, "version": row.version}


# Use the day's first scheduled place with coordinates for the forecast.
# A removed place can still supply coordinates if an activity refers to it.
# Prefer the activity's time zone and fall back to the day's time zone.
@router.get("/days/{day_id}/weather")
async def day_weather(day_id: str, db: DB, user: Actor):
    day = db.get(TripDay, day_id)
    if not day:
        fail(404, "not_found", "找不到這筆旅程資料。")
    trip = require_member(db, day.trip_id, user.id)
    date = day_dict(day, trip, [])["date"]
    location = db.execute(
        select(Place.name, Place.latitude, Place.longitude, ItineraryItem.timezone)
        .join(ItineraryItem, ItineraryItem.place_id == Place.id)
        .where(
            ItineraryItem.day_id == day_id,
            ItineraryItem.deleted_at.is_(None),
            Place.latitude.is_not(None),
        )
        .order_by(ItineraryItem.position)
        .limit(1)
    ).first()
    if location is None:
        return {"available": False, "message": "尚無可用天氣預報"}
    # A slow forecast provider should not occupy a database connection.
    zone = location.timezone or day.timezone
    db.rollback()
    result = await forecast(date, location.latitude, location.longitude, zone)
    return {**result, "place": location.name}

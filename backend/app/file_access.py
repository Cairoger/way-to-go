# A member's access to an attachment depends on both the file and the records it links to.

from collections import defaultdict
from itertools import batched

from sqlalchemy import delete, select

from .core import fail
from .decisions_models import Comment
from .file_models import FileLink, FilePermission, TripFile
from .finance_models import Expense
from .planning_models import ItineraryItem
from .preparation_models import Booking, Task

# Only project the fields needed to enforce each link's visibility.
TARGETS = {
    "item": (ItineraryItem, (ItineraryItem.deleted_at,)),
    "task": (Task, (Task.scope, Task.created_by)),
    "expense": (Expense, ()),
    "booking": (Booking, (Booking.created_by, Booking.segments, Booking.stay)),
    "comment": (Comment, (Comment.deleted, Comment.author_id)),
}


# Each link can restrict who may open a file, even when the file is shared.
def target_access(
    db, trip_id, kind, target_id, user_id, *, writing=False, owns_file=False, targets=None
):
    if kind == "draft":
        return target_id == user_id
    if kind == "trip":
        return target_id == trip_id
    if kind not in TARGETS:
        return False
    model, _ = TARGETS[kind]
    if targets is not None:
        row = targets.get((kind, target_id))
    else:
        row = db.get(model, target_id) if target_id else None
    if not row:
        return owns_file
    if row.trip_id != trip_id:
        return False
    if kind == "item":
        return row.deleted_at is None or owns_file
    if kind == "task":
        return row.scope == "shared" or row.created_by == user_id
    if kind == "comment":
        return owns_file if row.deleted else not writing or row.author_id == user_id
    if kind == "booking":
        # Trip members can see the public booking details.
        # Only the booking creator and listed travelers pass this check for its attachments.
        related = {p["user_id"] for leg in row.segments for p in leg["passengers"]}
        return (
            user_id == row.created_by
            or user_id in related
            or user_id in (row.stay or {}).get("guests", [])
        )
    return True


def check_target(db, trip_id, kind, target_id, user_id, *, writing=False):
    if not target_access(db, trip_id, kind, target_id, user_id, writing=writing):
        fail(403, "FILE_TARGET_DENIED", "你沒有這個附件關聯項目的權限。")


def links_for(db, file_id):
    return db.scalars(select(FileLink).where(FileLink.file_id == file_id)).all()


def grants_for(db, file_id):
    return list(db.scalars(select(FilePermission.user_id).where(FilePermission.file_id == file_id)))


# Private files require ownership or a place on the reader list.
def allowed(db, row, user_id, links=None, *, grants=None, targets=None):
    if (
        row.private
        and user_id != row.owner_id
        and user_id not in (grants if grants is not None else grants_for(db, row.id))
    ):
        return False
    # Even a direct download must pass the access check for every linked record.
    links = links if links is not None else links_for(db, row.id)
    if not links:
        return user_id == row.owner_id
    for link in links:
        if not target_access(
            db,
            row.trip_id,
            link.kind,
            link.target_id,
            user_id,
            owns_file=row.owner_id == user_id,
            targets=targets,
        ):
            return False
    return True


# Only the file owner can see who has explicit permission to read it.
def file_card(db, row, user_id, links=None, grants=None):
    links = links_for(db, row.id) if links is None else links
    if row.owner_id == user_id and grants is None:
        grants = grants_for(db, row.id)
    return {
        "id": row.id,
        "filename": row.filename,
        "size": row.size,
        "mime": row.mime,
        "category": row.category,
        "owner_id": row.owner_id,
        "editable": row.owner_id == user_id,
        "private": row.private,
        "reader_ids": grants if row.owner_id == user_id else [],
        "version": row.version,
        "removed": bool(row.removed_at),
        "created_at": row.created_at.isoformat(),
        "links": [{"kind": x.kind, "target_id": x.target_id} for x in links],
    }


# Fetch all links, including those outside a filtered list. Every link must pass
# the same access checks as an individual download. Never load the attachment bytes.
def readable_files(db, rows, user_id):
    for batch in batched(rows, 500):
        ids = [row.id for row in batch]
        grants = defaultdict(list)
        for file_id, reader in db.execute(
            select(FilePermission.file_id, FilePermission.user_id).where(
                FilePermission.file_id.in_(ids)
            )
        ):
            grants[file_id].append(reader)
        links = defaultdict(list)
        by_kind = defaultdict(set)
        for link in db.execute(
            select(FileLink.file_id, FileLink.kind, FileLink.target_id).where(
                FileLink.file_id.in_(ids)
            )
        ):
            links[link.file_id].append(link)
            if link.kind in TARGETS:
                by_kind[link.kind].add(link.target_id)
        targets = {}
        for kind, target_ids in by_kind.items():
            model, fields = TARGETS[kind]
            for group in batched(target_ids, 500):
                for target in db.execute(
                    select(model.id, model.trip_id, *fields).where(model.id.in_(group))
                ):
                    targets[kind, target.id] = target
        for row in batch:
            related, readers = links[row.id], grants[row.id]
            if allowed(db, row, user_id, related, grants=readers, targets=targets):
                yield row, related, readers


# Group visible attachments by the record they belong to.
def bound_files(db, trip_id, kind, user_id, target_ids=None):
    stmt = (
        select(TripFile)
        .join(FileLink, FileLink.file_id == TripFile.id)
        .where(TripFile.trip_id == trip_id, FileLink.kind == kind, TripFile.removed_at.is_(None))
    )
    if target_ids is not None:
        target_ids = set(target_ids)
        stmt = stmt.where(FileLink.target_id.in_(target_ids))
    result = defaultdict(list)
    rows = db.scalars(stmt.order_by(TripFile.created_at, TripFile.id)).unique()
    for row, links, _ in readable_files(db, rows, user_id):
        for link in links:
            if link.kind == kind and (target_ids is None or link.target_id in target_ids):
                result[link.target_id].append(
                    {"id": row.id, "filename": row.filename, "mime": row.mime}
                )
    return result


# Editors can add a new link only if they own the file and can read it.
def bind_files(db, trip_id, kind, target_id, ids, user_id):
    if len(ids) != len(set(ids)):
        fail(422, "INVALID_FILE_IDS", "附件不可重複。")
    existing = set(
        db.scalars(
            select(FileLink.file_id)
            .join(TripFile, TripFile.id == FileLink.file_id)
            .where(
                TripFile.trip_id == trip_id, FileLink.kind == kind, FileLink.target_id == target_id
            )
        )
    )
    for file_id in ids:
        row = db.get(TripFile, file_id)
        if not row or row.trip_id != trip_id or row.removed_at:
            fail(422, "INVALID_FILE_IDS", "附件不存在、已移除或不屬於這趟旅程。")
        if file_id not in existing:
            if row.owner_id != user_id or not allowed(db, row, user_id):
                fail(403, "FILE_LINK_DENIED", "只能關聯自己的可讀附件。")
            if kind == "comment" and (
                not row.mime.startswith("image/")
                or row.private
                or any(
                    link.kind not in {"comment", "trip", "draft"} for link in links_for(db, row.id)
                )
            ):
                fail(422, "INVALID_COMMENT_IMAGE", "留言僅能使用旅程共用圖片。")
            if kind == "comment":
                # Drop the draft link when the comment publishes the image.
                db.execute(
                    delete(FileLink).where(FileLink.file_id == row.id, FileLink.kind == "draft")
                )
            db.add(FileLink(file_id=file_id, kind=kind, target_id=target_id))
    # Keep other uploaders' links even if the editor left those files out of the request.
    for file_id in existing - set(ids):
        row = db.get(TripFile, file_id)
        if row.owner_id == user_id:
            db.execute(
                delete(FileLink).where(
                    FileLink.file_id == file_id,
                    FileLink.kind == kind,
                    FileLink.target_id == target_id,
                )
            )

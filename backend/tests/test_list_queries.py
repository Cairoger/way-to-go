"""Catch per-row SQL reads without relying on timing or machine speed."""

from datetime import date

from sqlalchemy import event, insert
from test_decisions import ballot, create_poll

from app.core import get_engine, make_session
from app.file_models import FileLink, FilePermission, TripFile
from app.models import Membership, Trip, uid, utcnow
from app.planning_models import Candidate, EntityRevision, Place, TripDay
from app.preparation_models import Task, TaskAssignee, TaskOccurrence


def read_list(client, path, limit):
    statements = []

    def record(connection, cursor, statement, parameters, context, many):
        statements.append(statement)

    engine = get_engine()
    event.listen(engine, "before_cursor_execute", record)
    try:
        response = client.get(path)
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert response.status_code == 200, response.text
    assert len(statements) <= limit, (path, len(statements))
    return response.json()


def test_trip_cards_and_history_are_bounded(owner, guest, trip):
    path = "/api/v1/trips"
    root = path + "/" + trip["id"]
    actor = trip["owner_id"]
    with make_session() as db:
        for n in range(12):
            other = Trip(id=uid(), owner_id=actor, title=f"旅程 {n}")
            db.add(other)
            db.flush()
            db.add(Membership(trip_id=other.id, user_id=actor, role="owner"))
            db.add(TripDay(trip_id=other.id, day_number=1))
            place = Place(
                id=uid(),
                trip_id=trip["id"],
                created_by=actor,
                editable_by=actor,
                name=f"景點 {n}",
                version=2,
                cost="120.50",
            )
            db.add(place)
            db.flush()
            db.add(
                Candidate(
                    trip_id=trip["id"], place_id=place.id, removed_at=utcnow() if n % 2 else None
                )
            )
            db.add(
                EntityRevision(
                    trip_id=trip["id"],
                    actor_id=actor,
                    resource_id=place.id,
                    kind="place",
                    version=1,
                    snapshot={"name": f"原名 {n}"},
                )
            )
        db.commit()

    cards = read_list(owner, path, 3)
    assert len(cards) == 13
    assert all(card["created_by"] == actor and card["day_count"] == 1 for card in cards)
    [shared] = read_list(guest, path, 3)
    assert shared["member_count"] == 2 and shared["place_count"] == 6
    assert shared == owner.get(root).json()
    assert all(p["cost"] == 120.5 for p in read_list(owner, root + "/places", 5))
    history = read_list(guest, root + "/planner-history", 4)
    assert {row["title"] for row in history} == {f"原名 {n}" for n in range(12)}
    assert all(row["current_version"] == 2 and not row["editable"] for row in history)


def test_batched_files_still_check_every_link_and_grant(owner, guest, trip):
    root = "/api/v1/trips/" + trip["id"]
    actor = trip["owner_id"]
    reader = guest.get("/api/v1/auth/me").json()["id"]
    expected = set()
    with make_session() as db:
        for n in range(12):
            task = Task(
                id=uid(),
                trip_id=trip["id"],
                created_by=actor,
                title=f"清單 {n}",
                priority="normal",
                description="",
                scope="personal" if n % 3 == 0 else "shared",
            )
            file = TripFile(
                id=uid(),
                trip_id=trip["id"],
                owner_id=actor,
                private=True,
                filename=f"{n}.pdf",
                size=1,
                data=b"x",
                mime="application/pdf",
            )
            db.add_all([task, file])
            db.flush()
            db.add(TaskAssignee(task_id=task.id, user_id=actor, state="doing"))
            db.add(
                TaskOccurrence(task_id=task.id, period=1, due_date=date(2026, 5, 1), progress=[])
            )
            db.add(FileLink(file_id=file.id, kind="trip", target_id=trip["id"]))
            db.add(FileLink(file_id=file.id, kind="task", target_id=task.id))
            if n % 2:
                db.add(FilePermission(file_id=file.id, user_id=reader))
                if task.scope == "shared":
                    expected.add(file.id)
        db.commit()

    # Filtering for the public trip link must not bypass a personal task's privacy.
    files = read_list(guest, root + "/files?kind=trip", 8)
    assert {row["id"] for row in files} == expected
    assert all(not row["reader_ids"] and len(row["links"]) == 2 for row in files)
    assert len(read_list(owner, root + "/files", 7)) == 12
    tasks = read_list(guest, root + "/tasks", 10)
    assert len(tasks) == 8
    assert all(t["state"] == "doing" and len(t["completed_periods"]) == 1 for t in tasks)
    assert {f for t in tasks for f in t["attachment_ids"]} == expected


def test_task_batches_include_last_partial_batch(owner, trip):
    ids = [uid() for _ in range(501)]
    with make_session() as db:
        db.execute(
            insert(Task),
            [
                {
                    "id": task_id,
                    "trip_id": trip["id"],
                    "title": task_id,
                    "description": "",
                    "created_by": trip["owner_id"],
                    "priority": "normal",
                    "scope": "shared",
                }
                for task_id in ids
            ],
        )
        db.execute(
            insert(TaskAssignee),
            [{"task_id": task_id, "user_id": trip["owner_id"], "state": "done"} for task_id in ids],
        )
        db.commit()

    rows = read_list(owner, f"/api/v1/trips/{trip['id']}/tasks", 10)
    assert len(rows) == len(ids)
    assert {row["id"] for row in rows if row["state"] == "done"} == set(ids)


def test_poll_lists_batch_mixed_visibility_without_sharing_open_ballots(owner, guest, trip):
    path = f"/api/v1/trips/{trip['id']}/polls"
    closed_ids = set()
    for n in range(6):
        poll = create_poll(owner, trip, title=f"第 {n} 個投票")
        assert ballot(owner, poll, 0).is_success
        assert ballot(guest, poll, 1).is_success
        if n % 2:
            closed_ids.add(poll["id"])
            assert owner.post(
                f"/api/v1/polls/{poll['id']}/close", json={"version": poll["version"]}
            ).is_success
    polls = read_list(guest, path, 8)
    assert len(polls) == 6
    for poll in polls:
        [round_] = poll["rounds"]
        assert round_["my_choices"] == [round_["options"][1]["id"]]
        if poll["id"] in closed_ids:
            assert len(round_["results"]["ballots"]) == 2
        else:
            assert "results" not in round_

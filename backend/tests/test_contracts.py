# Check required API routes, database columns and links between tables.

import pytest
from sqlalchemy import inspect

from app.core import get_engine


def test_v1_operations_are_available_to_clients(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    required = {
        "/auth/google": {"post"},
        "/auth/guest": {"post"},
        "/auth/me": {"get"},
        "/auth/logout": {"post"},
        "/trips": {"get", "post"},
        "/trips/{trip_id}": {"get", "patch", "delete"},
        "/trips/{trip_id}/restore": {"post"},
        "/trips/{trip_id}/archive": {"post"},
        "/trips/{trip_id}/invitations": {"post"},
        "/invitations/accept": {"post"},
        "/trips/{trip_id}/members": {"get"},
        "/trips/{trip_id}/members/{member_id}": {"delete"},
        "/trips/{trip_id}/days": {"get", "post"},
        "/trips/{trip_id}/places": {"get", "post"},
        "/trips/{trip_id}/candidates": {"post"},
        "/trips/{trip_id}/candidates/{candidate_id}": {"delete"},
        "/days/{day_id}/items": {"post"},
        "/itinerary-items/{item_id}": {"patch"},
        "/itinerary-items/{item_id}/move": {"post"},
        "/edit-leases": {"post"},
        "/edit-leases/{lease_id}/renew": {"post"},
        "/edit-leases/{lease_id}": {"delete"},
        "/trips/{trip_id}/polls": {"get", "post"},
        "/polls/{poll_id}/ballot": {"put"},
        "/polls/{poll_id}/remind": {"post"},
        "/polls/{poll_id}/close": {"post"},
        "/polls/{poll_id}/reopen": {"post"},
        "/polls/{poll_id}/adopt": {"post"},
        "/trips/{trip_id}/comments": {"get", "post"},
        "/trips/{trip_id}/tasks": {"get", "post"},
        "/trips/{trip_id}/expenses": {"post"},
        "/trips/{trip_id}/settlements": {"post"},
        "/trips/{trip_id}/bookings": {"get", "post"},
        "/trips/{trip_id}/files": {"get", "post"},
        "/notifications": {"get"},
        "/notifications/managed-polls": {"get"},
    }
    # Allow new operations as long as every required method is still available.
    for path, methods in required.items():
        actual = paths.get("/api/v1" + path, {})
        assert methods <= actual.keys(), (path, methods - actual.keys())


def test_storage_supports_the_required_fields():
    db = inspect(get_engine())
    required = {
        "users": "id account_type nickname email",
        "auth_identities": "user_id provider provider_subject",
        "sessions": "user_id token_hash expires_at revoked_at",
        "trips": "id owner_id title start_date end_date currency status",
        "trip_members": "trip_id user_id role joined_at left_at",
        "invitations": "trip_id token_hash expires_at revoked_at",
        "trip_days": "trip_id day_number title timezone",
        "places": "trip_id created_by editable_by name address latitude longitude",
        "trip_candidates": "trip_id place_id status removed_at",
        "itinerary_items": "day_id place_id item_type created_by editable_by position version",
        "edit_leases": "resource_id user_id expires_at",
        "polls": "trip_id created_by editable_by",
        "poll_rounds": "poll_id number kind mode deadline closed_at",
        "poll_options": "round_id option_text created_by",
        "ballots": "round_id user_id submitted_at",
        "ballot_choices": "ballot_id option_id value rank",
        "comments": "trip_id author_id parent_id content",
        "audit_logs": "trip_id actor_id entity_type entity_id action changes",
        "availability_entries": "trip_id user_id start_date end_date status",
        "tasks": "trip_id scope created_by",
        "task_assignees": "task_id user_id state",
        "budgets": "trip_id target amount_minor",
        "expenses": "trip_id amount_minor",
        "expense_payers": "expense_id user_id amount_minor",
        "expense_splits": "expense_id user_id amount_minor",
        "settlements": "trip_id from_user_id to_user_id amount_minor",
        "exchange_rate_snapshots": "source_currency base_currency rate rate_date",
        "bookings": "trip_id kind segments stay item_id",
        "files": "trip_id owner_id data",
        "file_permissions": "file_id user_id",
        "file_links": "file_id kind target_id",
        "notifications": "user_id trip_id",
        "notification_preferences": "user_id mentions poll_reminders push",
        "poll_reminders": "user_id round_id sent_at read_at",
        "push_subscriptions": "session_id endpoint",
        "entity_revisions": "trip_id resource_id version snapshot",
    }
    tables = set(db.get_table_names())
    assert required.keys() <= tables
    for table, fields in required.items():
        columns = {column["name"] for column in db.get_columns(table)}
        missing = set(fields.split()) - columns
        assert not missing, (table, missing)


def test_planning_and_voting_references():
    db = inspect(get_engine())
    required = {
        "trip_members": {"user_id": "users", "trip_id": "trips"},
        "trip_days": {"trip_id": "trips"},
        "places": {"trip_id": "trips"},
        "itinerary_items": {"day_id": "trip_days", "place_id": "places"},
        "polls": {"trip_id": "trips", "created_by": "users", "editable_by": "users"},
        "poll_rounds": {"poll_id": "polls"},
        "poll_options": {"round_id": "poll_rounds", "created_by": "users"},
        "ballots": {"round_id": "poll_rounds", "user_id": "users"},
        "ballot_choices": {"ballot_id": "ballots", "option_id": "poll_options"},
        "tasks": {"trip_id": "trips", "created_by": "users"},
        "task_assignees": {"task_id": "tasks", "user_id": "users"},
        "bookings": {"trip_id": "trips", "created_by": "users", "item_id": "itinerary_items"},
        "poll_reminders": {"user_id": "users", "round_id": "poll_rounds"},
    }
    for table, links in required.items():
        actual = {
            key["constrained_columns"][0]: key["referred_table"]
            for key in db.get_foreign_keys(table)
            if len(key["constrained_columns"]) == 1 and key["referred_columns"] == ["id"]
        }
        assert links.items() <= actual.items(), (table, links.items() - actual.items())


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        pytest.param("poll_rounds", {"poll_id", "number"}, id="DB-POLL-ROUNDS"),
        pytest.param("poll_options", {"round_id", "option_text"}, id="DB-POLL-OPTIONS"),
        pytest.param("task_assignees", {"task_id", "user_id"}, id="DB-TASK-LISTS"),
    ],
)
def test_one_record_per_business_key(table, columns):
    db = inspect(get_engine())
    keys = db.get_unique_constraints(table)
    keys += [index for index in db.get_indexes(table) if index["unique"]]
    assert any(set(key["column_names"]) == columns for key in keys), (table, columns)
    nullable = {c["name"] for c in db.get_columns(table) if c["nullable"]}
    assert not columns.intersection(nullable)


def test_rejected_requests_are_traceable(client, guest, trip):
    path = "/api/v1/trips/" + trip["id"]
    errors = [
        (client.get(path), 401),
        (guest.patch(path, json={"version": 1, "title": "無權修改"}), 403),
        (guest.post(path + "/days", json={"timezone": "Unknown/Invalid"}), 422),
    ]
    ids = set()
    for response, status in errors:
        assert response.status_code == status
        error = response.json()
        for key in ("code", "message", "request_id"):
            assert isinstance(error[key], str) and error[key].strip()
        assert response.headers["X-Request-ID"] == error["request_id"]
        ids.add(error["request_id"])
    assert len(ids) == len(errors)

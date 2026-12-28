"""Itinerary subscribers may read changes only after the transaction commits."""

from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.core import make_session
from app.planning_models import ItineraryItem
from app.realtime import hub


def test_activity_not_published_before_commit(owner, guest, trip, monkeypatch):
    days = f"/api/v1/trips/{trip['id']}/days"
    [day] = guest.get(days).json()
    path = f"/api/v1/days/{day['id']}/items"
    messages = []

    async def observe(trip_id, event):
        # A subscriber starts a new transaction as soon as the event arrives.
        with make_session() as reader:
            row = reader.get(ItineraryItem, event["resource_id"])
            messages.append(
                (trip_id, event["type"], event["resource_id"], row.title if row else None)
            )

    monkeypatch.setattr(hub, "publish", observe)

    def refuse_commit(_session):
        raise RuntimeError("forced commit failure")

    with monkeypatch.context() as failure:
        failure.setattr(Session, "commit", refuse_commit)
        with pytest.raises(RuntimeError, match="forced commit failure"):
            owner.post(path, json={"title": "取消的班次"})

    assert messages == []
    assert guest.get(days).json()[0]["items"] == []
    result = owner.post(path, json={"title": "集合班次"})
    assert result.status_code == 201
    entity = result.json()["id"]
    assert messages == [(trip["id"], "item.created", entity, "集合班次")]
    [saved] = guest.get(days).json()[0]["items"]
    assert saved["id"] == entity
    for key in (trip["id"], trip["owner_id"], day["id"], entity):
        assert str(UUID(key)) == key

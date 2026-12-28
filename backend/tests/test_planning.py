# Check that itinerary changes respect edit locks and preserve references to places.

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app import planning
from app.core import make_session
from app.models import utcnow
from app.planning_models import EditLease

API = "/api/v1"


def checked(response):
    assert response.is_success, response.text
    return response.json()


def lease(browser, resource, kind):
    result = checked(
        browser.post(
            API + "/edit-leases", json={"resource_type": kind, "resource_id": resource["id"]}
        )
    )
    return {"lease_id": result["id"], "version": resource["version"]}


def test_place_retained_after_candidate_removal(owner, guest, trip):
    base = f"{API}/trips/{trip['id']}"
    place = checked(
        guest.post(
            base + "/places",
            json={"name": "赤崁樓", "status": "must", "latitude": 22.998, "longitude": 120.20},
        )
    )
    day = checked(owner.get(base + "/days"))[0]
    item = checked(
        owner.post(
            f"{API}/days/{day['id']}/items",
            json={"title": "古蹟散步", "item_type": "place", "place_id": place["id"]},
        )
    )
    denied = owner.post(
        API + "/edit-leases", json={"resource_type": "place", "resource_id": place["id"]}
    )
    assert denied.status_code == 403
    checked(
        guest.request(
            "DELETE",
            base + "/candidates/" + place["candidate_id"],
            json=lease(guest, place, "place"),
        )
    )
    assert checked(owner.get(base + "/places"))[0]["candidate"] is False
    saved = checked(owner.get(base + "/days"))[0]["items"][0]
    assert (saved["place_id"], saved["id"]) == (place["id"], item["id"])
    assert (
        checked(owner.get(f"{API}/places/{place['id']}/history"))[0]["action"]
        == "candidate.removed"
    )


@pytest.mark.parametrize("removed_by", ["self", "owner"])
def test_departure_preserves_authorship_and_releases_edit_rights(owner, guest, trip, removed_by):
    base = f"{API}/trips/{trip['id']}"
    owner_id = checked(owner.get(API + "/auth/me"))["id"]
    creator = checked(guest.get(API + "/auth/me"))["id"]
    day = checked(owner.get(base + "/days"))[0]
    item = checked(guest.post(f"{API}/days/{day['id']}/items", json={"title": "散步"}))
    path = f"{API}/itinerary-items/{item['id']}"
    draft = {**lease(guest, item, "item"), "title": "未授權草稿"}
    assert owner.patch(path, json=draft).status_code == 403
    actor = guest if removed_by == "self" else owner
    assert actor.delete(f"{base}/members/{creator}").status_code == 204
    assert guest.get(base + "/days").status_code == 403
    assert guest.patch(path, json=draft).status_code == 403

    [saved] = checked(owner.get(base + "/days"))[0]["items"]
    assert (saved["id"], saved["title"]) == (item["id"], "散步")
    assert (saved["created_by"], saved["editable_by"]) == (creator, owner_id)
    assert saved["version"] > item["version"]
    inherited = lease(owner, saved, "item")
    checked(owner.patch(path, json={**inherited, "title": "散步集合"}))
    [edited] = checked(owner.get(base + "/days"))[0]["items"]
    assert (edited["title"], edited["created_by"]) == ("散步集合", creator)


def test_move_overlap_and_passive_order(owner, guest, trip):
    base = f"{API}/trips/{trip['id']}"
    first = checked(owner.get(base + "/days"))[0]
    second = checked(guest.post(base + "/days", json={"timezone": "Asia/Tokyo"}))
    start = f"{API}/days/{first['id']}/items"
    left = checked(owner.post(start, json={"title": "咖啡", "start_time": "09:00", "duration": 60}))
    right = checked(
        guest.post(start, json={"title": "散步", "start_time": "09:30", "end_time": "10:15"})
    )
    saved = checked(owner.get(base + "/days"))[0]["items"]
    assert [i["id"] for i in saved] == [left["id"], right["id"]]
    assert all(i["overlap"] for i in saved)
    other = lease(owner, left, "item")
    assert (
        guest.patch(
            f"{API}/itinerary-items/{left['id']}", json={**other, "title": "覆蓋"}
        ).status_code
        == 403
    )
    edits = lease(guest, right, "item")
    move = {"day_id": first["id"], "position": 0, **edits}
    assert owner.post(f"{API}/itinerary-items/{right['id']}/move", json=move).status_code == 403
    moved = checked(guest.post(f"{API}/itinerary-items/{right['id']}/move", json=move))
    items = checked(owner.get(base + "/days"))[0]["items"]
    assert [i["id"] for i in items] == [right["id"], left["id"]]
    # Moving one item changes its neighbor's position but leaves its version unchanged.
    assert items[1]["version"] == left["version"]
    assert (items[1]["title"], items[1]["start_time"], items[1]["duration"]) == (
        "咖啡",
        "09:00",
        60,
    )
    checked(
        guest.post(
            f"{API}/itinerary-items/{right['id']}/move",
            json={
                **lease(guest, moved, "item"),
                "position": 0,
                "day_id": second["id"],
            },
        )
    )
    days = checked(owner.get(base + "/days"))
    assert [d["items"][0]["position"] for d in days] == [0, 0]
    assert all(not d["items"][0]["overlap"] for d in days)
    assert days[0]["date"] is None


def test_lease_contention_renewal_timeout_and_stale_version(owner, trip):
    base = f"{API}/trips/{trip['id']}"
    place = checked(owner.post(base + "/places", json={"name": "車站"}))
    token = lease(owner, place, "place")
    busy = owner.post(
        API + "/edit-leases", json={"resource_type": "place", "resource_id": place["id"]}
    )
    assert busy.status_code == 423
    assert busy.json()["code"] == "already_editing"
    assert checked(owner.get(API + "/auth/me"))["nickname"] in busy.json()["message"]
    checked(owner.post(f"{API}/edit-leases/{token['lease_id']}/renew"))
    with make_session() as db:
        db.get(EditLease, token["lease_id"]).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    # An expired lock blocks the first save even though the draft version still matches.
    expired = owner.patch(f"{API}/places/{place['id']}", json={"name": "舊草稿", **token})
    assert expired.status_code == 423
    next_token = lease(owner, place, "place")
    updated = checked(
        owner.patch(f"{API}/places/{place['id']}", json={"name": "新名稱", **next_token})
    )
    stale = owner.patch(f"{API}/places/{place['id']}", json={"name": "舊草稿", **token})
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_version"
    assert checked(owner.get(base + "/places"))[0]["name"] == updated["name"]


def test_lease_renewal_restarts_the_90_second_window(owner, trip, monkeypatch):
    now = utcnow()
    monkeypatch.setattr(planning, "utcnow", lambda: now)
    place = checked(owner.post(f"{API}/trips/{trip['id']}/places", json={"name": "碼頭"}))
    request = {"resource_type": "place", "resource_id": place["id"]}
    lock = checked(owner.post(API + "/edit-leases", json=request))
    assert datetime.fromisoformat(lock["expires_at"]) == now + timedelta(seconds=90)
    renewal = f"{API}/edit-leases/{lock['id']}/renew"
    now += timedelta(seconds=89)
    renewed = checked(owner.post(renewal))
    assert datetime.fromisoformat(renewed["expires_at"]) == now + timedelta(seconds=90)
    now += timedelta(seconds=89)
    assert owner.post(API + "/edit-leases", json=request).status_code == 423
    now += timedelta(seconds=1)
    assert owner.post(renewal).status_code == 423
    assert checked(owner.post(API + "/edit-leases", json=request))["id"] != lock["id"]


def test_manual_place_is_reusable_and_its_details_survive_status_changes(guest, trip):
    base = f"{API}/trips/{trip['id']}"
    fields = {
        "name": "博物館",
        "address": "測試路 3 號",
        "latitude": 23.0,
        "longitude": 120.2,
        "country": "台灣",
        "city": "台南",
        "category": "place",
        "tags": ["室內"],
        "duration": 45,
        "opening_hours": "10:00–17:00",
        "website": "https://example.invalid/",
        "photo_url": "https://example.invalid/photo.jpg",
        "notes": "先預約",
    }
    places = base + "/places"
    place = checked(guest.post(places, json={**fields, "cost": "120.50", "status": "want"}))
    author = checked(guest.get(API + "/auth/me"))["id"]
    for status in ("must", "maybe", "skip"):
        checked(
            guest.patch(
                f"{API}/places/{place['id']}",
                json={
                    **lease(guest, place, "place"),
                    "status": status,
                },
            )
        )
        [place] = checked(guest.get(places))
        assert place["created_by"] == author and place["status"] == status
        assert all(place[key] == value for key, value in fields.items())
        assert Decimal(place["cost"]) == Decimal("120.50")
    checked(guest.post(base + "/days", json={}))
    for day in checked(guest.get(base + "/days")):
        checked(
            guest.post(
                f"{API}/days/{day['id']}/items",
                json={
                    "title": fields["name"],
                    "item_type": "place",
                    "place_id": place["id"],
                },
            )
        )
    days = checked(guest.get(base + "/days"))
    assert [d["items"][0]["place_id"] for d in days] == [place["id"], place["id"]]


def test_search_outage_preserves_saved_content(monkeypatch, owner, trip):
    base = f"{API}/trips/{trip['id']}"
    place = checked(owner.post(base + "/places", json={"name": "已儲存的地點"}))
    day = checked(owner.get(base + "/days"))[0]
    item = checked(
        owner.post(
            f"{API}/days/{day['id']}/items",
            json={"title": "行程", "item_type": "place", "place_id": place["id"]},
        )
    )
    monkeypatch.setenv("WIKI_API_URL", "")
    response = owner.get(base + "/place-search", params={"q": "台南美術館"})
    assert response.status_code == 503
    assert checked(owner.get(base + "/places"))[0]["name"] == "已儲存的地點"
    [saved] = checked(owner.get(base + "/days"))[0]["items"]
    assert (saved["id"], saved["place_id"]) == (item["id"], place["id"])

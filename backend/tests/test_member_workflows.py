# Check contracts across the trip, invitations, itinerary, decisions and expense ledger.
import base64
import io

import qrcode
import qrcode.image.svg


def test_invitation_qr_encodes_the_active_link(invitation):
    url = invitation["url"]
    assert url == "http://testserver/?invite=" + invitation["code"]
    reference = io.BytesIO()
    qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage).save(reference)
    prefix, encoded = invitation["qr_data_url"].split(",", 1)
    assert prefix == "data:image/svg+xml;base64"
    assert base64.b64decode(encoded, validate=True) == reference.getvalue()


def test_schedule_before_dates_and_reject_conflicting_clocks(owner, guest, trip):
    path = f"/api/v1/trips/{trip['id']}"
    day = guest.get(path + "/days").json()[0]
    assert not trip["start_date"] and not day["date"]
    add = f"/api/v1/days/{day['id']}/items"
    for invalid in (
        {"item_type": "unknown"},
        {"end_time": "10:00"},
        {"duration": 30},
        {"start_time": "10:00", "end_time": "10:00"},
        {"start_time": "10:00", "end_time": "10:30", "duration": 30},
    ):
        assert guest.post(add, json={"title": "錯誤輸入", **invalid}).status_code == 422
    types = ["flight", "transit", "food", "stay", "custom", "place"]
    for kind in types:
        activity = {"title": kind, "item_type": kind}
        if kind == "flight":
            activity["start_time"] = "12:30"
        response = guest.post(add, json=activity)
        assert response.status_code == 201, response.text
    items = owner.get(path + "/days").json()[0]["items"]
    assert [i["item_type"] for i in items] == types
    assert items[0]["start_time"] == "12:30"
    assert all(not i["end_time"] and not i["duration"] for i in items)
    assert all(not i["start_time"] for i in items[1:])


def test_date_recommendations_and_ballots_are_independent(owner, guest, trip):
    base = f"/api/v1/trips/{trip['id']}"
    path = base + "/availability"
    mark = {"start_date": "2027-02-01", "status": "yes"}
    assert guest.post(path, json=mark).status_code == 201
    assert owner.get(base + "/polls").json() == []
    before = owner.get(path).json()["recommendations"]
    assert before[0]["start_date"] == mark["start_date"] and before[0]["yes"] == 1
    data = {
        "title": "出發日期",
        "kind": "date",
        "mode": "single",
        "options": [{"text": mark["start_date"]}, {"text": "2027-02-02"}],
    }
    created = owner.post(base + "/polls", json=data)
    assert created.status_code == 201, created.text
    poll = created.json()
    ballot = {
        "version": poll["version"],
        "ballot_version": 0,
        "option_ids": [poll["rounds"][0]["options"][1]["id"]],
    }
    assert guest.put(f"/api/v1/polls/{poll['id']}/ballot", json=ballot).status_code == 200
    assert owner.get(path).json()["recommendations"] == before
    assert owner.get(base).json()["start_date"] is None


def test_multiple_payers_can_be_excluded_from_an_equal_split(owner, guest, trip):
    base = f"/api/v1/trips/{trip['id']}"
    a, b = (who.get("/api/v1/auth/me").json()["id"] for who in (owner, guest))
    payment = {
        "title": "同行代墊",
        "incurred_on": "2027-02-01",
        "category": "餐飲",
        "kind": "actual",
        "currency": "TWD",
        "amount": "100",
        "payers": {a: "60", b: "40"},
        "split_mode": "equal",
        "splits": {b: "1"},
    }
    created = owner.post(base + "/expenses", json=payment)
    assert created.status_code == 201, created.text
    state = guest.get(base + "/finance").json()
    assert state["balances"] == {a: "60.00", b: "-60.00"}
    assert state["expenses"][0]["splits"].keys() == {b}
    payment["splits"] = {a: "1", b: "2"}
    result = guest.post(base + "/expenses", json=payment)
    assert result.status_code == 201, result.text
    second = owner.get(base + "/finance").json()
    assert second["balances"] == {a: "70.00", b: "-70.00"}
    entry = next(e for e in second["expenses"] if e["id"] == result.json()["id"])
    assert {k: v["amount"] for k, v in entry["splits"].items()} == {a: "50.00", b: "50.00"}

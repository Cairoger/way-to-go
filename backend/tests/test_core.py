# Check how sign-in, invitations and changes to a trip affect access across sessions.

import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta
from threading import Barrier
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app import auth, trips
from app.core import COOKIE, digest, make_session
from app.main import app
from app.models import Invitation, LoginSession, OAuthAttempt, utcnow
from app.realtime import hub


def test_guest_invite_lifecycle(owner, guest, client, trip, invitation):
    members = f"/api/v1/trips/{trip['id']}/members"
    joined = owner.get(members).json()
    assert len(joined) == 2
    visitor = guest.get("/api/v1/auth/me").json()["id"]
    assert [m["id"] for m in joined if m["role"] == "member"] == [visitor]
    forbidden = guest.post("/api/v1/trips", json={"title": "新旅程"})
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "GOOGLE_REQUIRED"
    assert "Google" in forbidden.json()["message"]
    assert client.get(members).status_code == 401
    assert (
        guest.post("/api/v1/invitations/accept", json={"code": invitation["code"]}).status_code
        == 200
    )
    assert owner.get(members).json() == joined
    invite_url = f"/api/v1/trips/{trip['id']}/invitations"
    assert owner.delete(invite_url + "/" + invitation["id"]).status_code == 204
    body = {"code": invitation["code"], "nickname": "晚到"}
    assert client.post("/api/v1/auth/guest", json=body).status_code == 403
    replacement = owner.post(invite_url, json={}).json()
    with make_session() as db:
        db.get(Invitation, replacement["id"]).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    assert (
        client.post("/api/v1/auth/guest", json=body | {"code": replacement["code"]}).status_code
        == 403
    )
    assert guest.get(members).status_code == 200
    assert owner.get(members).json() == joined


def test_invitation_expires_at_seven_days_without_revoking_membership(
    owner, guest, client, trip, monkeypatch
):
    now = issued = utcnow()
    monkeypatch.setattr(trips, "utcnow", lambda: now)
    path = f"/api/v1/trips/{trip['id']}"
    invitation = owner.post(path + "/invitations", json={}).json()
    boundary = issued + timedelta(days=7)
    assert datetime.fromisoformat(invitation["expires_at"]) == boundary
    assert invitation["url"].endswith("?invite=" + invitation["code"])
    now = boundary - timedelta(seconds=1)
    body = {"code": invitation["code"]}
    assert guest.post("/api/v1/invitations/accept", json=body).status_code == 200
    now = boundary
    denied = client.post("/api/v1/auth/guest", json={**body, "nickname": "遲到的訪客"})
    assert denied.status_code == 403
    assert guest.get(path).status_code == 200
    assert len(owner.get(path + "/members").json()) == 2


def test_title_only_trip_can_be_planned_before_dates_and_edited_after_completion(owner, trip):
    path = "/api/v1/trips/" + trip["id"]
    assert trip["start_date"] is None and trip["end_date"] is None
    assert trip["created_by"] == trip["owner_id"] and trip["created_at"]
    assert trip["status"] == "planning"
    fields = {
        "destinations": ["台南", "京都"],
        "cover": "https://example.invalid/cover.jpg",
        "description": "慢遊",
        "currency": "JPY",
        "start_date": "2027-04-02",
        "end_date": "2027-04-03",
    }
    active = trip
    for state in ("confirmed", "traveling", "completed"):
        payload = {"status": state, "version": active["version"]}
        if state == "confirmed":
            payload.update(fields)
        saved = owner.patch(path, json=payload)
        assert saved.status_code == 200, saved.text
        active = owner.get(path).json()
        assert active["status"] == state
        assert all(active[key] == value for key, value in fields.items())
    assert [d["date"] for d in owner.get(path + "/days").json()] == ["2027-04-02", "2027-04-03"]
    edited = owner.patch(path, json={"version": active["version"], "day_count": 3})
    assert edited.status_code == 200 and owner.get(path).json()["day_count"] == 3


def test_overlapping_trip_retries_return_the_same_trip(owner):
    # Start both requests together to check that one draft can only create one trip.
    ready = Barrier(2)
    path = "/api/v1/trips"

    def create():
        ready.wait(timeout=5)
        return owner.post(path, json={"title": "同一個草稿"}, headers={"Idempotency-Key": "once"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(create) for _ in range(2)]
        responses = [attempt.result() for attempt in attempts]
    assert [response.status_code for response in responses] == [201, 201]
    saved = owner.get(path).json()
    assert len(saved) == 1
    assert all(response.json()["id"] == saved[0]["id"] for response in responses)


def test_trip_versions_archives_and_idempotency(owner, guest, trip):
    endpoint = "/api/v1/trips"
    body = {"title": "週末旅程"}
    key = {"Idempotency-Key": "create-once"}
    created = owner.post(endpoint, json=body, headers=key)
    assert owner.post(endpoint, json=body, headers=key).json()["id"] == created.json()["id"]
    assert owner.post(endpoint, json={"title": "不同旅程"}, headers=key).status_code == 409
    path = endpoint + "/" + trip["id"]
    version = trip["version"]
    assert guest.patch(path, json={"version": version, "title": "擅自更名"}).status_code == 403
    updated = owner.patch(path, json={"version": version, "status": "completed"}).json()
    assert owner.patch(path, json={"version": version, "title": "過期修改"}).status_code == 409
    archived = owner.post(path + "/archive", json={"version": updated["version"]}).json()
    assert archived["status"] == "completed" and archived["archived"]
    removed = owner.delete(path, params={"version": archived["version"]}).json()
    assert guest.get(path).status_code == 404
    assert owner.post(path + "/restore", json={"version": removed["version"]}).status_code == 200
    assert guest.get(path).json()["status"] == "completed"


@pytest.mark.parametrize(("offset", "restorable"), [(-1, True), (0, False), (1, False)])
def test_trip_recovery_cutoff_matches_listing(owner, trip, monkeypatch, offset, restorable):
    from app import core, trips

    now = core.utcnow()
    # Check the list and restore action just before, at and just after the 30-day cutoff.
    deleted_at = now - timedelta(days=30)
    monkeypatch.setattr(trips, "utcnow", lambda: deleted_at)
    path = "/api/v1/trips/" + trip["id"]
    removed = owner.delete(path, params={"version": trip["version"]})
    assert removed.is_success
    monkeypatch.setattr(core, "utcnow", lambda: now + timedelta(microseconds=offset))
    listed = owner.get("/api/v1/trips").json()
    assert any(row["id"] == trip["id"] for row in listed) == restorable
    response = owner.post(path + "/restore", json={"version": removed.json()["version"]})
    assert response.status_code == (200 if restorable else 404)
    assert owner.get(path).status_code == (200 if restorable else 404)


def test_member_removal_transfers_poll_control_and_transfer_owner(owner, guest, trip):
    path = "/api/v1/trips/" + trip["id"]
    first_id = owner.get("/api/v1/auth/me").json()["id"]
    second_id = guest.get("/api/v1/auth/me").json()["id"]
    poll = owner.post(
        path + "/polls",
        json={
            "title": "哪一天出發",
            "kind": "date",
            "mode": "single",
            "options": [{"text": "2027-02-12"}, {"text": "2027-02-13"}],
        },
    ).json()

    def assert_owner(viewer, expected):
        members = viewer.get(path + "/members").json()
        assert [m["id"] for m in members if m["role"] == "owner"] == [expected]
        assert viewer.get(path).json()["owner_id"] == expected

    assert_owner(owner, first_id)
    assert owner.delete(path + "/members/" + first_id).status_code == 409
    assert (
        guest.post(path + "/transfer", json={"user_id": first_id, "version": 1}).status_code == 403
    )
    assert (
        owner.post(
            path + "/transfer", json={"user_id": second_id, "version": trip["version"]}
        ).status_code
        == 200
    )
    assert_owner(owner, second_id)
    assert guest.delete(path + "/members/" + first_id).status_code == 204
    assert_owner(guest, second_id)
    assert owner.get(path).status_code == 403
    assert owner.get(path + "/polls").status_code == 403
    inherited = guest.get(path + "/polls").json()[0]
    assert inherited["id"] == poll["id"]
    assert inherited["created_by"] == first_id and inherited["editable_by"] == second_id
    assert (
        guest.post(
            "/api/v1/polls/" + poll["id"] + "/close", json={"version": inherited["version"]}
        ).status_code
        == 200
    )


def test_server_session_revocation_and_expiry(owner, guest, client, trip):
    raw = guest.cookies.get(COOKIE)
    assert guest.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Cookie": COOKIE + "=" + raw}).status_code == 401
    with make_session() as db:
        login = db.scalar(
            select(LoginSession).where(LoginSession.token_hash == digest(owner.cookies.get(COOKIE)))
        )
        login.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert owner.get("/api/v1/trips/" + trip["id"]).status_code == 401


def test_google_oidc_cookie_rotation_and_state_binding(client, guest, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    previous = guest.cookies.get(COOKIE)
    guest_id = guest.get("/api/v1/auth/me").json()["id"]
    query = parse_qs(
        urlsplit(
            guest.post("/api/v1/auth/google", json={"return_to": "/?tab=trips"}).json()["url"]
        ).query
    )
    assert query["code_challenge_method"] == ["S256"]

    # Act as Google and check that the verifier matches the original login challenge.
    def fake_exchange(code, verifier, client_id, secret):
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        assert challenge == query["code_challenge"][0]
        assert (client_id, secret, code) == ("test-client", "test-secret", "mock-code")
        return {
            "sub": "mock-google-subject",
            "nonce": query["nonce"][0],
            "email_verified": True,
            "email": "traveler@example.test",
            "name": "Google 旅人",
        }

    monkeypatch.setattr(auth, "exchange_code", fake_exchange)
    args = {"state": query["state"][0], "code": "mock-code"}
    assert client.get(auth.OAUTH_PATH, params=args).status_code == 401
    success = guest.get(auth.OAUTH_PATH, params=args)
    assert (
        success.status_code == 303 and success.headers["location"] == "http://testserver/?tab=trips"
    )
    assert guest.cookies.get(COOKIE) != previous
    assert (
        client.get("/api/v1/auth/me", headers={"Cookie": COOKIE + "=" + previous}).status_code
        == 401
    )
    assert guest.get("/api/v1/auth/me").json()["id"] == guest_id
    assert guest.post("/api/v1/trips", json={"title": "升級後建立"}).status_code == 201
    assert guest.get(auth.OAUTH_PATH, params=args).status_code == 401
    query = parse_qs(urlsplit(client.post("/api/v1/auth/google", json={}).json()["url"]).query)
    monkeypatch.setattr(
        auth, "exchange_code", lambda *args: {"sub": "mock-google-subject", "nonce": "wrong"}
    )
    assert (
        client.get(
            auth.OAUTH_PATH, params={"code": "another-code", "state": query["state"][0]}
        ).status_code
        == 401
    )


@pytest.mark.parametrize(
    ("provider_error", "public_error"),
    [("access_denied", "access_denied"), ("temporarily_unavailable", "google_login_failed")],
)
def test_google_authorization_error_returns_to_trip_and_keeps_guest(
    client, guest, monkeypatch, provider_error, public_error
):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setattr(auth, "exchange_code", lambda *_: pytest.fail("Unexpected token exchange"))
    profile = guest.get("/api/v1/auth/me").json()
    session = guest.cookies.get(COOKIE)
    start = guest.post("/api/v1/auth/google", json={"return_to": "/?trip=123&action=create#main"})
    state = parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
    params = {"state": state, "error": provider_error}

    assert client.get(auth.OAUTH_PATH, params=params).status_code == 401
    assert guest.get(auth.OAUTH_PATH, params={"state": state}).status_code == 401
    response = guest.get(auth.OAUTH_PATH, params=params)

    assert response.status_code == 303
    assert response.headers["location"] == f"http://testserver/?trip=123&error={public_error}#main"
    assert "set-cookie" not in response.headers
    assert guest.cookies.get(COOKIE) == session
    assert guest.get("/api/v1/auth/me").json() == profile
    with make_session() as db:
        assert (
            db.scalar(select(OAuthAttempt.id).where(OAuthAttempt.state_hash == digest(state)))
            is None
        )


def test_late_browser_cancellation_leaves_newer_google_attempt_usable(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    states = []
    for target in ("/?view=archive", "/?view=examples"):
        start = client.post("/api/v1/auth/google", json={"return_to": target})
        states.append(parse_qs(urlsplit(start.json()["url"]).query)["state"][0])

    def cancel(state):
        return client.get(
            auth.OAUTH_PATH,
            params={"state": state, "error": "access_denied"},
            headers={"Accept": "text/html"},
        )

    stale = cancel(states[0])
    assert stale.status_code == 303
    assert stale.headers["location"] == "http://testserver/?error=google_login_failed"
    assert "set-cookie" not in stale.headers
    current = cancel(states[1])
    assert current.status_code == 303
    assert current.headers["location"] == "http://testserver/?view=examples&error=access_denied"
    assert client.get("/api/v1/auth/me").status_code == 401


def test_delayed_google_cancellation_response_preserves_new_login(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    first = client.post("/api/v1/auth/google", json={})
    first_state = parse_qs(urlsplit(first.json()["url"]).query)["state"][0]
    # Apply the first cancellation response only after the next login sets its cookie.
    with TestClient(app, follow_redirects=False) as in_flight:
        in_flight.cookies.update(client.cookies)
        cancelled = in_flight.get(
            auth.OAUTH_PATH, params={"state": first_state, "error": "access_denied"}
        )
    assert cancelled.status_code == 303
    second = client.post("/api/v1/auth/google", json={"return_to": "/?view=examples"})
    query = parse_qs(urlsplit(second.json()["url"]).query)
    client.cookies.extract_cookies(cancelled)

    monkeypatch.setattr(
        auth, "exchange_code", lambda *_: {"sub": "second-login", "nonce": query["nonce"][0]}
    )
    success = client.get(auth.OAUTH_PATH, params={"state": query["state"][0], "code": "mock-code"})
    assert success.status_code == 303
    assert success.headers["location"] == "http://testserver/?view=examples"
    assert client.get("/api/v1/auth/me").json()["account_type"] == "google"


def test_first_google_login_can_create_trip_and_invite(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    authorization = client.post("/api/v1/auth/google", json={})
    assert authorization.status_code == 200
    query = parse_qs(urlsplit(authorization.json()["url"]).query)
    monkeypatch.setattr(
        auth,
        "exchange_code",
        lambda *_: {"sub": "first-test-user", "name": "初次登入", "nonce": query["nonce"][0]},
    )
    callback = client.get(auth.OAUTH_PATH, params={"state": query["state"][0], "code": "local"})
    assert callback.status_code == 303
    profile = client.get("/api/v1/auth/me").json()
    assert (profile["account_type"], profile["nickname"]) == ("google", "初次登入")
    created = client.post("/api/v1/trips", json={"title": "首登驗收"})
    assert created.status_code == 201
    invitation = client.post(f"/api/v1/trips/{created.json()['id']}/invitations", json={})
    assert invitation.status_code == 201 and invitation.json()["code"]


def test_missing_oidc_settings_and_request_origin(client, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    response = client.post("/api/v1/auth/google")
    assert response.status_code == 503
    assert response.json()["code"] == "OIDC_NOT_CONFIGURED"
    assert response.headers["X-Request-ID"] == response.json()["request_id"]
    assert (
        client.post("/api/v1/auth/logout", headers={"Origin": "https://other.example"}).status_code
        == 403
    )


def test_private_demo_membership_and_seeded_itinerary(client, owner):
    from seed_demo import seed_demo

    owner_id = owner.get("/api/v1/auth/me").json()["id"]
    seeded = seed_demo(owner_id, 2)
    code = parse_qs(urlsplit(seeded["url"]).query)["invite"][0]
    path = "/api/v1/trips/" + seeded["trip_id"]
    assert client.get(path).status_code == 401
    assert client.post("/api/v1/auth/guest", json={"code": code, "nickname": "看展旅伴"}).is_success
    assert [len(day["items"]) for day in client.get(path + "/days").json()] == [2, 2]
    assert len(client.get(path + "/places").json()) == 4
    assert client.get(path + "/polls").json()[0]["rounds"][0]["closed"] is False
    assert client.get(path + "/comments").json()[0]["content"]


def test_five_connected_clients_receive_committed_edits_and_revocation(
    owner, guest, trip, invitation
):
    path = "/api/v1/trips/" + trip["id"]
    ws = "/ws/trips/" + trip["id"]
    tokens = [owner.cookies.get(COOKIE), guest.cookies.get(COOKIE)]
    for i in range(3):
        with TestClient(app, headers={"Origin": "http://testserver"}) as browser:
            assert browser.post(
                "/api/v1/auth/guest", json={"code": invitation["code"], "nickname": f"旅伴 {i}"}
            ).is_success
            tokens.append(browser.cookies.get(COOKIE))
    headers = [{"cookie": COOKIE + "=" + raw, "origin": "http://testserver"} for raw in tokens]
    with ExitStack() as stack:
        sockets = [stack.enter_context(owner.websocket_connect(ws, headers=h)) for h in headers]
        # Wait until each connection sees all five members before anyone posts a comment.
        for socket in sockets:
            presence = socket.receive_json()
            while presence["type"] == "presence" and len(presence["members"]) < 5:
                presence = socket.receive_json()
            assert presence["type"] == "presence" and len(presence["members"]) == 5
        with ThreadPoolExecutor(max_workers=5) as pool:
            submissions = list(
                pool.map(
                    lambda i: owner.post(
                        path + "/comments", headers=headers[i], json={"content": f"第 {i} 筆備忘"}
                    ),
                    range(5),
                )
            )
        assert all(r.status_code == 201 for r in submissions)
        # Compare IDs because concurrent comments can arrive in a different order on each socket.
        committed = {r.json()["id"] for r in submissions}
        for socket in sockets:
            received = [socket.receive_json() for _ in range(5)]
            assert all(m["type"] == "comment.created" for m in received)
            assert {m["id"] for m in received} == committed
        assert {comment["id"] for comment in owner.get(path + "/comments").json()} == committed
        last_id = owner.get("/api/v1/auth/me", headers=headers[-1]).json()["id"]
        assert owner.delete(path + "/members/" + last_id).is_success
        with pytest.raises(WebSocketDisconnect) as disconnected:
            sockets[-1].receive_json()
        assert disconnected.value.code == 4403
        assert owner.get(path, headers=headers[-1]).status_code == 403
    assert trip["id"] not in hub.connections

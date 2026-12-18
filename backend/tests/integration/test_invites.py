"""Beneficiary email invitations: link -> own password -> signed in as that beneficiary."""

import pytest

from app.core.config import get_settings
from tests.conftest import login


def _add(client, h, handle="lito", email="lito@example.com"):
    r = client.post("/api/beneficiaries", headers=h,
                    json={"handle": handle, "display_name": "Lito Reyes", "relationship": "Nephew", "email": email})
    assert r.status_code == 201, r.text
    return r.json()


def _token(link: str) -> str:
    return link.rsplit("/invite/", 1)[1]


def test_invite_flow_creates_a_beneficiary_login(client):
    owner = login(client, "owner")
    out = _add(client, owner)
    inv = out["invite"]
    assert inv["delivery"] == "not_configured" and "/invite/" in inv["link"]
    token = _token(inv["link"])

    info = client.get(f"/api/auth/invites/{token}").json()
    assert info["display_name"] == "Lito Reyes" and info["email"] == "lito@example.com"

    r = client.post(f"/api/auth/invites/{token}/accept", json={"password": "LitoPassword#1"})
    assert r.status_code == 201 and r.json()["role"] == "beneficiary"
    # the new account signs in normally and reaches the portal
    r = client.post("/api/auth/login", json={"email": "lito@example.com", "password": "LitoPassword#1"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["role"] == "beneficiary" and me["handle"] == "lito"
    # the owner's list shows the login
    rows = client.get("/api/beneficiaries", headers=owner).json()["beneficiaries"]
    lito = next(b for b in rows if b["handle"] == "lito")
    assert lito["has_login"] and lito["invite"] is None


def test_invite_link_is_single_use(client):
    token = _token(_add(client, login(client, "owner"))["invite"]["link"])
    assert client.post(f"/api/auth/invites/{token}/accept", json={"password": "LitoPassword#1"}).status_code == 201
    assert client.post(f"/api/auth/invites/{token}/accept", json={"password": "Another#Pass2"}).status_code == 404
    assert client.get(f"/api/auth/invites/{token}").status_code == 404


def test_resending_revokes_the_old_link(client):
    owner = login(client, "owner")
    out = _add(client, owner)
    old = _token(out["invite"]["link"])
    r = client.post(f"/api/beneficiaries/{out['id']}/invite", json={}, headers=owner)
    assert r.status_code == 200
    new = _token(r.json()["link"])
    assert client.get(f"/api/auth/invites/{old}").status_code == 404
    assert client.get(f"/api/auth/invites/{new}").status_code == 200


def test_bad_tokens_and_weak_passwords(client):
    assert client.get("/api/auth/invites/not-a-real-token").status_code == 404
    token = _token(_add(client, login(client, "owner"))["invite"]["link"])
    assert client.post(f"/api/auth/invites/{token}/accept", json={"password": "short"}).status_code == 422
    assert client.post(f"/api/auth/invites/{token}/accept", json={"password": "alllowercaseletters"}).status_code == 422
    assert client.get(f"/api/auth/invites/{token}").status_code == 200  # still usable after a weak attempt


def test_cannot_invite_an_existing_account(client):
    r = client.post("/api/beneficiaries", headers=login(client, "owner"),
                    json={"handle": "dup", "display_name": "Dup Person", "email": "maria@alaala.test"})
    assert r.status_code == 422


def test_revoked_beneficiary_cannot_accept(client):
    owner = login(client, "owner")
    out = _add(client, owner)
    client.post(f"/api/beneficiaries/{out['id']}/revoke", headers=owner)
    assert client.get(f"/api/auth/invites/{_token(out['invite']['link'])}").status_code == 404


def test_console_email_is_reported_as_sent(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "email_provider", "console")
    out = _add(client, login(client, "owner"), handle="ana", email="ana@example.com")
    assert out["invite"]["delivery"] == "sent"


def test_only_the_hash_of_the_token_is_stored(client, db):
    from app.database import models as m
    token = _token(_add(client, login(client, "owner"))["invite"]["link"])
    db.expire_all()
    rows = db.query(m.BeneficiaryInvite).all()
    assert rows and all(token not in r.token_hash for r in rows)

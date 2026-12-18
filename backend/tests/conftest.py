"""Shared fixtures: a migrated + seeded template database copied per test."""

from __future__ import annotations

import os
import shutil
from datetime import date
from pathlib import Path

import pytest

os.environ.setdefault("ALAALA_ENV", "test")
os.environ.setdefault("ALAALA_SECRET_KEY", "test-secret-key-not-for-production-0123456789")
os.environ.setdefault("ALAALA_AI_PROVIDER", "mock")
os.environ.setdefault("ALAALA_ALLOW_SIMULATION", "true")


PG_URL = os.environ.get("ALAALA_TEST_POSTGRES_URL")  # e.g. postgresql+psycopg://alaala:alaala@localhost/postgres


def _pg(dbname: str) -> str:
    base, _, _ = PG_URL.rpartition("/")
    return f"{base}/{dbname}"


@pytest.fixture(scope="session")
def template_db(tmp_path_factory):
    if PG_URL:
        yield from _pg_template()
        return
    yield _sqlite_template(tmp_path_factory)


def _pg_template():
    """PostgreSQL mode: migrate + seed one template database, clone it per test."""
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from app.database.migrate import upgrade
    from app.database.session import make_engine
    from app.seed import seed

    admin = make_engine(PG_URL).execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        for name in ("alaala_test", "alaala_tpl"):
            c.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        c.execute(text("CREATE DATABASE alaala_tpl"))
    engine = make_engine(_pg("alaala_tpl"))
    upgrade(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        assert seed(db)["seeded"]
    engine.dispose()
    yield admin
    admin.dispose()


def _sqlite_template(tmp_path_factory) -> Path:
    from app.database.migrate import upgrade
    from app.database.session import make_engine
    from sqlalchemy.orm import sessionmaker
    from app.seed import seed

    path = tmp_path_factory.mktemp("tpl") / "template.db"
    engine = make_engine(f"sqlite:///{path}")
    upgrade(engine)  # real Alembic migration, including append-only triggers
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        result = seed(db)
        assert result["seeded"]
    engine.dispose()
    return path


@pytest.fixture()
def db_url(template_db, tmp_path) -> str:
    if PG_URL:
        from sqlalchemy import text

        from app.database import session as dbs
        if dbs._engine is not None:
            dbs._engine.dispose()
        with template_db.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS alaala_test WITH (FORCE)"))
            c.execute(text("CREATE DATABASE alaala_test TEMPLATE alaala_tpl"))
        return _pg("alaala_test")
    target = tmp_path / "alaala.db"
    shutil.copy(template_db, target)
    return f"sqlite:///{target}"


@pytest.fixture()
def client(db_url):
    from fastapi.testclient import TestClient

    from app.ai.providers.factory import set_provider
    from app.database import session as dbs
    from app.main import app
    from app.security.auth import limiter
    from app.services.authorization_service import set_engine

    dbs.configure(db_url)
    limiter.reset()
    set_provider(None)
    set_engine(None)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    set_provider(None)
    set_engine(None)


@pytest.fixture()
def db(client):
    from app.database import session as dbs
    gen = dbs.get_db()
    session = next(gen)
    yield session
    session.close()


def login(client, key: str) -> dict:
    from app.seed import DEMO_ACCOUNTS
    email, pw = DEMO_ACCOUNTS[key]
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def set_date(client, d: date | None) -> None:
    admin = login(client, "admin")
    r = client.put("/api/admin/simulated-date", json={"date": d.isoformat() if d else None}, headers=admin)
    assert r.status_code == 200, r.text

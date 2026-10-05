from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.db import make_engine, upgrade_database
from app.seed import SeededAccount, attach_memory, seed_account
from app.services.identity_service import IdentityService, MutationResult

NOW = datetime(2026, 10, 5, 8, 0, 0)


@dataclass
class World:
    db: Session
    seed: SeededAccount
    svc: IdentityService
    now: datetime
    created: MutationResult
    memory_id: str


@pytest.fixture()
def db(tmp_path) -> Session:
    url = f"sqlite:///{tmp_path / 'jerry.db'}"
    upgrade_database(url)
    engine = make_engine(url)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def world(db: Session) -> World:
    seeded = seed_account(db, now=NOW)
    svc = IdentityService()
    created = svc.create_profile(
        db,
        user_id=seeded.user_id,
        display_name="Atlas",
        name_source="ai_generated",
        actor=seeded.user_id,
        device_id=seeded.phone_device_id,
        now=NOW,
    )
    memory_id = attach_memory(
        db,
        user_id=seeded.user_id,
        assistant_id=created.assistant_id,
        content="Prefers a short morning briefing.",
        now=NOW,
    )
    db.flush()
    return World(db=db, seed=seeded, svc=svc, now=NOW, created=created, memory_id=memory_id)

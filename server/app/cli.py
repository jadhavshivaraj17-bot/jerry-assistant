"""Create a local database and print a bearer token. No display name is assigned."""

from __future__ import annotations

from sqlalchemy.orm import sessionmaker

from app.clock import utcnow
from app.db import make_engine, upgrade_database
from app.models import User
from app.seed import seed_account
from app.settings import Settings


def main() -> None:
    settings = Settings()
    upgrade_database(settings.database_url)
    engine = make_engine(settings.database_url)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    try:
        if session.query(User).count() == 0:
            seeded = seed_account(session, now=utcnow())
            session.commit()
            print(f"user_id={seeded.user_id}")
            print(f"bearer_token={seeded.token}")
            print("No assistant display name was assigned.")
        else:
            print("Database already has a user. Not seeding again.")
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    main()

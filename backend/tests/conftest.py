import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

import pytest


TEST_DB_NAME = "magazin_skazka_test"

_raw_url = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://shop_user:CHANGE_ME@db:5432/shop_db",
)
_base_url = _raw_url.rsplit("/", 1)[0]
ADMIN_URL = f"{_base_url}/postgres"
TEST_URL = f"{_base_url}/{TEST_DB_NAME}"

if TEST_URL.rsplit("/", 1)[-1] != TEST_DB_NAME:
    raise RuntimeError("Тестовый URL указывает не на отдельную базу")

if TEST_DB_NAME in {"shop_db", "postgres"}:
    raise RuntimeError("Тесты не должны использовать рабочую базу")

# До импорта приложения, чтобы случайная сессия не открыла shop_db.
os.environ["DATABASE_URL"] = TEST_URL


def _require_test_database(connection) -> None:
    name = connection.execute(text("SELECT current_database()")).scalar_one()

    if name != TEST_DB_NAME:
        raise RuntimeError(
            f"Операция остановлена: соединение с базой «{name}», "
            f"ожидалась «{TEST_DB_NAME}»"
        )


@pytest.fixture(scope="session")
def test_engine():
    admin = create_engine(
        ADMIN_URL,
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
    )

    with admin.connect() as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": TEST_DB_NAME},
        ).scalar()

        if not exists:
            connection.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))

    admin.dispose()

    engine = create_engine(TEST_URL, pool_pre_ping=True)

    with engine.connect() as connection:
        _require_test_database(connection)

    from app.models import Base

    Base.metadata.create_all(engine)

    yield engine
    engine.dispose()


@pytest.fixture
def db_factory(test_engine):
    factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )

    def clean() -> None:
        session = factory()

        try:
            _require_test_database(session)
            session.execute(
                text(
                    "TRUNCATE TABLE "
                    "game_events, operation_items, operations, inventory, "
                    "game_states, products, stores "
                    "RESTART IDENTITY CASCADE"
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    clean()
    yield factory
    clean()

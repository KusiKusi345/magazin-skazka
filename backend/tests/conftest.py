import os
import time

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


def backend_pid(session) -> int:
    _require_test_database(session)
    return int(session.execute(text("SELECT pg_backend_pid()")).scalar_one())


def wait_until_pid_blocked_by(
    engine,
    waiter_pid: int,
    blocker_pid: int,
    timeout: float = 5.0,
) -> dict:
    """
    Ждёт, пока PostgreSQL покажет, что waiter_pid заблокирован blocker_pid.
    """

    deadline = time.monotonic() + timeout
    last = None

    with engine.connect() as connection:
        _require_test_database(connection)

        while time.monotonic() < deadline:
            last = connection.execute(
                text(
                    """
                    SELECT
                        a.pid,
                        a.state,
                        a.wait_event_type,
                        a.wait_event,
                        pg_blocking_pids(a.pid) AS blockers
                    FROM pg_stat_activity AS a
                    WHERE a.pid = :pid
                    """
                ),
                {"pid": waiter_pid},
            ).mappings().first()

            if last is not None:
                blockers = list(last["blockers"] or [])
                if blocker_pid in blockers:
                    return dict(last)

            time.sleep(0.05)

    raise AssertionError(
        "Второй процесс PostgreSQL не ожидает блокировку первого "
        f"за {timeout:.1f} с. waiter_pid={waiter_pid}, "
        f"blocker_pid={blocker_pid}, последнее состояние={last!r}"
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

    Base.metadata.drop_all(engine)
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
                    "demand_coefficients, automation_events, automation_rules, "
                    "game_events, operation_items, operations, inventory, "
                    "game_states, products, stores, owner_wallet "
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

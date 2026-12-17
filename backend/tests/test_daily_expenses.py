from contextlib import contextmanager
from decimal import Decimal
import threading

from sqlalchemy import func, select

from app.api.game import advance_game_time
from app.models import GameState, Operation, Store
from app.schemas.game import GameAdvanceRequest
from app.services.economy import create_store
from app.services.expenses import (
    DAILY_RENT,
    DAILY_SALARY,
    DAILY_UTILITIES,
    iter_advance_segments,
)
from tests.conftest import backend_pid, wait_until_pid_blocked_by


DAY_TOTAL = DAILY_RENT + DAILY_SALARY + DAILY_UTILITIES


@contextmanager
def open_db(factory):
    session = factory()

    try:
        yield session
    finally:
        session.close()


def add_clock(session, store_id, minute, day_number=1, last_expense_day=0):
    session.add(
        GameState(
            store_id=store_id,
            day_number=day_number,
            minute_of_day=minute,
            total_minutes=0,
            last_expense_day=last_expense_day,
        )
    )
    session.commit()


def snapshot(factory, store_id):
    with open_db(factory) as session:
        store = session.get(Store, store_id)
        state = session.scalar(
            select(GameState).where(GameState.store_id == store_id)
        )
        expenses = session.scalars(
            select(Operation)
            .where(
                Operation.store_id == store_id,
                Operation.operation_type == "expense",
            )
            .order_by(Operation.id)
        ).all()

        return {
            "cash": store.cash_balance,
            "day": state.day_number,
            "minute": state.minute_of_day,
            "total": state.total_minutes,
            "last_expense_day": state.last_expense_day,
            "expense_count": len(expenses),
            "expense_sum": sum((item.expense for item in expenses), Decimal("0.00")),
            "descriptions": [item.description for item in expenses],
        }


def expense_rows(factory, store_id):
    with open_db(factory) as session:
        return session.scalars(
            select(Operation)
            .where(
                Operation.store_id == store_id,
                Operation.operation_type == "expense",
            )
            .order_by(Operation.id)
        ).all()


def test_no_expenses_before_closing(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=719),
            session,
        )

    assert result.current_time == "19:59"
    state = snapshot(db_factory, store_id)
    assert state["expense_count"] == 0
    assert state["last_expense_day"] == 0
    assert state["cash"] == Decimal("1000.00")


def test_one_closing_creates_three_expenses(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=720),
            session,
        )

    assert result.current_time == "20:00"

    rows = expense_rows(db_factory, store_id)
    assert len(rows) == 3
    assert [row.description for row in rows] == [
        "Аренда помещения, день 1",
        "Зарплата, день 1",
        "Коммунальные услуги, день 1",
    ]

    for row in rows:
        assert row.operation_type == "expense"
        assert row.profit == Decimal("0.00")
        assert row.owner_cash_delta == Decimal("0.00")
        assert row.revenue == Decimal("0.00")
        assert row.cash_delta == -row.expense
        assert row.expense > Decimal("0.00")

    assert {row.expense for row in rows} == {
        DAILY_RENT,
        DAILY_SALARY,
        DAILY_UTILITIES,
    }

    state = snapshot(db_factory, store_id)
    assert state["last_expense_day"] == 1
    assert state["expense_sum"] == DAY_TOTAL
    assert state["cash"] == Decimal("1000.00") - DAY_TOTAL


def test_several_days_create_expenses_for_each_closing(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=2160),
            session,
        )

    rows = expense_rows(db_factory, store_id)
    assert len(rows) == 6
    assert [row.description for row in rows] == [
        "Аренда помещения, день 1",
        "Зарплата, день 1",
        "Коммунальные услуги, день 1",
        "Аренда помещения, день 2",
        "Зарплата, день 2",
        "Коммунальные услуги, день 2",
    ]

    state = snapshot(db_factory, store_id)
    assert state["last_expense_day"] == 2
    assert state["expense_sum"] == DAY_TOTAL * 2
    assert state["cash"] == Decimal("1000.00") - DAY_TOTAL * 2
    assert state["day"] == 2
    assert state["minute"] == 1200


def test_second_advance_does_not_duplicate_expenses(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=720),
            session,
        )

    after_first = snapshot(db_factory, store_id)

    with open_db(db_factory) as session:
        advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=60),
            session,
        )

    after_second = snapshot(db_factory, store_id)
    assert after_second["expense_count"] == after_first["expense_count"] == 3
    assert after_second["last_expense_day"] == 1
    assert after_second["cash"] == after_first["cash"]
    assert after_second["minute"] == 1260


def test_expense_error_rolls_back_clock_and_operations(
    db_factory,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    before = snapshot(db_factory, store_id)

    from app.services.expenses import apply_daily_expenses

    def fail_after_work(
        db,
        store_id,
        start_day,
        start_minute,
        elapsed_minutes,
    ):
        apply_daily_expenses(
            db=db,
            store_id=store_id,
            start_day=start_day,
            start_minute=start_minute,
            elapsed_minutes=elapsed_minutes,
        )
        raise RuntimeError("сбой расходов")

    monkeypatch.setattr(
        "app.api.game.apply_daily_expenses",
        fail_after_work,
    )

    with open_db(db_factory) as session:
        try:
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=720),
                session,
            )
            raise AssertionError("списание должно было завершиться ошибкой")
        except RuntimeError as error:
            assert str(error) == "сбой расходов"

    assert snapshot(db_factory, store_id) == before

    with open_db(db_factory) as session:
        operations = session.scalar(
            select(func.count())
            .select_from(Operation)
            .where(Operation.store_id == store_id)
        )

    assert operations == 1


def test_parallel_advances_do_not_duplicate_expenses(
    db_factory,
    test_engine,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    from app.services.customers import simulate_customers as original_simulate

    order = []
    entered = threading.Event()
    release = threading.Event()
    second_pid_ready = threading.Event()
    pids = {"first": None, "second": None}

    def slow(db, store_id, start_day, start_minute, elapsed_minutes):
        if "first-enter" not in order:
            order.append("first-enter")
            entered.set()
            assert release.wait(5)
            order.append("first-exit")
        else:
            order.append("second-enter")

        return original_simulate(
            db=db,
            store_id=store_id,
            start_day=start_day,
            start_minute=start_minute,
            elapsed_minutes=elapsed_minutes,
        )

    monkeypatch.setattr("app.api.game.simulate_customers", slow)

    errors = []

    def first_worker():
        session = db_factory()

        try:
            pids["first"] = backend_pid(session)
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=720),
                session,
            )
        except Exception as error:
            errors.append(error)
        finally:
            session.close()

    def second_worker():
        session = db_factory()

        try:
            pids["second"] = backend_pid(session)
            second_pid_ready.set()
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=720),
                session,
            )
        except Exception as error:
            errors.append(error)
        finally:
            session.close()

    first = threading.Thread(target=first_worker)
    second = threading.Thread(target=second_worker)
    first.start()

    try:
        assert entered.wait(5)
        second.start()
        assert second_pid_ready.wait(5)
        wait_until_pid_blocked_by(
            test_engine,
            waiter_pid=pids["second"],
            blocker_pid=pids["first"],
        )
        assert "second-enter" not in order
        release.set()
        first.join(10)
        second.join(10)
    finally:
        release.set()
        first.join(10)
        second.join(10)

    assert not first.is_alive()
    assert not second.is_alive()
    assert errors == []
    assert order == ["first-enter", "first-exit", "second-enter"]

    state = snapshot(db_factory, store_id)
    assert state["expense_count"] == 3
    assert state["last_expense_day"] == 1
    assert state["expense_sum"] == DAY_TOTAL
    assert state["cash"] == Decimal("1000.00") - DAY_TOTAL
    assert state["day"] == 2
    assert state["minute"] == 480
    assert state["total"] == 1440


def test_iter_advance_segments_splits_on_each_closing():
    segments = list(iter_advance_segments(1, 480, 2160))

    assert segments == [
        (1, 480, 720, 1),
        (1, 1200, 1440, 2),
    ]


def test_iter_advance_segments_keeps_partial_day_without_closing():
    segments = list(iter_advance_segments(1, 480, 30))

    assert segments == [(1, 480, 30, None)]


def test_expenses_do_not_create_negative_cash(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Бедная лавка", Decimal("15.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=720),
            session,
        )

    state = snapshot(db_factory, store_id)
    assert state["cash"] >= Decimal("0.00")
    assert state["cash"] == Decimal("5.00")
    assert state["expense_count"] == 1
    assert state["last_expense_day"] == 1
    assert state["descriptions"] == ["Аренда помещения, день 1"]

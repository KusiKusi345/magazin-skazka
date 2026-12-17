from contextlib import contextmanager
from decimal import Decimal
import threading

from sqlalchemy import func, select

from app.api.game import advance_game_time
from app.models import (
    GameEvent,
    GameState,
    Inventory,
    Operation,
    Product,
    Store,
)
from app.schemas.game import GameAdvanceRequest
from app.services.economy import create_store, purchase, sell
from tests.conftest import backend_pid, wait_until_pid_blocked_by


@contextmanager
def open_db(factory):
    session = factory()

    try:
        yield session
    finally:
        session.close()


def add_product(session, name="Зелье испытания"):
    product = Product(
        name=name,
        category="Тест",
        purchase_price=Decimal("50.00"),
        selling_price=Decimal("80.00"),
    )
    session.add(product)
    session.commit()
    session.refresh(product)
    return product


def add_clock(session, store_id, minute):
    session.add(
        GameState(
            store_id=store_id,
            day_number=1,
            minute_of_day=minute,
            total_minutes=0,
        )
    )
    session.commit()


def snapshot(factory, store_id):
    with open_db(factory) as session:
        store = session.get(Store, store_id)
        state = session.scalar(
            select(GameState).where(GameState.store_id == store_id)
        )
        stock = session.scalar(
            select(func.coalesce(func.sum(Inventory.quantity), 0)).where(
                Inventory.store_id == store_id
            )
        )
        operations = session.scalars(
            select(Operation.operation_type)
            .where(Operation.store_id == store_id)
            .order_by(Operation.id)
        ).all()
        events = session.scalar(
            select(func.count())
            .select_from(GameEvent)
            .where(GameEvent.store_id == store_id)
        )

        return {
            "cash": store.cash_balance,
            "reputation": store.reputation,
            "day": state.day_number,
            "minute": state.minute_of_day,
            "total": state.total_minutes,
            "stock": int(stock),
            "operations": list(operations),
            "events": events,
        }


def test_closed_hours_advance_saves_clock_without_sales(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 1200)
        store_id = store.id

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=45),
            session,
        )

    assert result.day_number == 1
    assert result.minute_of_day == 1245
    assert result.total_minutes == 45
    assert result.current_time == "20:45"

    state = snapshot(db_factory, store_id)
    assert state["minute"] == 1245
    assert state["events"] == 0
    assert state["operations"] == ["initial_capital"]
    assert state["cash"] == Decimal("1000.00")
    assert state["reputation"] == 50


def test_open_hours_simulate_several_visitors_in_one_step(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("10000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 30)
        add_clock(session, store.id, 480)
        store_id = store.id
        product_id = product.id

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=240),
            session,
        )

    assert result.day_number == 1
    assert result.minute_of_day == 720
    assert result.total_minutes == 240
    assert result.current_time == "12:00"

    with open_db(db_factory) as session:
        events = session.scalars(
            select(GameEvent)
            .where(GameEvent.store_id == store_id)
            .order_by(GameEvent.id)
        ).all()
        sales = session.scalars(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.operation_type == "sale",
            )
        ).all()
        stock = session.scalar(
            select(Inventory.quantity).where(
                Inventory.store_id == store_id,
                Inventory.product_id == product_id,
            )
        )
        store = session.get(Store, store_id)

    counts = {}
    sold = 0

    for event in events:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
        if event.event_type == "purchase":
            sold += event.quantity
            assert event.operation_id is not None

    assert counts == {"no_purchase": 3, "purchase": 5}
    assert len(sales) == 5
    assert sold == 13
    assert sum(item.revenue for item in sales) == Decimal("1040.00")
    assert stock == 17
    assert store.cash_balance == Decimal("9540.00")
    assert store.reputation == 55
    assert {sale.id for sale in sales} == {
        event.operation_id
        for event in events
        if event.event_type == "purchase"
    }


def test_limited_stock_is_not_sold_twice(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("10000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 2)
        add_clock(session, store.id, 480)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=180),
            session,
        )

    with open_db(db_factory) as session:
        events = session.scalars(
            select(GameEvent).where(GameEvent.store_id == store_id)
        ).all()
        sold = session.scalar(
            select(func.coalesce(func.sum(Operation.revenue), 0)).where(
                Operation.store_id == store_id,
                Operation.operation_type == "sale",
            )
        )
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        store = session.get(Store, store_id)

    counts = {}
    quantity = 0

    for event in events:
        counts[event.event_type] = counts.get(event.event_type, 0) + 1
        quantity += event.quantity

    assert counts == {"no_purchase": 3, "purchase": 1, "no_stock": 2}
    assert quantity == 2
    assert stock == 0
    assert sold == Decimal("160.00")
    assert store.cash_balance == Decimal("10060.00")
    assert store.reputation == 47


def test_simulation_error_rolls_back_clock_sales_stock_and_events(
    db_factory,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("10000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 30)
        add_clock(session, store.id, 480)
        store_id = store.id

    before = snapshot(db_factory, store_id)

    from app.services.customers import simulate_customers

    def fail_after_work(db, store_id, start_day, start_minute, elapsed_minutes):
        simulate_customers(
            db=db,
            store_id=store_id,
            start_day=start_day,
            start_minute=start_minute,
            elapsed_minutes=elapsed_minutes,
        )
        raise RuntimeError("сбой симуляции")

    monkeypatch.setattr(
        "app.api.game.simulate_customers",
        fail_after_work,
    )

    with open_db(db_factory) as session:
        try:
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=240),
                session,
            )
            raise AssertionError("симуляция должна была завершиться ошибкой")
        except RuntimeError as error:
            assert str(error) == "сбой симуляции"

    assert snapshot(db_factory, store_id) == before


def test_rejected_customer_sale_keeps_the_rest_of_the_step(
    db_factory,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("10000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 30)
        add_clock(session, store.id, 480)
        store_id = store.id

    def no_stock(*args, **kwargs):
        raise ValueError("Недостаточно товара на складе")

    monkeypatch.setattr("app.services.customers.sell", no_stock)

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=240),
            session,
        )

    assert result.total_minutes == 240

    with open_db(db_factory) as session:
        sales = session.scalar(
            select(func.count())
            .select_from(Operation)
            .where(
                Operation.store_id == store_id,
                Operation.operation_type == "sale",
            )
        )
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        events = session.scalar(
            select(func.count())
            .select_from(GameEvent)
            .where(GameEvent.store_id == store_id)
        )
        store = session.get(Store, store_id)

    assert sales == 0
    assert stock == 30
    assert events > 1
    assert store.cash_balance == Decimal("8500.00")
    assert store.reputation < 50


def test_short_sale_savepoint_does_not_cancel_outer_transaction(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 1)

        try:
            sell(
                session,
                store.id,
                product.id,
                5,
                commit=False,
            )
            raise AssertionError("продажи не должно было хватить")
        except ValueError:
            pass

        session.add(
            GameEvent(
                store_id=store.id,
                day_number=1,
                minute_of_day=600,
                customer_name="Гэндальф",
                event_type="no_purchase",
                quantity=0,
                message="после отказа",
            )
        )
        session.commit()
        store_id = store.id

    with open_db(db_factory) as session:
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        sales = session.scalar(
            select(func.count())
            .select_from(Operation)
            .where(Operation.operation_type == "sale")
        )
        message = session.scalar(select(GameEvent.message))

    assert stock == 1
    assert sales == 0
    assert message == "после отказа"


def test_manual_purchase_and_sale_commit_independently(db_factory):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        product = add_product(session)
        purchase(session, store.id, product.id, 4)
        store_id = store.id
        product_id = product.id

    with open_db(db_factory) as session:
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        cash = session.get(Store, store_id).cash_balance

    assert stock == 4
    assert cash == Decimal("800.00")

    with open_db(db_factory) as session:
        sell(session, store_id, product_id, 1)

    with open_db(db_factory) as session:
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        cash = session.get(Store, store_id).cash_balance

    assert stock == 3
    assert cash == Decimal("880.00")

    with open_db(db_factory) as session:
        try:
            sell(session, store_id, product_id, 10)
            raise AssertionError("остатка не должно хватить")
        except ValueError:
            pass

    with open_db(db_factory) as session:
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        sales = session.scalar(
            select(func.count())
            .select_from(Operation)
            .where(Operation.operation_type == "sale")
        )

    assert stock == 3
    assert sales == 1


def test_parallel_advances_are_serialized_by_the_clock_lock(
    db_factory,
    test_engine,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 480)
        store_id = store.id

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

        return {
            "visitors": 0,
            "purchases": 0,
            "no_purchases": 0,
            "no_stock": 0,
        }

    monkeypatch.setattr("app.api.game.simulate_customers", slow)

    errors = []

    def first_worker():
        session = db_factory()

        try:
            pids["first"] = backend_pid(session)
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=30),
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
                GameAdvanceRequest(minutes=30),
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

    with open_db(db_factory) as session:
        state = session.scalar(
            select(GameState).where(GameState.store_id == store_id)
        )

    assert state.day_number == 1
    assert state.minute_of_day == 540
    assert state.total_minutes == 60


def test_advance_route_returns_saved_clock(db_factory):
    from fastapi.testclient import TestClient

    from app.core.database import get_db
    from app.main import app

    with open_db(db_factory) as session:
        store = create_store(session, "Тестовая лавка", Decimal("1000.00"))
        add_clock(session, store.id, 1200)
        store_id = store.id

    def override():
        session = db_factory()

        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override

    try:
        response = TestClient(app).post(
            f"/api/stores/{store_id}/game/advance",
            json={"minutes": 45},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["current_time"] == "20:45"
    assert body["total_minutes"] == 45
    assert snapshot(db_factory, store_id)["events"] == 0


def test_get_game_returns_404_if_clock_missing(db_factory):
    from fastapi.testclient import TestClient
    from app.core.database import get_db
    from app.main import app

    session = db_factory()
    try:
        store = create_store(session, "Без часов", Decimal("1000.00"))
        store_id = store.id
    finally:
        session.close()

    def override():
        inner = db_factory()
        try:
            yield inner
        finally:
            inner.close()

    app.dependency_overrides[get_db] = override
    try:
        missing = TestClient(app).get(f"/api/stores/{store_id}/game")
        assert missing.status_code == 404
        assert missing.json()["detail"] == "Игровые часы не созданы"
        created = TestClient(app).post(f"/api/stores/{store_id}/game")
        loaded = TestClient(app).get(f"/api/stores/{store_id}/game")
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == 201
    assert loaded.status_code == 200
    body = loaded.json()
    assert body["day_number"] == 1
    assert body["current_time"] == "08:00"
    assert body["minute_of_day"] == 480
    assert snapshot(db_factory, store_id)["minute"] == 480

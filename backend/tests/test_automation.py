from decimal import Decimal
import threading

from sqlalchemy import func, select, text
from fastapi.testclient import TestClient

from app.api.game import advance_game_time
from app.core.database import get_db
from app.main import app
from app.models import GameState, Inventory, Operation, OperationItem, Store
from app.models.automation import AutomationEvent, AutomationRule
from app.schemas.game import GameAdvanceRequest
from app.services.economy import create_store, purchase
from tests.conftest import TEST_DB_NAME, backend_pid, wait_until_pid_blocked_by
from tests.test_game_advance import add_clock, add_product, open_db, snapshot


def require_test_db(session) -> None:
    name = session.execute(text("SELECT current_database()")).scalar_one()
    assert name == TEST_DB_NAME, (
        f"Остановлено: база «{name}», ожидалась «{TEST_DB_NAME}»"
    )


def open_client(db_factory):
    def override_db():
        session = db_factory()
        try:
            require_test_db(session)
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def close_client() -> None:
    app.dependency_overrides.clear()


def seed_store(session, capital="1000.00", price="50.00"):
    require_test_db(session)
    store = create_store(session, "Лавка автозакупки", Decimal(capital))
    product = add_product(session, "Мука")
    product.purchase_price = Decimal(price)
    session.commit()
    session.refresh(product)
    add_clock(session, store.id, 0)
    return store, product


def add_rule(
    session,
    store_id,
    product_id,
    min_quantity=5,
    reorder_quantity=3,
    is_active=True,
):
    rule = AutomationRule(
        store_id=store_id,
        product_id=product_id,
        min_quantity=min_quantity,
        reorder_quantity=reorder_quantity,
        is_active=is_active,
    )
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule


def test_create_automation_rule(db_factory):
    session = db_factory()
    try:
        store, product = seed_store(session)
        store_id = store.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(
            f"/api/stores/{store_id}/automation/rules",
            json={
                "product_id": product_id,
                "min_quantity": 4,
                "reorder_quantity": 10,
            },
        )
        assert response.status_code == 201
        payload = response.json()
        assert payload["store_id"] == store_id
        assert payload["product_id"] == product_id
        assert payload["min_quantity"] == 4
        assert payload["reorder_quantity"] == 10
        assert payload["is_active"] is True
        assert payload["product_name"] == "Мука"
        assert payload["purchase_price"] == "50.00"
    finally:
        close_client()


def test_reject_negative_min_quantity(db_factory):
    session = db_factory()
    try:
        store, product = seed_store(session)
        store_id = store.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(
            f"/api/stores/{store_id}/automation/rules",
            json={
                "product_id": product_id,
                "min_quantity": -1,
                "reorder_quantity": 2,
            },
        )
        assert response.status_code == 422
    finally:
        close_client()


def test_reject_zero_reorder_quantity(db_factory):
    session = db_factory()
    try:
        store, product = seed_store(session)
        store_id = store.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(
            f"/api/stores/{store_id}/automation/rules",
            json={
                "product_id": product_id,
                "min_quantity": 1,
                "reorder_quantity": 0,
            },
        )
        assert response.status_code == 422
    finally:
        close_client()


def test_reject_duplicate_rule_for_store_and_product(db_factory):
    session = db_factory()
    try:
        store, product = seed_store(session)
        add_rule(session, store.id, product.id)
        store_id = store.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(
            f"/api/stores/{store_id}/automation/rules",
            json={
                "product_id": product_id,
                "min_quantity": 1,
                "reorder_quantity": 2,
            },
        )
        assert response.status_code == 409
    finally:
        close_client()


def test_rule_does_not_fire_above_threshold(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        purchase(session, store.id, product.id, 10)
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        auto_ops = session.scalars(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        ).all()
        events = session.scalars(
            select(AutomationEvent).where(AutomationEvent.store_id == store_id)
        ).all()
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )

    assert auto_ops == []
    assert events == []
    assert stock == 10


def _advance_at_threshold(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session, capital="1000.00")
        purchase(session, store.id, product.id, 5)
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=4)
        store_id = store.id
        cash_before = session.get(Store, store_id).cash_balance

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    return store_id, cash_before


def test_rule_fires_at_threshold(db_factory):
    store_id, _cash_before = _advance_at_threshold(db_factory)

    with open_db(db_factory) as session:
        event = session.scalar(
            select(AutomationEvent).where(AutomationEvent.store_id == store_id)
        )
        operation = session.scalar(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        )

    assert event is not None
    assert event.stock_before == 5
    assert operation is not None


def test_successful_auto_purchase_changes_stock_and_cash(db_factory):
    store_id, cash_before = _advance_at_threshold(db_factory)

    with open_db(db_factory) as session:
        store = session.get(Store, store_id)
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )

    assert stock == 9
    assert store.cash_balance == cash_before - Decimal("200.00")


def test_auto_purchase_creates_operation_and_item(db_factory):
    store_id, _cash_before = _advance_at_threshold(db_factory)

    with open_db(db_factory) as session:
        operation = session.scalar(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        )
        item = session.scalar(
            select(OperationItem).where(
                OperationItem.operation_id == operation.id
            )
        )

    assert operation.operation_type == "purchase"
    assert "Автоматическая закупка" in operation.description
    assert item.quantity == 4
    assert item.unit_price == Decimal("50.00")
    assert item.line_total == Decimal("200.00")
    assert item.stock_delta == 4


def test_auto_purchase_creates_automation_event(db_factory):
    store_id, _cash_before = _advance_at_threshold(db_factory)

    with open_db(db_factory) as session:
        operation = session.scalar(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        )
        event = session.scalar(
            select(AutomationEvent).where(AutomationEvent.store_id == store_id)
        )

    assert event.event_type == "purchase_completed"
    assert event.operation_id == operation.id
    assert event.reorder_quantity == 4
    assert event.total_cost == Decimal("200.00")


def _advance_insufficient_funds(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session, capital="100.00", price="80.00")
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    return store_id


def test_insufficient_funds_does_not_purchase(db_factory):
    store_id = _advance_insufficient_funds(db_factory)

    with open_db(db_factory) as session:
        stock = session.scalar(
            select(func.coalesce(func.sum(Inventory.quantity), 0)).where(
                Inventory.store_id == store_id
            )
        )
        purchases = session.scalars(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.operation_type == "purchase",
            )
        ).all()
        events = session.scalars(
            select(AutomationEvent).where(AutomationEvent.store_id == store_id)
        ).all()

    assert int(stock) == 0
    assert purchases == []
    assert len(events) == 1
    assert events[0].event_type == "insufficient_funds"


def test_insufficient_funds_does_not_make_cash_negative(db_factory):
    store_id = _advance_insufficient_funds(db_factory)

    with open_db(db_factory) as session:
        store = session.get(Store, store_id)

    assert store.cash_balance == Decimal("100.00")
    assert store.cash_balance >= 0


def test_insufficient_funds_is_not_duplicated_same_day(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session, capital="100.00", price="80.00")
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)
    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        count = session.scalar(
            select(func.count())
            .select_from(AutomationEvent)
            .where(
                AutomationEvent.store_id == store_id,
                AutomationEvent.event_type == "insufficient_funds",
            )
        )

    assert count == 1


def test_retry_same_day_succeeds_after_cash_top_up(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session, capital="100.00", price="80.00")
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=2)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        store = session.get(Store, store_id)
        store.cash_balance = Decimal("200.00")
        session.commit()

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        store = session.get(Store, store_id)
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )
        types = session.scalars(
            select(AutomationEvent.event_type)
            .where(AutomationEvent.store_id == store_id)
            .order_by(AutomationEvent.id)
        ).all()

    assert stock == 2
    assert store.cash_balance == Decimal("40.00")
    assert types == ["insufficient_funds", "purchase_completed"]


def test_inactive_rule_does_not_fire(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        add_rule(
            session,
            store.id,
            product.id,
            min_quantity=5,
            reorder_quantity=3,
            is_active=False,
        )
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        events = session.scalars(
            select(AutomationEvent).where(AutomationEvent.store_id == store_id)
        ).all()
        auto_ops = session.scalars(
            select(Operation).where(
                Operation.description.like("Автоматическая%"),
            )
        ).all()

    assert events == []
    assert auto_ops == []


def test_rule_does_not_affect_another_store(db_factory):
    with open_db(db_factory) as session:
        first, product = seed_store(session)
        second = create_store(session, "Вторая лавка", Decimal("1000.00"))
        add_clock(session, second.id, 0)
        add_rule(session, first.id, product.id, min_quantity=5, reorder_quantity=3)
        first_id = first.id
        second_id = second.id

    with open_db(db_factory) as session:
        advance_game_time(second_id, GameAdvanceRequest(minutes=30), session)

    with open_db(db_factory) as session:
        second_events = session.scalars(
            select(AutomationEvent).where(AutomationEvent.store_id == second_id)
        ).all()
        first_events = session.scalars(
            select(AutomationEvent).where(AutomationEvent.store_id == first_id)
        ).all()
        second_stock = session.scalar(
            select(func.coalesce(func.sum(Inventory.quantity), 0)).where(
                Inventory.store_id == second_id
            )
        )

    assert second_events == []
    assert first_events == []
    assert int(second_stock) == 0


def test_history_survives_rule_disable(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    client = open_client(db_factory)
    try:
        rules = client.get(f"/api/stores/{store_id}/automation/rules").json()
        rule_id = rules[0]["id"]
        response = client.patch(
            f"/api/stores/{store_id}/automation/rules/{rule_id}",
            json={"is_active": False},
        )
        assert response.status_code == 200
        assert response.json()["is_active"] is False
        events = client.get(
            f"/api/stores/{store_id}/automation/events"
        ).json()
        assert len(events) == 1
        assert events[0]["event_type"] == "purchase_completed"
        assert events[0]["rule_id"] == rule_id
    finally:
        close_client()


def test_history_survives_rule_delete(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    with open_db(db_factory) as session:
        advance_game_time(store_id, GameAdvanceRequest(minutes=30), session)

    client = open_client(db_factory)
    try:
        rules = client.get(f"/api/stores/{store_id}/automation/rules").json()
        rule_id = rules[0]["id"]
        delete = client.delete(
            f"/api/stores/{store_id}/automation/rules/{rule_id}"
        )
        assert delete.status_code == 204
        events = client.get(
            f"/api/stores/{store_id}/automation/events"
        ).json()
        assert len(events) == 1
        assert events[0]["event_type"] == "purchase_completed"
        assert events[0]["rule_id"] is None
        remaining = client.get(
            f"/api/stores/{store_id}/automation/rules"
        ).json()
        assert remaining == []
    finally:
        close_client()


def test_automation_error_rolls_back_whole_advance(db_factory, monkeypatch):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        add_rule(session, store.id, product.id)
        store_id = store.id

    before = snapshot(db_factory, store_id)

    def fail(*args, **kwargs):
        raise RuntimeError("сбой автоматизации")

    monkeypatch.setattr("app.api.game.apply_automation", fail)

    with open_db(db_factory) as session:
        try:
            advance_game_time(
                store_id,
                GameAdvanceRequest(minutes=30),
                session,
            )
            raise AssertionError("advance должен был откатиться")
        except RuntimeError as error:
            assert str(error) == "сбой автоматизации"

    assert snapshot(db_factory, store_id) == before


def test_parallel_advances_do_not_duplicate_auto_purchases(
    db_factory,
    test_engine,
    monkeypatch,
):
    with open_db(db_factory) as session:
        store, product = seed_store(session)
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        store_id = store.id

    order = []
    entered = threading.Event()
    release = threading.Event()
    second_pid_ready = threading.Event()
    pids = {"first": None, "second": None}

    from app.services.customers import simulate_customers as real_simulate

    def slow(db, store_id, start_day, start_minute, elapsed_minutes):
        if "first-enter" not in order:
            order.append("first-enter")
            entered.set()
            assert release.wait(5)
            order.append("first-exit")
        else:
            order.append("second-enter")
        return real_simulate(
            db,
            store_id,
            start_day,
            start_minute,
            elapsed_minutes,
        )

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

    with open_db(db_factory) as session:
        purchases = session.scalars(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        ).all()
        completed = session.scalar(
            select(func.count())
            .select_from(AutomationEvent)
            .where(
                AutomationEvent.store_id == store_id,
                AutomationEvent.event_type == "purchase_completed",
            )
        )
        stock = session.scalar(
            select(Inventory.quantity).where(Inventory.store_id == store_id)
        )

    assert len(purchases) == 1
    assert completed == 1
    assert stock == 3


def test_multi_day_advance_runs_automation_each_closing(db_factory):
    with open_db(db_factory) as session:
        store, product = seed_store(session, capital="2000.00")
        add_rule(session, store.id, product.id, min_quantity=5, reorder_quantity=3)
        state = session.scalar(
            select(GameState).where(GameState.store_id == store.id)
        )
        state.minute_of_day = 1199
        session.commit()
        store_id = store.id

    with open_db(db_factory) as session:
        result = advance_game_time(
            store_id,
            GameAdvanceRequest(minutes=1441),
            session,
        )

    assert result.day_number == 2
    assert result.current_time == "20:00"

    with open_db(db_factory) as session:
        days = session.scalars(
            select(AutomationEvent.game_day)
            .where(
                AutomationEvent.store_id == store_id,
                AutomationEvent.event_type == "purchase_completed",
            )
            .order_by(AutomationEvent.game_day)
        ).all()
        purchases = session.scalars(
            select(Operation).where(
                Operation.store_id == store_id,
                Operation.description.like("Автоматическая%"),
            )
        ).all()
        store = session.get(Store, store_id)

    assert days == [1, 2]
    assert len(set(days)) == 2
    assert len(purchases) == 2
    assert store.cash_balance >= Decimal("0.00")

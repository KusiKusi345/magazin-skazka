import random
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import func, select, text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import GameEvent, GameState, Inventory, Operation, Store
from app.models.demand import DemandCoefficient
from app.services.demand import (
    DEFAULT_COEFFICIENT,
    MAX_COEFFICIENT,
    MIN_COEFFICIENT,
    apply_demand_adaptation,
    choose_weighted_item,
    load_coefficients,
)
from app.services.economy import create_store, purchase, sell
from tests.conftest import TEST_DB_NAME
from tests.test_game_advance import add_clock, add_product, open_db


def require_test_db(session) -> None:
    name = session.execute(text("SELECT current_database()")).scalar_one()
    assert name == TEST_DB_NAME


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


def seed(session, capital="5000.00"):
    require_test_db(session)
    store = create_store(session, "Лавка спроса", Decimal(capital))
    product = add_product(session, "Мёд")
    return store, product


def add_stock(session, store_id, product_id, quantity=10):
    purchase(session, store_id, product_id, quantity)


def add_purchase_events(session, store_id, product_id, days, quantity=3):
    for day in days:
        session.add(
            GameEvent(
                store_id=store_id,
                day_number=day,
                minute_of_day=600,
                customer_name="Бильбо",
                event_type="purchase",
                product_id=product_id,
                product_name="Мёд",
                quantity=quantity,
                message="Тестовая продажа",
            )
        )
    session.commit()


def set_coeff(session, store_id, product_id, value):
    row = DemandCoefficient(
        store_id=store_id,
        product_id=product_id,
        coefficient=Decimal(value),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def test_demand_grows_with_regular_sales(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 20)
        add_purchase_events(session, store.id, product.id, [1, 2, 3, 4, 5])
        apply_demand_adaptation(session, store.id, 5)
        session.commit()
        coeff = load_coefficients(session, store.id)[product.id]

    assert coeff > Decimal("1.00")
    assert coeff <= MAX_COEFFICIENT


def test_demand_falls_without_sales_when_in_stock(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 8)
        set_coeff(session, store.id, product.id, "1.20")
        apply_demand_adaptation(session, store.id, 5)
        session.commit()
        coeff = load_coefficients(session, store.id)[product.id]

    assert coeff < Decimal("1.20")
    assert coeff >= MIN_COEFFICIENT


def test_coefficient_is_clamped(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 50)
        set_coeff(session, store.id, product.id, "1.95")
        add_purchase_events(
            session,
            store.id,
            product.id,
            [1, 2, 3, 4, 5],
            quantity=20,
        )
        apply_demand_adaptation(session, store.id, 5)
        session.commit()
        high = load_coefficients(session, store.id)[product.id]

        row = session.scalar(
            select(DemandCoefficient).where(
                DemandCoefficient.store_id == store.id
            )
        )
        row.coefficient = Decimal("0.32")
        session.commit()
        apply_demand_adaptation(session, store.id, 20)
        session.commit()
        low = load_coefficients(session, store.id)[product.id]

    assert high == MAX_COEFFICIENT
    assert low == MIN_COEFFICIENT


def test_old_operations_are_not_rewritten(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 5)
        operation = sell(session, store.id, product.id, 1)
        snapshot = {
            "id": operation.id,
            "cash_delta": operation.cash_delta,
            "revenue": operation.revenue,
            "description": operation.description,
            "quantity": operation.items[0].quantity,
        }
        add_purchase_events(session, store.id, product.id, [1, 2])
        apply_demand_adaptation(session, store.id, 2)
        session.commit()
        stored = session.get(Operation, snapshot["id"])
        item = stored.items[0]

    assert stored.cash_delta == snapshot["cash_delta"]
    assert stored.revenue == snapshot["revenue"]
    assert stored.description == snapshot["description"]
    assert item.quantity == snapshot["quantity"]


def test_zero_stock_is_not_treated_as_no_demand(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        session.add(
            Inventory(
                store_id=store.id,
                product_id=product.id,
                quantity=0,
                average_cost=Decimal("50.00"),
                purchase_price=Decimal("50.00"),
                selling_price=Decimal("80.00"),
            )
        )
        session.commit()
        set_coeff(session, store.id, product.id, "1.00")
        apply_demand_adaptation(session, store.id, 5)
        session.commit()
        coeff = load_coefficients(session, store.id)[product.id]
        row = session.scalar(
            select(DemandCoefficient).where(
                DemandCoefficient.store_id == store.id
            )
        )

    assert coeff == Decimal("1.00")
    assert "нет на складе" in row.explanation


def test_coefficient_survives_new_session(db_factory):
    with open_db(db_factory) as session:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 10)
        add_purchase_events(session, store.id, product.id, [1, 2, 3])
        apply_demand_adaptation(session, store.id, 3)
        session.commit()
        store_id = store.id
        product_id = product.id
        saved = load_coefficients(session, store_id)[product_id]

    with open_db(db_factory) as session:
        loaded = load_coefficients(session, store_id)[product_id]

    assert loaded == saved
    assert loaded > Decimal("1.00")


def test_demand_is_isolated_between_stores(db_factory):
    with open_db(db_factory) as session:
        first, product = seed(session)
        second = create_store(session, "Другая лавка", Decimal("3000.00"))
        add_stock(session, first.id, product.id, 10)
        add_stock(session, second.id, product.id, 10)
        add_purchase_events(session, first.id, product.id, [1, 2, 3, 4])
        apply_demand_adaptation(session, first.id, 4)
        apply_demand_adaptation(session, second.id, 4)
        session.commit()
        first_coeff = load_coefficients(session, first.id)[product.id]
        second_coeff = load_coefficients(session, second.id).get(
            product.id,
            Decimal("1.00"),
        )

    assert first_coeff > Decimal("1.00")
    assert second_coeff < first_coeff


def test_coefficient_affects_future_product_choice():
    hot = SimpleNamespace(id=1)
    cold = SimpleNamespace(id=2)
    available = [
        (SimpleNamespace(quantity=5), hot),
        (SimpleNamespace(quantity=5), cold),
    ]
    coefficients = {
        1: Decimal("2.00"),
        2: Decimal("0.30"),
    }
    rng = random.Random(0)
    picks = [
        choose_weighted_item(rng, available, coefficients)[1].id
        for _ in range(200)
    ]
    assert picks.count(1) > picks.count(2)


def test_demand_api_belongs_to_store(db_factory):
    session = db_factory()
    try:
        store, product = seed(session)
        add_stock(session, store.id, product.id, 4)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        missing = client.get("/api/stores/999/demand")
        assert missing.status_code == 404
        response = client.get(f"/api/stores/{store_id}/demand")
        assert response.status_code == 200
        payload = response.json()
        assert payload["store_id"] == store_id
        assert "будущий" in payload["note"]
        assert payload["items"][0]["product_name"] == "Мёд"
        assert payload["items"][0]["min_coefficient"] == "0.30"
        assert payload["items"][0]["max_coefficient"] == "2.00"
    finally:
        close_client()


def test_reset_demand_is_isolated_and_keeps_history(db_factory):
    session = db_factory()
    try:
        first, product = seed(session)
        second = create_store(session, "Филиал спроса", Decimal("4000.00"))
        add_stock(session, first.id, product.id, 8)
        add_stock(session, second.id, product.id, 8)
        add_purchase_events(session, first.id, product.id, [1, 2, 3])
        add_purchase_events(session, second.id, product.id, [1, 2, 3])
        apply_demand_adaptation(session, first.id, 3)
        apply_demand_adaptation(session, second.id, 3)
        session.commit()
        add_clock(session, first.id, 600)
        first_id = first.id
        second_id = second.id
        product_id = product.id
        first_cash = first.cash_balance
        ops_before = session.scalar(
            select(func.count()).select_from(Operation).where(
                Operation.store_id == first.id
            )
        )
        events_before = session.scalar(
            select(func.count()).select_from(GameEvent).where(
                GameEvent.store_id == first.id
            )
        )
        stock_before = session.scalar(
            select(Inventory).where(
                Inventory.store_id == first.id,
                Inventory.product_id == product.id,
            )
        )
        qty = stock_before.quantity
        purchase_price = stock_before.purchase_price
        selling_price = stock_before.selling_price
        day_before = session.scalar(
            select(GameState.day_number).where(GameState.store_id == first.id)
        )
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        missing = client.post("/api/stores/999/demand/reset")
        assert missing.status_code == 404
        reset = client.post(f"/api/stores/{first_id}/demand/reset")
        assert reset.status_code == 200
        payload = reset.json()
        assert payload["reset_count"] == 1
        assert payload["items"][0]["coefficient"] == "1.00"
        assert payload["game_day"] == day_before
        other = client.get(f"/api/stores/{second_id}/demand").json()
        assert Decimal(other["items"][0]["coefficient"]) > Decimal("1.00")
    finally:
        close_client()

    with open_db(db_factory) as session:
        require_test_db(session)
        first_coeff = load_coefficients(session, first_id)[product_id]
        second_coeff = load_coefficients(session, second_id)[product_id]
        assert first_coeff == DEFAULT_COEFFICIENT
        assert second_coeff > DEFAULT_COEFFICIENT
        ops_after = session.scalar(
            select(func.count()).select_from(Operation).where(
                Operation.store_id == first_id
            )
        )
        events_after = session.scalar(
            select(func.count()).select_from(GameEvent).where(
                GameEvent.store_id == first_id
            )
        )
        stock = session.scalar(
            select(Inventory).where(
                Inventory.store_id == first_id,
                Inventory.product_id == product_id,
            )
        )
        clock = session.scalar(
            select(GameState).where(GameState.store_id == first_id)
        )
        assert ops_after == ops_before
        assert events_after == events_before
        assert stock.quantity == qty
        assert stock.purchase_price == purchase_price
        assert stock.selling_price == selling_price
        assert clock.day_number == day_before
        assert session.get(Store, first_id).cash_balance == first_cash
        apply_demand_adaptation(session, first_id, 3)
        session.commit()
        assert load_coefficients(session, first_id)[product_id] > DEFAULT_COEFFICIENT

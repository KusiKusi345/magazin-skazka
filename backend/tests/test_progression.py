from decimal import Decimal

from sqlalchemy import func, select, text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import GameState, Inventory, Operation, Store
from app.services.economy import create_store, purchase
from tests.conftest import TEST_DB_NAME
from tests.test_game_advance import add_product, open_db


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


def seed_store(session, capital="20000.00", day=1):
    require_test_db(session)
    store = create_store(session, "Ларёк развития", Decimal(capital))
    product = add_product(session, "Пряник")
    session.add(
        GameState(
            store_id=store.id,
            day_number=day,
            minute_of_day=480,
            total_minutes=0,
        )
    )
    session.commit()
    session.refresh(store)
    return store, product


def add_sale_history(session, store_id, count, revenue="400.00"):
    amount = Decimal(revenue)
    for _ in range(count):
        session.add(
            Operation(
                store_id=store_id,
                operation_type="sale",
                cash_delta=amount,
                owner_cash_delta=Decimal("0.00"),
                revenue=amount,
                cost_of_goods=Decimal("0.00"),
                expense=Decimal("0.00"),
                profit=amount,
                description="Тестовая продажа",
            )
        )
    session.commit()


def ready_for_store(session, capital="20000.00"):
    store, product = seed_store(session, capital=capital, day=5)
    add_sale_history(session, store.id, 30, "400.00")
    return store, product


def test_get_progression(db_factory):
    session = db_factory()
    try:
        store, _product = seed_store(session)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.get(f"/api/stores/{store_id}/progression")
        assert response.status_code == 200
        payload = response.json()
        assert payload["stage"] == "kiosk"
        assert payload["next_stage"] == "store"
        assert payload["can_upgrade"] is False
        assert payload["upgrade_cost"] == "2000.00"
        assert payload["assortment_limit"] == 10
        assert payload["automation_limit"] == 3
        keys = {item["key"] for item in payload["requirements"]}
        assert keys == {"revenue", "game_days", "sales_count", "cash"}
    finally:
        close_client()


def test_blocks_missing_revenue(db_factory):
    session = db_factory()
    try:
        store, _product = seed_store(session, day=5)
        add_sale_history(session, store.id, 30, "1.00")
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(f"/api/stores/{store_id}/progression").json()
        assert payload["can_upgrade"] is False
        upgrade = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert upgrade.status_code == 400
        assert "выручки" in upgrade.json()["detail"]
    finally:
        close_client()


def test_blocks_missing_game_days(db_factory):
    session = db_factory()
    try:
        store, _product = seed_store(session, day=1)
        add_sale_history(session, store.id, 30, "400.00")
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        upgrade = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert upgrade.status_code == 400
        assert "игровых дней" in upgrade.json()["detail"]
    finally:
        close_client()


def test_blocks_missing_sales(db_factory):
    session = db_factory()
    try:
        store, _product = seed_store(session, day=5)
        add_sale_history(session, store.id, 29, "400.00")
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        upgrade = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert upgrade.status_code == 400
        assert "продаж" in upgrade.json()["detail"]
    finally:
        close_client()


def test_blocks_insufficient_funds(db_factory):
    session = db_factory()
    try:
        store, _product = ready_for_store(session, capital="1500.00")
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        upgrade = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert upgrade.status_code == 400
        assert "денег" in upgrade.json()["detail"]
        store = client.get("/api/stores").json()
        row = next(item for item in store if item["id"] == store_id)
        assert row["stage"] == "kiosk"
        assert row["cash_balance"] == "1500.00"
    finally:
        close_client()


def test_successful_upgrade_to_store(db_factory):
    session = db_factory()
    try:
        store, _product = ready_for_store(session)
        store_id = store.id
        cash_before = session.get(Store, store_id).cash_balance
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert response.status_code == 200
        payload = response.json()
        assert payload["stage"] == "store"
        assert payload["next_stage"] == "chain"
        assert payload["automation_limit"] == 20
        expenses = client.get(f"/api/stores/{store_id}/operations").json()
        upgrades = [
            item for item in expenses
            if item["description"] == "Улучшение до полноценного магазина"
        ]
        assert len(upgrades) == 1
        assert upgrades[0]["operation_type"] == "expense"
        assert upgrades[0]["expense"] == "2000.00"
        assert upgrades[0]["cost_of_goods"] == "0.00"
        assert upgrades[0]["cash_delta"] == "-2000.00"
        row = next(
            item for item in client.get("/api/stores").json()
            if item["id"] == store_id
        )
        assert row["cash_balance"] == str(cash_before - Decimal("2000.00"))
    finally:
        close_client()


def test_successful_upgrade_to_chain(db_factory):
    session = db_factory()
    try:
        store, _product = seed_store(session, capital="30000.00", day=15)
        store.stage = "store"
        session.commit()
        add_sale_history(session, store.id, 150, "700.00")
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert response.status_code == 200
        assert response.json()["stage"] == "chain"
        assert response.json()["next_stage"] is None
    finally:
        close_client()


def test_repeat_upgrade_is_rejected_and_not_charged_twice(db_factory):
    session = db_factory()
    try:
        store, _product = ready_for_store(session)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        first = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert first.status_code == 200
        cash_after = next(
            item for item in client.get("/api/stores").json()
            if item["id"] == store_id
        )["cash_balance"]
        second = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert second.status_code == 400
        cash_again = next(
            item for item in client.get("/api/stores").json()
            if item["id"] == store_id
        )["cash_balance"]
        assert cash_again == cash_after
        expenses = [
            item for item in client.get(
                f"/api/stores/{store_id}/operations"
            ).json()
            if item["operation_type"] == "expense"
        ]
        assert len(expenses) == 1
    finally:
        close_client()


def test_inactive_store_cannot_upgrade(db_factory):
    session = db_factory()
    try:
        store, _product = ready_for_store(session)
        store.is_active = False
        session.commit()
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.post(f"/api/stores/{store_id}/progression/upgrade")
        assert response.status_code == 400
        assert "неактивен" in response.json()["detail"]
    finally:
        close_client()


def test_foreign_store_not_found(db_factory):
    client = open_client(db_factory)
    try:
        missing = client.get("/api/stores/999/progression")
        assert missing.status_code == 404
        upgrade = client.post("/api/stores/999/progression/upgrade")
        assert upgrade.status_code == 404
    finally:
        close_client()


def test_branch_store_only_from_chain(db_factory):
    session = db_factory()
    try:
        kiosk, _product = seed_store(session)
        chain, _other = seed_store(session, capital="5000.00")
        chain.stage = "chain"
        session.commit()
        kiosk_id = kiosk.id
        chain_id = chain.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        denied = client.post(
            "/api/stores",
            json={
                "name": "Филиал",
                "initial_capital": "1000.00",
                "parent_store_id": kiosk_id,
            },
        )
        assert denied.status_code == 400
        created = client.post(
            "/api/stores",
            json={
                "name": "Филиал сети",
                "initial_capital": "1000.00",
                "parent_store_id": chain_id,
            },
        )
        assert created.status_code == 201
        assert created.json()["parent_store_id"] == chain_id
        assert created.json()["stage"] == "kiosk"
        assert created.json()["cash_balance"] == "1000.00"
    finally:
        close_client()


def test_stores_keep_separate_cash_and_stock(db_factory):
    session = db_factory()
    try:
        first, product = seed_store(session, capital="5000.00")
        second = create_store(session, "Вторая точка", Decimal("800.00"))
        purchase(session, first.id, product.id, 4)
        first_id = first.id
        second_id = second.id
        product_id = product.id
    finally:
        session.close()

    with open_db(db_factory) as session:
        first_cash = session.get(Store, first_id).cash_balance
        second_cash = session.get(Store, second_id).cash_balance
        first_stock = session.scalar(
            select(func.coalesce(func.sum(Inventory.quantity), 0)).where(
                Inventory.store_id == first_id
            )
        )
        second_stock = session.scalar(
            select(func.coalesce(func.sum(Inventory.quantity), 0)).where(
                Inventory.store_id == second_id
            )
        )
        first_ops = session.scalar(
            select(func.count()).select_from(Operation).where(
                Operation.store_id == first_id
            )
        )
        second_ops = session.scalar(
            select(func.count()).select_from(Operation).where(
                Operation.store_id == second_id
            )
        )

    assert first_cash != second_cash
    assert int(first_stock) == 4
    assert int(second_stock) == 0
    assert first_ops >= 2
    assert second_ops == 1
    assert product_id

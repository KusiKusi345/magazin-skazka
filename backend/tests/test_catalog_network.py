from decimal import Decimal

from sqlalchemy import select, text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import Inventory, Operation
from app.services.economy import create_store, purchase, sell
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


def test_create_and_edit_product(db_factory):
    client = open_client(db_factory)
    try:
        store = client.post(
            "/api/stores",
            json={"name": "Лавка чая", "initial_capital": "2000.00"},
        ).json()
        created = client.post(
            "/api/products",
            params={"store_id": store["id"]},
            json={
                "name": "Чай лесной",
                "category": "Напитки",
                "description": "Горный сбор",
                "purchase_price": "12.00",
                "selling_price": "20.00",
            },
        )
        assert created.status_code == 201
        product_id = created.json()["id"]
        assert created.json()["description"] == "Горный сбор"
        assert created.json()["quantity"] == 0
        assert created.json()["purchase_price"] == "12.00"
        stock = client.get(f"/api/stores/{store['id']}/inventory").json()
        assert len(stock) == 1
        assert stock[0]["purchase_price"] == "12.00"
        assert stock[0]["selling_price"] == "20.00"
        assert stock[0]["quantity"] == 0
        updated = client.patch(
            f"/api/products/{product_id}",
            params={"store_id": store["id"]},
            json={
                "name": "Чай горный",
                "category": "Травы",
                "purchase_price": "15.00",
                "selling_price": "25.00",
            },
        )
        assert updated.status_code == 200
        payload = updated.json()
        assert payload["name"] == "Чай горный"
        assert payload["category"] == "Травы"
        assert payload["purchase_price"] == "15.00"
        assert payload["selling_price"] == "25.00"
        catalog = client.get("/api/products").json()
        assert catalog[0]["purchase_price"] == "12.00"
        assert catalog[0]["selling_price"] == "20.00"
        store_view = client.get(
            "/api/products",
            params={"store_id": store["id"]},
        ).json()
        assert store_view[0]["purchase_price"] == "15.00"
        assert store_view[0]["selling_price"] == "25.00"
        named = client.patch(
            f"/api/products/{product_id}",
            json={"name": "Чай горный отборный"},
        )
        assert named.status_code == 200
        assert named.json()["name"] == "Чай горный отборный"
        assert named.json()["purchase_price"] == "12.00"
        forbidden = client.patch(
            f"/api/products/{product_id}",
            json={"selling_price": "30.00"},
        )
        assert forbidden.status_code == 400
    finally:
        close_client()


def test_price_change_does_not_rewrite_old_sale(db_factory):
    session = db_factory()
    try:
        store = create_store(session, "Лавка цен", Decimal("3000.00"))
        product = add_product(session, "Сыр")
        purchase(session, store.id, product.id, 5)
        sale = sell(session, store.id, product.id, 1)
        sale_id = sale.id
        old_price = sale.items[0].unit_price
        product_id = product.id
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        client.patch(
            f"/api/products/{product_id}",
            params={"store_id": store_id},
            json={"selling_price": "999.00"},
        )
        operations = client.get(f"/api/stores/{store_id}/operations").json()
        sale_row = next(item for item in operations if item["id"] == sale_id)
        assert sale_row["items"][0]["unit_price"] == str(old_price)
        assert sale_row["items"][0]["unit_price"] != "999.00"
    finally:
        close_client()


def test_product_search_and_category_filter(db_factory):
    client = open_client(db_factory)
    try:
        client.post(
            "/api/products",
            json={
                "name": "Мёд липовый",
                "category": "Сладости",
                "purchase_price": "10.00",
                "selling_price": "18.00",
            },
        )
        client.post(
            "/api/products",
            json={
                "name": "Хлеб ржаной",
                "category": "Выпечка",
                "purchase_price": "8.00",
                "selling_price": "14.00",
            },
        )
        search = client.get("/api/products", params={"q": "Мёд"}).json()
        assert len(search) == 1
        assert search[0]["name"] == "Мёд липовый"
        filtered = client.get(
            "/api/products",
            params={"category": "Выпечка"},
        ).json()
        assert len(filtered) == 1
        assert filtered[0]["name"] == "Хлеб ржаной"
        ordered = client.get(
            "/api/products",
            params={"sort_by": "selling_price", "sort_dir": "desc"},
        ).json()
        assert ordered[0]["selling_price"] == "18.00"
    finally:
        close_client()


def test_inventory_is_isolated_between_stores(db_factory):
    session = db_factory()
    try:
        first = create_store(session, "Первая", Decimal("4000.00"))
        second = create_store(session, "Вторая", Decimal("4000.00"))
        product = add_product(session, "Мука")
        purchase(session, first.id, product.id, 7)
        first_id = first.id
        second_id = second.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        first_stock = client.get(f"/api/stores/{first_id}/inventory").json()
        second_stock = client.get(f"/api/stores/{second_id}/inventory").json()
        assert first_stock[0]["quantity"] == 7
        assert first_stock[0]["stock_value"] == "350.00"
        assert second_stock == []
        catalog = client.get(
            "/api/products",
            params={"store_id": second_id},
        ).json()
        row = next(item for item in catalog if item["id"] == product_id)
        assert row["quantity"] == 0
    finally:
        close_client()


def test_store_switch_loads_own_finance(db_factory):
    session = db_factory()
    try:
        first = create_store(session, "Касса А", Decimal("1111.00"))
        second = create_store(session, "Касса Б", Decimal("2222.00"))
        first_id = first.id
        second_id = second.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        one = client.get(f"/api/stores/{first_id}/finance").json()
        two = client.get(f"/api/stores/{second_id}/finance").json()
        assert one["cash_balance"] == "1111.00"
        assert two["cash_balance"] == "2222.00"
        assert one["store_id"] == first_id
        assert two["store_id"] == second_id
    finally:
        close_client()


def test_network_summary_does_not_double_count(db_factory):
    session = db_factory()
    try:
        hq = create_store(session, "Головной", Decimal("5000.00"))
        hq.stage = "chain"
        session.commit()
        branch = create_store(
            session,
            "Филиал",
            Decimal("1000.00"),
            parent_store_id=hq.id,
        )
        product = add_product(session, "Пирог")
        purchase(session, hq.id, product.id, 2)
        purchase(session, branch.id, product.id, 1)
        sell(session, hq.id, product.id, 1)
        hq_id = hq.id
        branch_id = branch.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        summary = client.get(f"/api/stores/{hq_id}/network/finance").json()
        assert set(summary["store_ids"]) == {hq_id, branch_id}
        assert summary["cash_balance"] == "5930.00"
        assert summary["revenue"] == "80.00"
        hq_finance = client.get(f"/api/stores/{hq_id}/finance").json()
        branch_finance = client.get(f"/api/stores/{branch_id}/finance").json()
        assert summary["revenue"] == str(
            Decimal(hq_finance["revenue"]) + Decimal(branch_finance["revenue"])
        )
        assert len(summary["branches"]) == 2
        assert summary["net_profit"] == str(
            Decimal(hq_finance["net_profit"]) + Decimal(branch_finance["net_profit"])
        )
        names = {item["name"] for item in summary["branches"]}
        assert names == {"Головной", "Филиал"}
    finally:
        close_client()


def test_store_prices_do_not_leak_to_other_branch(db_factory):
    session = db_factory()
    try:
        first = create_store(session, "Цена А", Decimal("5000.00"))
        second = create_store(session, "Цена Б", Decimal("5000.00"))
        product = add_product(session, "Молоко")
        purchase(session, first.id, product.id, 2)
        purchase(session, second.id, product.id, 2)
        first_id = first.id
        second_id = second.id
        product_id = product.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        changed = client.patch(
            f"/api/products/{product_id}",
            params={"store_id": first_id},
            json={"selling_price": "120.00", "purchase_price": "40.00"},
        )
        assert changed.status_code == 200
        first_stock = client.get(f"/api/stores/{first_id}/inventory").json()
        second_stock = client.get(f"/api/stores/{second_id}/inventory").json()
        assert first_stock[0]["selling_price"] == "120.00"
        assert first_stock[0]["purchase_price"] == "40.00"
        assert second_stock[0]["selling_price"] == "80.00"
        assert second_stock[0]["purchase_price"] == "50.00"
        sale = client.post(
            f"/api/stores/{second_id}/sales",
            json={"product_id": product_id, "quantity": 1},
        ).json()
        assert sale["items"][0]["unit_price"] == "80.00"
        first_ops = client.get(f"/api/stores/{first_id}/operations").json()
        assert all(
            item["items"][0]["unit_price"] != "120.00"
            for item in first_ops
            if item["operation_type"] == "sale"
        )
    finally:
        close_client()


def test_foreign_store_is_not_found(db_factory):
    client = open_client(db_factory)
    try:
        assert client.get("/api/stores/999").status_code == 404
        assert client.get("/api/stores/999/inventory").status_code == 404
        assert client.get("/api/stores/999/finance").status_code == 404
        assert client.get("/api/stores/999/demand").status_code == 404
        assert client.get("/api/products", params={"store_id": 999}).status_code == 404
    finally:
        close_client()


def test_branch_data_stays_on_own_store(db_factory):
    session = db_factory()
    try:
        hq = create_store(session, "Сеть", Decimal("8000.00"))
        hq.stage = "chain"
        session.commit()
        branch = create_store(
            session,
            "Точка",
            Decimal("2000.00"),
            parent_store_id=hq.id,
        )
        product = add_product(session, "Варенье")
        purchase(session, branch.id, product.id, 3)
        hq_id = hq.id
        branch_id = branch.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        hq_inv = client.get(f"/api/stores/{hq_id}/inventory").json()
        br_inv = client.get(f"/api/stores/{branch_id}/inventory").json()
        assert hq_inv == []
        assert br_inv[0]["quantity"] == 3
        hq_ops = client.get(f"/api/stores/{hq_id}/operations").json()
        br_ops = client.get(f"/api/stores/{branch_id}/operations").json()
        assert all(item["store_id"] == hq_id for item in hq_ops)
        assert all(item["store_id"] == branch_id for item in br_ops)
        assert any(item["operation_type"] == "purchase" for item in br_ops)
        assert all(item["operation_type"] != "purchase" for item in hq_ops)
    finally:
        close_client()

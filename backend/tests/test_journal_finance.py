from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import Operation, OperationItem, Product
from app.services.economy import create_store, purchase, sell, withdraw
from tests.conftest import TEST_DB_NAME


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


def seed_catalog(session):
    require_test_db(session)
    store = create_store(session, "Лавка сверки", Decimal("1000.00"))
    bread = Product(
        name="Хлеб ржаной",
        category="Еда",
        purchase_price=Decimal("10.00"),
        selling_price=Decimal("20.00"),
    )
    milk = Product(
        name="Молоко цельное",
        category="Еда",
        purchase_price=Decimal("15.00"),
        selling_price=Decimal("25.00"),
    )
    session.add_all([bread, milk])
    session.commit()
    session.refresh(bread)
    session.refresh(milk)
    return store, bread, milk


def test_operation_api_includes_created_at_and_money_fields(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 4)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        response = client.get(f"/api/stores/{store_id}/operations")
        assert response.status_code == 200
        payload = response.json()
        assert payload
        purchase_row = next(
            item for item in payload if item["operation_type"] == "purchase"
        )
        for field in (
            "created_at",
            "operation_type",
            "description",
            "revenue",
            "cost_of_goods",
            "expense",
            "profit",
            "cash_delta",
            "owner_cash_delta",
            "items",
        ):
            assert field in purchase_row

        assert purchase_row["created_at"]
        assert purchase_row["cash_delta"] == "-40.00"
        assert purchase_row["revenue"] == "0.00"
        item = purchase_row["items"][0]
        assert item["product_name"] == "Хлеб ржаной"
        assert item["quantity"] == 4
        assert item["unit_price"] == "10.00"
        assert item["line_total"] == "40.00"
    finally:
        close_client()


def test_operation_returns_multiple_line_items(db_factory):
    session = db_factory()
    try:
        store, bread, milk = seed_catalog(session)
        operation = purchase(session, store.id, bread.id, 2)
        session.add(
            OperationItem(
                operation_id=operation.id,
                product_id=milk.id,
                product_name=milk.name,
                quantity=3,
                stock_delta=3,
                unit_price=Decimal("15.00"),
                unit_cost=Decimal("15.00"),
                line_total=Decimal("45.00"),
            )
        )
        session.commit()
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(f"/api/stores/{store_id}/operations").json()
        purchase_row = next(
            item for item in payload if item["operation_type"] == "purchase"
        )
        names = [item["product_name"] for item in purchase_row["items"]]
        assert names == ["Хлеб ржаной", "Молоко цельное"]
        assert purchase_row["items"][1]["quantity"] == 3
        assert purchase_row["items"][1]["line_total"] == "45.00"
    finally:
        close_client()


def test_search_by_description(db_factory):
    session = db_factory()
    try:
        store, bread, milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 1)
        purchase(session, store.id, milk.id, 1)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/operations",
            params={"q": "Молоко цельное"},
        ).json()
        types = {item["operation_type"] for item in payload}
        assert types == {"purchase"}
        assert all(
            "Молоко" in (item["description"] or "")
            or any("Молоко" in line["product_name"] for line in item["items"])
            for item in payload
        )
        assert len(payload) == 1
    finally:
        close_client()


def test_search_by_product_name(db_factory):
    session = db_factory()
    try:
        store, bread, milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 2)
        purchase(session, store.id, milk.id, 2)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/operations",
            params={"q": "ржаной"},
        ).json()
        assert len(payload) == 1
        assert payload[0]["items"][0]["product_name"] == "Хлеб ржаной"
    finally:
        close_client()


def test_filter_by_operation_type(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 5)
        sell(session, store.id, bread.id, 2)
        withdraw(session, store.id, Decimal("30.00"))
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/operations",
            params={"operation_type": "withdrawal"},
        ).json()
        assert len(payload) == 1
        assert payload[0]["operation_type"] == "withdrawal"
        assert payload[0]["owner_cash_delta"] == "30.00"
        assert payload[0]["expense"] == "0.00"
        assert payload[0]["profit"] == "0.00"
    finally:
        close_client()


def test_filter_by_date_range(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        first = purchase(session, store.id, bread.id, 1)
        second = purchase(session, store.id, bread.id, 1)
        first.created_at = datetime(2024, 1, 10, 12, 0, tzinfo=timezone.utc)
        second.created_at = datetime(2024, 3, 10, 12, 0, tzinfo=timezone.utc)
        session.commit()
        store_id = store.id
        first_id = first.id
        second_id = second.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/operations",
            params={"date_from": "2024-03-01", "date_to": "2024-03-31"},
        ).json()
        ids = {item["id"] for item in payload}
        assert second_id in ids
        assert first_id not in ids
        assert all(item["operation_type"] != "initial_capital" for item in payload)
    finally:
        close_client()


def test_reset_filters_returns_full_journal(db_factory):
    session = db_factory()
    try:
        store, bread, milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 1)
        purchase(session, store.id, milk.id, 1)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        filtered = client.get(
            f"/api/stores/{store_id}/operations",
            params={"q": "Хлеб", "operation_type": "purchase"},
        ).json()
        reset = client.get(f"/api/stores/{store_id}/operations").json()
        assert len(filtered) == 1
        types = {item["operation_type"] for item in reset}
        assert types == {"initial_capital", "purchase"}
        assert len(reset) == 3
    finally:
        close_client()


def test_cash_reconciliation_matches_operations(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 10)
        sell(session, store.id, bread.id, 3)
        withdraw(session, store.id, Decimal("50.00"))
        session.refresh(store)
        expected_cash = store.cash_balance
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/cash-reconciliation"
        ).json()
        assert payload["current_cash"] == str(expected_cash)
        assert payload["initial_capital"] == "1000.00"
        assert payload["calculated_cash"] == str(expected_cash)
        assert payload["difference"] == "0.00"
        assert payload["is_balanced"] is True
        assert payload["status_label"] == "Сходится"
        # 1000 - 100 purchase + 60 sale - 50 withdraw
        assert payload["calculated_cash"] == "910.00"
    finally:
        close_client()


def test_withdrawal_is_not_an_expense(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 10)
        sell(session, store.id, bread.id, 4)
        withdraw(session, store.id, Decimal("40.00"))
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        finance = client.get(f"/api/stores/{store_id}/finance").json()
        assert finance["expenses"] == "0.00"
        assert finance["owner_withdrawals"] == "40.00"
        assert finance["revenue"] == "80.00"
        assert finance["cost_of_goods"] == "40.00"
        assert finance["gross_profit"] == "40.00"
        assert finance["net_profit"] == "40.00"
        assert finance["purchases_total"] == "100.00"
        withdrawal = client.get(
            f"/api/stores/{store_id}/operations",
            params={"operation_type": "withdrawal"},
        ).json()[0]
        assert withdrawal["expense"] == "0.00"
        assert withdrawal["owner_cash_delta"] == "40.00"
        assert withdrawal["cash_delta"] == "-40.00"
    finally:
        close_client()


def test_finance_summary_fields_and_calendar_period(db_factory):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 2)
        sell(session, store.id, bread.id, 1)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        finance = client.get(f"/api/stores/{store_id}/finance").json()
        assert finance["period_kind"] == "all_history"
        assert "не игровые дни" in finance["period_label"]
        assert finance["revenue"] == "20.00"
        assert finance["cost_of_goods"] == "10.00"
        assert finance["gross_profit"] == "10.00"
        assert finance["net_profit"] == "10.00"
        assert finance["cash_balance"] == "1000.00"
        ranged = client.get(
            f"/api/stores/{store_id}/finance",
            params={"date_from": "1999-01-01", "date_to": "1999-01-02"},
        ).json()
        assert ranged["period_kind"] == "calendar_utc"
        assert ranged["operations_count"] == 0
        assert ranged["revenue"] == "0.00"
        assert ranged["cash_balance"] == "1000.00"
    finally:
        close_client()


def test_journal_filters_do_not_change_reconciliation(db_factory):
    session = db_factory()
    try:
        store, bread, milk = seed_catalog(session)
        purchase(session, store.id, bread.id, 5)
        purchase(session, store.id, milk.id, 2)
        sell(session, store.id, bread.id, 1)
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        full = client.get(
            f"/api/stores/{store_id}/cash-reconciliation"
        ).json()
        client.get(
            f"/api/stores/{store_id}/operations",
            params={"q": "Хлеб", "operation_type": "sale"},
        )
        after_filter = client.get(
            f"/api/stores/{store_id}/cash-reconciliation"
        ).json()
        assert after_filter == full
        assert after_filter["operations_count"] == 4
        assert after_filter["is_balanced"] is True
    finally:
        close_client()


def test_utc_date_filter_includes_start_and_excludes_next_midnight(
    db_factory,
):
    session = db_factory()
    try:
        store, bread, _milk = seed_catalog(session)
        at_start = purchase(session, store.id, bread.id, 1)
        before_end = purchase(session, store.id, bread.id, 1)
        at_next_midnight = purchase(session, store.id, bread.id, 1)

        date_from = datetime(2024, 3, 10, tzinfo=timezone.utc)
        date_to_end = datetime(2024, 3, 13, tzinfo=timezone.utc)

        at_start.created_at = date_from
        before_end.created_at = date_to_end - timedelta(microseconds=1)
        at_next_midnight.created_at = date_to_end
        session.commit()

        store_id = store.id
        start_id = at_start.id
        before_end_id = before_end.id
        next_midnight_id = at_next_midnight.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        payload = client.get(
            f"/api/stores/{store_id}/operations",
            params={"date_from": "2024-03-10", "date_to": "2024-03-12"},
        ).json()
        ids = {item["id"] for item in payload}
        assert start_id in ids
        assert before_end_id in ids
        assert next_midnight_id not in ids
    finally:
        close_client()


from decimal import Decimal

from sqlalchemy import func, select, text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import AutomationEvent, GameEvent, GameState, Operation
from tests.conftest import TEST_DB_NAME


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


def test_multi_day_simulation_keeps_ledgers_consistent(db_factory):
    client = open_client(db_factory)
    try:
        store = client.post(
            "/api/stores",
            json={"name": "Симуляция дней", "initial_capital": "20000.00"},
        ).json()
        store_id = store["id"]
        product = client.post(
            "/api/products",
            params={"store_id": store_id},
            json={
                "name": "Хлеб симуляции",
                "category": "Выпечка",
                "purchase_price": "10.00",
                "selling_price": "18.00",
            },
        ).json()
        buy = client.post(
            f"/api/stores/{store_id}/purchases",
            json={"product_id": product["id"], "quantity": 40},
        )
        assert buy.status_code == 201
        rule = client.post(
            f"/api/stores/{store_id}/automation/rules",
            json={
                "product_id": product["id"],
                "min_quantity": 8,
                "reorder_quantity": 15,
                "is_active": True,
            },
        )
        assert rule.status_code == 201

        created_clock = client.post(f"/api/stores/{store_id}/game")
        assert created_clock.status_code == 201

        clock = client.get(f"/api/stores/{store_id}/game")
        assert clock.status_code == 200
        assert clock.json()["current_time"] == "08:00"

        advanced = client.post(
            f"/api/stores/{store_id}/game/advance",
            json={"minutes": 7200},
        )
        assert advanced.status_code == 200
        body = advanced.json()
        assert body["day_number"] == 6
        assert body["total_minutes"] == 7200

        recon = client.get(f"/api/stores/{store_id}/cash-reconciliation").json()
        finance = client.get(f"/api/stores/{store_id}/finance").json()
        assert recon["is_balanced"] is True
        assert recon["current_cash"] == finance["cash_balance"]
        assert Decimal(finance["cash_balance"]) >= 0
        assert Decimal(finance["expenses"]) > 0
        assert Decimal(finance["owner_withdrawals"]) == 0

        taken = client.post(
            f"/api/stores/{store_id}/withdrawals",
            json={"amount": "50.00"},
        )
        assert taken.status_code == 201
        back = client.post(
            f"/api/stores/{store_id}/deposits",
            json={"amount": "20.00"},
        )
        assert back.status_code == 201
        finance_after = client.get(f"/api/stores/{store_id}/finance").json()
        assert finance_after["revenue"] == finance["revenue"]
        assert finance_after["net_profit"] == finance["net_profit"]
        assert finance_after["owner_withdrawals"] == "50.00"
        assert finance_after["owner_deposits"] == "20.00"

        wallet = client.get("/api/owner/wallet").json()
        assert wallet["cash_balance"] == "30.00"
        assert wallet["is_balanced"] is True

        reset = client.post(f"/api/stores/{store_id}/demand/reset")
        assert reset.status_code == 200
        assert all(
            item["coefficient"] == "1.00" for item in reset.json()["items"]
        )

        saved_cash = finance_after["cash_balance"]
        saved_day = body["day_number"]
    finally:
        close_client()

    client = open_client(db_factory)
    try:
        again = client.get(f"/api/stores/{store_id}/finance").json()
        clock = client.get(f"/api/stores/{store_id}/game").json()
        wallet = client.get("/api/owner/wallet").json()
        recon = client.get(f"/api/stores/{store_id}/cash-reconciliation").json()
        assert again["cash_balance"] == saved_cash
        assert clock["day_number"] == saved_day
        assert wallet["cash_balance"] == "30.00"
        assert recon["is_balanced"] is True
    finally:
        close_client()

    session = db_factory()
    try:
        require_test_db(session)
        expense_days = session.scalars(
            select(Operation.description).where(
                Operation.store_id == store_id,
                Operation.operation_type == "expense",
            )
        ).all()
        assert len(expense_days) == 15
        purchases = session.scalars(
            select(AutomationEvent.game_day).where(
                AutomationEvent.store_id == store_id,
                AutomationEvent.event_type == "purchase_completed",
            )
        ).all()
        assert len(purchases) == len(set(purchases))
        clock = session.scalar(select(GameState).where(GameState.store_id == store_id))
        events = session.scalar(
            select(func.count()).select_from(GameEvent).where(
                GameEvent.store_id == store_id
            )
        )
        assert clock.last_expense_day >= 1
        assert events >= 0
    finally:
        session.close()

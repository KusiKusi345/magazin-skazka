from decimal import Decimal

from sqlalchemy import text
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.models import OwnerWallet, Store
from app.services.economy import create_store, deposit_from_wallet, purchase, sell, withdraw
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


def test_withdraw_moves_cash_to_shared_wallet(db_factory):
    session = db_factory()
    try:
        first = create_store(session, "Касса А", Decimal("1000.00"))
        second = create_store(session, "Касса Б", Decimal("500.00"))
        withdraw(session, first.id, Decimal("200.00"))
        withdraw(session, second.id, Decimal("50.00"))
        first_id = first.id
        second_id = second.id
    finally:
        session.close()

    with open_db(db_factory) as session:
        require_test_db(session)
        wallet = session.get(OwnerWallet, 1)
        first = session.get(Store, first_id)
        second = session.get(Store, second_id)
        assert wallet.cash_balance == Decimal("250.00")
        assert first.cash_balance == Decimal("800.00")
        assert second.cash_balance == Decimal("450.00")

    client = open_client(db_factory)
    try:
        wallet = client.get("/api/owner/wallet").json()
        assert wallet["cash_balance"] == "250.00"
        assert wallet["is_balanced"] is True
        finance = client.get(f"/api/stores/{first_id}/finance").json()
        assert finance["owner_withdrawals"] == "200.00"
        assert finance["expenses"] == "0.00"
        assert finance["net_profit"] == "0.00"
        assert finance["revenue"] == "0.00"
    finally:
        close_client()


def test_deposit_from_wallet_is_not_revenue(db_factory):
    session = db_factory()
    try:
        store = create_store(session, "Лавка", Decimal("400.00"))
        withdraw(session, store.id, Decimal("100.00"))
        deposit_from_wallet(session, store.id, Decimal("40.00"))
        store_id = store.id
        cash = store.cash_balance
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        wallet = client.get("/api/owner/wallet").json()
        assert wallet["cash_balance"] == "60.00"
        finance = client.get(f"/api/stores/{store_id}/finance").json()
        assert finance["cash_balance"] == str(cash)
        assert finance["cash_balance"] == "340.00"
        assert finance["revenue"] == "0.00"
        assert finance["owner_deposits"] == "40.00"
        assert finance["owner_withdrawals"] == "100.00"
        assert finance["net_profit"] == "0.00"
        recon = client.get(f"/api/stores/{store_id}/cash-reconciliation").json()
        assert recon["is_balanced"] is True
        assert recon["calculated_cash"] == "340.00"
        deposit = client.get(
            f"/api/stores/{store_id}/operations",
            params={"operation_type": "owner_deposit"},
        ).json()[0]
        assert deposit["revenue"] == "0.00"
        assert deposit["expense"] == "0.00"
        assert deposit["profit"] == "0.00"
        assert deposit["cash_delta"] == "40.00"
        assert deposit["owner_cash_delta"] == "-40.00"
    finally:
        close_client()


def test_cannot_overdraw_store_or_wallet(db_factory):
    client = open_client(db_factory)
    try:
        store = client.post(
            "/api/stores",
            json={"name": "Узкая касса", "initial_capital": "80.00"},
        ).json()
        too_much_cash = client.post(
            f"/api/stores/{store['id']}/withdrawals",
            json={"amount": "80.01"},
        )
        assert too_much_cash.status_code == 400
        client.post(
            f"/api/stores/{store['id']}/withdrawals",
            json={"amount": "30.00"},
        )
        too_much_wallet = client.post(
            f"/api/stores/{store['id']}/deposits",
            json={"amount": "30.01"},
        )
        assert too_much_wallet.status_code == 400
        assert "кошельке" in too_much_wallet.json()["detail"]
        zero = client.post(
            f"/api/stores/{store['id']}/deposits",
            json={"amount": "0"},
        )
        assert zero.status_code == 422
    finally:
        close_client()


def test_old_operations_are_not_rewritten_on_transfer(db_factory):
    session = db_factory()
    try:
        store = create_store(session, "История", Decimal("500.00"))
        product = add_product(session, "Хлеб")
        purchase(session, store.id, product.id, 2)
        sale = sell(session, store.id, product.id, 1)
        sale_id = sale.id
        old_revenue = sale.revenue
        old_unit = sale.items[0].unit_price
        store_id = store.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        client.post(
            f"/api/stores/{store_id}/withdrawals",
            json={"amount": "10.00"},
        )
        ops = client.get(f"/api/stores/{store_id}/operations").json()
        sale_row = next(item for item in ops if item["id"] == sale_id)
        assert sale_row["revenue"] == str(old_revenue)
        assert sale_row["items"][0]["unit_price"] == str(old_unit)
    finally:
        close_client()


def test_network_profit_ignores_wallet_transfers(db_factory):
    session = db_factory()
    try:
        hq = create_store(session, "Голова", Decimal("3000.00"))
        hq.stage = "chain"
        session.commit()
        branch = create_store(
            session,
            "Филиал",
            Decimal("1000.00"),
            parent_store_id=hq.id,
        )
        product = add_product(session, "Пирог")
        purchase(session, hq.id, product.id, 1)
        sell(session, hq.id, product.id, 1)
        withdraw(session, hq.id, Decimal("100.00"))
        deposit_from_wallet(session, branch.id, Decimal("40.00"))
        hq_id = hq.id
        branch_id = branch.id
    finally:
        session.close()

    client = open_client(db_factory)
    try:
        summary = client.get(f"/api/stores/{hq_id}/network/finance").json()
        hq_finance = client.get(f"/api/stores/{hq_id}/finance").json()
        branch_finance = client.get(f"/api/stores/{branch_id}/finance").json()
        assert summary["revenue"] == "80.00"
        assert summary["net_profit"] == hq_finance["net_profit"]
        assert Decimal(summary["cash_balance"]) == (
            Decimal(hq_finance["cash_balance"]) + Decimal(branch_finance["cash_balance"])
        )
        wallet = client.get("/api/owner/wallet").json()
        assert wallet["cash_balance"] == "60.00"
        transfers = client.get("/api/owner/wallet/transfers").json()
        types = {item["operation_type"] for item in transfers}
        assert types == {"withdrawal", "owner_deposit"}
        assert all(item["revenue"] == "0.00" for item in transfers)
        assert all(item["profit"] == "0.00" for item in transfers)
        assert {item["store_id"] for item in transfers} == {hq_id, branch_id}
    finally:
        close_client()

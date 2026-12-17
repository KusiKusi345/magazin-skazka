from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Inventory, Product, Store
from app.models.automation import AutomationEvent, AutomationRule
from app.services.economy import _money, purchase


ZERO = Decimal("0.00")
PURCHASE_COMPLETED = "purchase_completed"
INSUFFICIENT_FUNDS = "insufficient_funds"


def _has_event(
    db: Session,
    rule_id: int,
    game_day: int,
    event_type: str,
) -> bool:
    return db.scalar(
        select(AutomationEvent.id).where(
            AutomationEvent.rule_id == rule_id,
            AutomationEvent.game_day == game_day,
            AutomationEvent.event_type == event_type,
        )
    ) is not None


def _add_event(
    db: Session,
    *,
    store_id: int,
    rule_id: int,
    product_id: int,
    game_day: int,
    event_type: str,
    stock_before: int,
    reorder_quantity: int,
    unit_price: Decimal,
    total_cost: Decimal,
    available_cash: Decimal,
    message: str,
    operation_id: int | None = None,
) -> AutomationEvent:
    event = AutomationEvent(
        store_id=store_id,
        rule_id=rule_id,
        product_id=product_id,
        game_day=game_day,
        event_type=event_type,
        stock_before=stock_before,
        reorder_quantity=reorder_quantity,
        unit_price=unit_price,
        total_cost=total_cost,
        available_cash=available_cash,
        operation_id=operation_id,
        message=message,
    )
    db.add(event)
    db.flush()
    return event


def apply_automation(db: Session, store_id: int, game_day: int) -> dict:
    """
    Проверяет активные правила магазина. Без собственного commit.
    """
    result = {
        "checked": 0,
        "purchases": 0,
        "skipped_funds": 0,
    }

    store = db.scalar(
        select(Store)
        .where(Store.id == store_id)
        .with_for_update()
    )

    if store is None or not store.is_active:
        return result

    rules = db.scalars(
        select(AutomationRule)
        .where(
            AutomationRule.store_id == store_id,
            AutomationRule.is_active.is_(True),
        )
        .order_by(AutomationRule.id)
        .with_for_update()
    ).all()

    for rule in rules:
        result["checked"] += 1

        product = db.get(Product, rule.product_id)
        if product is None or not product.is_active:
            continue

        inventory = db.scalar(
            select(Inventory)
            .where(
                Inventory.store_id == store_id,
                Inventory.product_id == rule.product_id,
            )
            .with_for_update()
        )
        stock_before = inventory.quantity if inventory else 0

        if stock_before > rule.min_quantity:
            continue

        if _has_event(db, rule.id, game_day, PURCHASE_COMPLETED):
            continue

        if inventory is None:
            unit_price = _money(product.purchase_price)
        else:
            unit_price = _money(inventory.purchase_price)
        total_cost = _money(unit_price * rule.reorder_quantity)
        available_cash = _money(store.cash_balance)

        if available_cash < total_cost:
            if not _has_event(db, rule.id, game_day, INSUFFICIENT_FUNDS):
                _add_event(
                    db,
                    store_id=store_id,
                    rule_id=rule.id,
                    product_id=product.id,
                    game_day=game_day,
                    event_type=INSUFFICIENT_FUNDS,
                    stock_before=stock_before,
                    reorder_quantity=rule.reorder_quantity,
                    unit_price=unit_price,
                    total_cost=total_cost,
                    available_cash=available_cash,
                    message=(
                        f"Недостаточно денег для автоматической закупки "
                        f"«{product.name}». Нужно: {total_cost}, "
                        f"в кассе: {available_cash}."
                    ),
                )
            result["skipped_funds"] += 1
            continue

        operation = purchase(
            db=db,
            store_id=store_id,
            product_id=product.id,
            quantity=rule.reorder_quantity,
            commit=False,
            description=(
                f"Автоматическая закупка товара «{product.name}»"
            ),
        )

        db.refresh(store)

        _add_event(
            db,
            store_id=store_id,
            rule_id=rule.id,
            product_id=product.id,
            game_day=game_day,
            event_type=PURCHASE_COMPLETED,
            stock_before=stock_before,
            reorder_quantity=rule.reorder_quantity,
            unit_price=unit_price,
            total_cost=total_cost,
            available_cash=available_cash,
            operation_id=operation.id,
            message=(
                f"Автоматическая закупка «{product.name}»: "
                f"{rule.reorder_quantity} шт. на {total_cost}."
            ),
        )
        result["purchases"] += 1

    return result


def touch_rule(rule: AutomationRule) -> None:
    rule.updated_at = datetime.now(timezone.utc)

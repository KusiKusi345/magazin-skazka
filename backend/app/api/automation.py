from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schema_errors import raise_if_missing_schema
from app.models import Store, Product, Inventory
from app.models.automation import AutomationEvent, AutomationRule
from app.schemas.automation import (
    AutomationEventOut,
    AutomationRuleCreate,
    AutomationRuleOut,
    AutomationRuleUpdate,
)
from app.services.automation import touch_rule


router = APIRouter(prefix="/api", tags=["Автоматизация"])


def _require_store(db: Session, store_id: int) -> Store:
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")
    return store


def _rule_out(db: Session, rule: AutomationRule) -> AutomationRuleOut:
    product = db.get(Product, rule.product_id)
    inventory = db.scalar(
        select(Inventory).where(
            Inventory.store_id == rule.store_id,
            Inventory.product_id == rule.product_id,
        )
    )
    return AutomationRuleOut(
        id=rule.id,
        store_id=rule.store_id,
        product_id=rule.product_id,
        product_name=product.name if product else "Товар удалён",
        purchase_price=(
            inventory.purchase_price
            if inventory is not None
            else (product.purchase_price if product else 0)
        ),
        current_quantity=inventory.quantity if inventory else 0,
        min_quantity=rule.min_quantity,
        reorder_quantity=rule.reorder_quantity,
        is_active=rule.is_active,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


def _event_out(db: Session, event: AutomationEvent) -> AutomationEventOut:
    product = db.get(Product, event.product_id)
    return AutomationEventOut(
        id=event.id,
        store_id=event.store_id,
        rule_id=event.rule_id,
        product_id=event.product_id,
        product_name=product.name if product else "Товар",
        game_day=event.game_day,
        event_type=event.event_type,
        stock_before=event.stock_before,
        reorder_quantity=event.reorder_quantity,
        unit_price=event.unit_price,
        total_cost=event.total_cost,
        available_cash=event.available_cash,
        operation_id=event.operation_id,
        message=event.message,
        created_at=event.created_at,
    )


def _owned_rule(
    db: Session,
    store_id: int,
    rule_id: int,
) -> AutomationRule:
    rule = db.get(AutomationRule, rule_id)
    if rule is None or rule.store_id != store_id:
        raise HTTPException(status_code=404, detail="Правило не найдено")
    return rule


@router.get(
    "/stores/{store_id}/automation/rules",
    response_model=list[AutomationRuleOut],
)
def list_automation_rules(
    store_id: int,
    db: Session = Depends(get_db),
):
    _require_store(db, store_id)
    try:
        rules = db.scalars(
            select(AutomationRule)
            .where(AutomationRule.store_id == store_id)
            .order_by(AutomationRule.id)
        ).all()
        return [_rule_out(db, rule) for rule in rules]
    except ProgrammingError as error:
        db.rollback()
        raise_if_missing_schema(
            error,
            "Автоматизация недоступна: в базе нет таблиц правил",
        )
        raise


@router.post(
    "/stores/{store_id}/automation/rules",
    response_model=AutomationRuleOut,
    status_code=201,
)
def create_automation_rule(
    store_id: int,
    data: AutomationRuleCreate,
    db: Session = Depends(get_db),
):
    store = _require_store(db, store_id)

    product = db.scalar(
        select(Product).where(
            Product.id == data.product_id,
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise HTTPException(
            status_code=400,
            detail="Товар не найден или неактивен",
        )

    from app.services.progression import (
        active_rules_count,
        automation_limit,
    )

    if data.is_active:
        limit = automation_limit(store.stage)
        if active_rules_count(db, store_id) >= limit:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"На стадии «{store.stage}» можно не больше "
                    f"{limit} активных правил"
                ),
            )

    rule = AutomationRule(
        store_id=store_id,
        product_id=data.product_id,
        min_quantity=data.min_quantity,
        reorder_quantity=data.reorder_quantity,
        is_active=data.is_active,
    )

    db.add(rule)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Правило для этого товара уже существует",
        )

    db.refresh(rule)
    return _rule_out(db, rule)


@router.patch(
    "/stores/{store_id}/automation/rules/{rule_id}",
    response_model=AutomationRuleOut,
)
def update_automation_rule(
    store_id: int,
    rule_id: int,
    data: AutomationRuleUpdate,
    db: Session = Depends(get_db),
):
    store = _require_store(db, store_id)
    rule = _owned_rule(db, store_id, rule_id)

    if data.min_quantity is not None:
        rule.min_quantity = data.min_quantity
    if data.reorder_quantity is not None:
        rule.reorder_quantity = data.reorder_quantity
    if data.is_active is not None:
        if data.is_active and not rule.is_active:
            from app.services.progression import (
                active_rules_count,
                automation_limit,
            )

            limit = automation_limit(store.stage)
            if active_rules_count(db, store_id) >= limit:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"На стадии «{store.stage}» можно не больше "
                        f"{limit} активных правил"
                    ),
                )
        rule.is_active = data.is_active

    touch_rule(rule)
    db.commit()
    db.refresh(rule)
    return _rule_out(db, rule)


@router.delete(
    "/stores/{store_id}/automation/rules/{rule_id}",
    status_code=204,
)
def delete_automation_rule(
    store_id: int,
    rule_id: int,
    db: Session = Depends(get_db),
):
    _require_store(db, store_id)
    rule = _owned_rule(db, store_id, rule_id)
    db.delete(rule)
    db.commit()
    return None


@router.get(
    "/stores/{store_id}/automation/events",
    response_model=list[AutomationEventOut],
)
def list_automation_events(
    store_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    _require_store(db, store_id)
    try:
        events = db.scalars(
            select(AutomationEvent)
            .where(AutomationEvent.store_id == store_id)
            .order_by(AutomationEvent.created_at.desc(), AutomationEvent.id.desc())
            .limit(limit)
        ).all()
        return [_event_out(db, event) for event in events]
    except ProgrammingError as error:
        db.rollback()
        raise_if_missing_schema(
            error,
            "События автоматизации недоступны: в базе нет нужной таблицы",
        )
        raise

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import GameEvent, Inventory, Operation, OperationItem, Product
from app.models.demand import DemandCoefficient


DEFAULT_COEFFICIENT = Decimal("1.00")
MIN_COEFFICIENT = Decimal("0.30")
MAX_COEFFICIENT = Decimal("2.00")
LOOKBACK_DAYS = 5
STEP_UP = Decimal("0.10")
STEP_DOWN = Decimal("0.06")
UNITS_FOR_FULL_STEP = 5


def _money_coeff(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def clamp_coefficient(value: Decimal) -> Decimal:
    value = _money_coeff(value)
    if value < MIN_COEFFICIENT:
        return MIN_COEFFICIENT
    if value > MAX_COEFFICIENT:
        return MAX_COEFFICIENT
    return value


def load_coefficients(db: Session, store_id: int) -> dict[int, Decimal]:
    rows = db.scalars(
        select(DemandCoefficient).where(DemandCoefficient.store_id == store_id)
    ).all()
    return {row.product_id: row.coefficient for row in rows}


def choose_weighted_item(rng, available: list, coefficients: dict[int, Decimal]):
    """
    available — список пар (Inventory, Product).
    """
    weights = [
        float(coefficients.get(product.id, DEFAULT_COEFFICIENT))
        for _inventory, product in available
    ]
    return rng.choices(available, weights=weights, k=1)[0]


def _sale_units_all_time(db: Session, store_id: int, product_id: int) -> int:
    value = db.scalar(
        select(func.coalesce(func.sum(OperationItem.quantity), 0)).join(
            Operation,
            Operation.id == OperationItem.operation_id,
        ).where(
            Operation.store_id == store_id,
            Operation.operation_type == "sale",
            OperationItem.product_id == product_id,
        )
    )
    return int(value or 0)


def _recent_sales(db: Session, store_id: int, product_id: int, game_day: int):
    start_day = max(1, game_day - LOOKBACK_DAYS + 1)
    units = db.scalar(
        select(func.coalesce(func.sum(GameEvent.quantity), 0)).where(
            GameEvent.store_id == store_id,
            GameEvent.product_id == product_id,
            GameEvent.event_type == "purchase",
            GameEvent.day_number >= start_day,
            GameEvent.day_number <= game_day,
        )
    )
    count = db.scalar(
        select(func.count()).select_from(GameEvent).where(
            GameEvent.store_id == store_id,
            GameEvent.product_id == product_id,
            GameEvent.event_type == "purchase",
            GameEvent.day_number >= start_day,
            GameEvent.day_number <= game_day,
        )
    )
    return int(units or 0), int(count or 0)


def _product_ids_for_store(db: Session, store_id: int) -> list[int]:
    inventory_ids = db.scalars(
        select(Inventory.product_id).where(Inventory.store_id == store_id)
    ).all()
    demand_ids = db.scalars(
        select(DemandCoefficient.product_id).where(
            DemandCoefficient.store_id == store_id
        )
    ).all()
    sold_ids = db.scalars(
        select(OperationItem.product_id).join(
            Operation,
            Operation.id == OperationItem.operation_id,
        ).where(
            Operation.store_id == store_id,
            Operation.operation_type == "sale",
        ).distinct()
    ).all()
    return sorted(set(inventory_ids) | set(demand_ids) | set(sold_ids))


def _get_or_create(
    db: Session,
    store_id: int,
    product_id: int,
) -> DemandCoefficient:
    row = db.scalar(
        select(DemandCoefficient)
        .where(
            DemandCoefficient.store_id == store_id,
            DemandCoefficient.product_id == product_id,
        )
        .with_for_update()
    )
    if row is not None:
        return row

    row = DemandCoefficient(
        store_id=store_id,
        product_id=product_id,
        coefficient=DEFAULT_COEFFICIENT,
    )
    db.add(row)
    db.flush()
    return row


def apply_demand_adaptation(
    db: Session,
    store_id: int,
    game_day: int,
) -> dict:
    """
    Пересчитывает коэффициенты по истории продаж. Без commit.
    Прошлые Operation не изменяются.
    """
    updated = 0

    for product_id in _product_ids_for_store(db, store_id):
        row = _get_or_create(db, store_id, product_id)
        units, sales_count = _recent_sales(db, store_id, product_id, game_day)
        stock = db.scalar(
            select(func.coalesce(Inventory.quantity, 0)).where(
                Inventory.store_id == store_id,
                Inventory.product_id == product_id,
            )
        )
        stock = int(stock or 0)
        previous = row.coefficient

        if units > 0:
            scale = min(Decimal("2.00"), Decimal(units) / UNITS_FOR_FULL_STEP)
            delta = _money_coeff(STEP_UP * scale)
            direction = "up"
            explanation = (
                f"За последние {LOOKBACK_DAYS} игровых дней продано "
                f"{units} шт. ({sales_count} продаж). Спрос плавно вырос."
            )
        elif stock <= 0:
            delta = Decimal("0.00")
            direction = "stable"
            explanation = (
                "Продаж не было, но товара нет на складе. "
                "Это не считаем падением спроса."
            )
        else:
            delta = -STEP_DOWN
            direction = "down"
            explanation = (
                "Товар был в наличии, но за последние игровые дни "
                "продаж не было. Спрос плавно снижается."
            )

        updated_value = clamp_coefficient(previous + delta)
        if updated_value == previous and units == 0:
            if stock <= 0:
                direction = "stable"
            elif previous == MIN_COEFFICIENT and delta < 0:
                direction = "down"
                explanation = (
                    "Спрос уже на минимуме. Коэффициент не снижаем дальше."
                )
            elif previous == MAX_COEFFICIENT and delta > 0:
                direction = "up"
                explanation = (
                    "Спрос уже на максимуме. Коэффициент не повышаем дальше."
                )

        if updated_value == MAX_COEFFICIENT and delta > 0:
            explanation += " Достигнут максимум коэффициента."
        if updated_value == MIN_COEFFICIENT and delta < 0:
            explanation += " Достигнут минимум коэффициента."

        row.coefficient = updated_value
        row.units_sold_period = units
        row.sales_count_period = sales_count
        row.direction = direction
        row.explanation = explanation
        row.updated_game_day = game_day
        row.updated_at = datetime.now(timezone.utc)
        updated += 1

    return {"updated": updated}


RESET_EXPLANATION = (
    "Адаптация сброшена. Коэффициент возвращён к 1.00. "
    "История продаж сохранена и снова учтётся на следующем игровом шаге."
)


def reset_demand_adaptation(db: Session, store_id: int) -> dict:
    """
    Возвращает коэффициенты выбранного магазина к 1.00.

    Не удаляет GameEvent, Operation и остатки.
    Константы LOOKBACK_DAYS / STEP_UP / STEP_DOWN не меняются.
    """
    rows = db.scalars(
        select(DemandCoefficient)
        .where(DemandCoefficient.store_id == store_id)
        .with_for_update()
        .order_by(DemandCoefficient.id)
    ).all()

    reset_count = 0
    now = datetime.now(timezone.utc)
    for row in rows:
        row.coefficient = DEFAULT_COEFFICIENT
        row.direction = "stable"
        row.explanation = RESET_EXPLANATION
        row.updated_at = now
        reset_count += 1

    db.commit()
    return {"reset_count": reset_count}


def demand_state(db: Session, store_id: int, game_day: int) -> list[dict]:
    result = []
    for product_id in _product_ids_for_store(db, store_id):
        product = db.get(Product, product_id)
        if product is None:
            continue
        row = db.scalar(
            select(DemandCoefficient).where(
                DemandCoefficient.store_id == store_id,
                DemandCoefficient.product_id == product_id,
            )
        )
        units, sales_count = _recent_sales(db, store_id, product_id, game_day)
        lifetime_units = _sale_units_all_time(db, store_id, product_id)
        stock = db.scalar(
            select(func.coalesce(Inventory.quantity, 0)).where(
                Inventory.store_id == store_id,
                Inventory.product_id == product_id,
            )
        )
        result.append(
            {
                "product_id": product_id,
                "product_name": product.name,
                "coefficient": row.coefficient if row else DEFAULT_COEFFICIENT,
                "direction": row.direction if row else "stable",
                "explanation": (
                    row.explanation if row
                    else "Коэффициент по умолчанию. История ещё не меняла спрос."
                ),
                "units_sold_period": units,
                "sales_count_period": sales_count,
                "units_sold_total": lifetime_units,
                "lookback_days": LOOKBACK_DAYS,
                "current_stock": int(stock or 0),
                "min_coefficient": MIN_COEFFICIENT,
                "max_coefficient": MAX_COEFFICIENT,
            }
        )
    return result

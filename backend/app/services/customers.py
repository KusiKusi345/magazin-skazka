
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GameEvent, Inventory, Product, Store
from app.services.demand import load_coefficients, choose_weighted_item
from app.services.economy import sell


CUSTOMER_NAMES = [
    "Гэндальф",
    "Бильбо",
    "Фродо",
    "Гимли",
    "Леголас",
    "Арвен",
    "Торин",
    "Сэм",
    "Мерри",
    "Пиппин",
    "Радагаст",
    "Беорн",
]


def get_visitor_chance(reputation: int) -> float:
    """
    Возвращает вероятность появления посетителя
    в зависимости от репутации магазина.
    """

    if reputation < 20:
        return 0.30

    if reputation < 40:
        return 0.45

    if reputation < 60:
        return 0.65

    if reputation < 80:
        return 0.80

    return 0.90


def change_reputation(
    db: Session,
    store_id: int,
    amount: int,
) -> None:
    store = db.scalar(
        select(Store)
        .where(Store.id == store_id)
        .with_for_update()
    )

    if store is None:
        return

    store.reputation = max(
        0,
        min(100, store.reputation + amount),
    )


def simulate_customers(
    db: Session,
    store_id: int,
    start_day: int,
    start_minute: int,
    elapsed_minutes: int,
) -> dict:
    """
    Симулирует посетителей за прошедшее игровое время.

    Магазин открыт с 08:00 до 20:00.
    Каждые 30 минут появляется шанс на посетителя.
    Вероятность посещения зависит от репутации.

    Изменения только попадают в текущую транзакцию.
    Фиксирует её вызывающий код.
    """

    result = {
        "visitors": 0,
        "purchases": 0,
        "no_purchases": 0,
        "no_stock": 0,
    }

    demand_coefficients = load_coefficients(db, store_id)

    current_day = start_day
    current_minute = start_minute

    for _ in range(elapsed_minutes):
        current_minute += 1

        if current_minute >= 1440:
            current_minute = 0
            current_day += 1

        if current_minute % 30 != 0:
            continue

        if not (480 <= current_minute < 1200):
            continue

        rng = random.Random(
            f"{store_id}:{current_day}:{current_minute}"
        )

        reputation = db.scalar(
            select(Store.reputation)
            .where(Store.id == store_id)
        )

        if reputation is None:
            return result

        visitor_chance = get_visitor_chance(reputation)

        if rng.random() > visitor_chance:
            continue

        result["visitors"] += 1
        customer_name = rng.choice(CUSTOMER_NAMES)

        if rng.random() > 0.75:
            db.add(
                GameEvent(
                    store_id=store_id,
                    day_number=current_day,
                    minute_of_day=current_minute,
                    customer_name=customer_name,
                    event_type="no_purchase",
                    quantity=0,
                    message=(
                        f"{customer_name} осмотрел магазин "
                        "и ушёл без покупки"
                    ),
                )
            )
            db.flush()
            result["no_purchases"] += 1
            continue

        available = db.execute(
            select(Inventory, Product)
            .join(Product, Product.id == Inventory.product_id)
            .where(
                Inventory.store_id == store_id,
                Inventory.quantity > 0,
                Product.is_active.is_(True),
            )
            .order_by(Product.id)
        ).all()

        if not available:
            db.add(
                GameEvent(
                    store_id=store_id,
                    day_number=current_day,
                    minute_of_day=current_minute,
                    customer_name=customer_name,
                    event_type="no_stock",
                    quantity=0,
                    message=(
                        f"{customer_name} пришёл за покупкой, "
                        "но нужных товаров нет в наличии"
                    ),
                )
            )

            change_reputation(db, store_id, -2)
            db.flush()

            result["no_stock"] += 1
            continue

        inventory, product = choose_weighted_item(
            rng,
            available,
            demand_coefficients,
        )
        quantity = rng.randint(1, min(3, inventory.quantity))

        try:
            operation = sell(
                db=db,
                store_id=store_id,
                product_id=product.id,
                quantity=quantity,
                commit=False,
            )

            db.add(
                GameEvent(
                    store_id=store_id,
                    day_number=current_day,
                    minute_of_day=current_minute,
                    customer_name=customer_name,
                    event_type="purchase",
                    product_id=product.id,
                    product_name=product.name,
                    quantity=quantity,
                    operation_id=operation.id,
                    message=(
                        f"{customer_name} купил товар "
                        f"«{product.name}» — {quantity} шт."
                    ),
                )
            )

            change_reputation(db, store_id, 1)
            db.flush()

            result["purchases"] += 1

        except ValueError:
            db.add(
                GameEvent(
                    store_id=store_id,
                    day_number=current_day,
                    minute_of_day=current_minute,
                    customer_name=customer_name,
                    event_type="no_stock",
                    quantity=0,
                    message=(
                        f"{customer_name} не смог купить товар: "
                        "остаток закончился"
                    ),
                )
            )

            change_reputation(db, store_id, -2)
            db.flush()

            result["no_stock"] += 1

    return result


from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Store,
    Product,
    Inventory,
    Operation,
    OperationItem,
    OwnerWallet,
)


ZERO = Decimal("0.00")


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def get_or_create_inventory(
    db: Session,
    store: Store,
    product: Product,
    *,
    purchase_price: Decimal | None = None,
    selling_price: Decimal | None = None,
) -> Inventory:
    """
    Остаток и цены конкретной точки.
    Поля Product.purchase_price / selling_price — только начальные значения каталога.
    """
    inventory = db.scalar(
        select(Inventory)
        .where(
            Inventory.store_id == store.id,
            Inventory.product_id == product.id,
        )
        .with_for_update()
    )
    if inventory is not None:
        return inventory

    from app.services.progression import assortment_limit, assortment_size

    limit = assortment_limit(store.stage)
    if assortment_size(db, store.id) >= limit:
        raise ValueError(
            f"Ассортимент стадии «{store.stage}» ограничен "
            f"{limit} позициями"
        )

    inventory = Inventory(
        store_id=store.id,
        product_id=product.id,
        quantity=0,
        average_cost=ZERO,
        purchase_price=_money(
            purchase_price if purchase_price is not None else product.purchase_price
        ),
        selling_price=_money(
            selling_price if selling_price is not None else product.selling_price
        ),
    )
    db.add(inventory)
    db.flush()
    return inventory


WALLET_ID = 1


def lock_owner_wallet(db: Session) -> OwnerWallet:
    """
    Один общий кошелёк владельца. Блокируется раньше кассы магазина,
    чтобы параллельные переводы не расходились и не дедлочили.
    """
    wallet = db.scalar(
        select(OwnerWallet)
        .where(OwnerWallet.id == WALLET_ID)
        .with_for_update()
    )
    if wallet is not None:
        return wallet

    try:
        with db.begin_nested():
            db.add(
                OwnerWallet(
                    id=WALLET_ID,
                    cash_balance=ZERO,
                )
            )
            db.flush()
    except IntegrityError:
        pass

    wallet = db.scalar(
        select(OwnerWallet)
        .where(OwnerWallet.id == WALLET_ID)
        .with_for_update()
    )
    if wallet is None:
        raise ValueError("Кошелёк владельца недоступен")
    return wallet


def _save_operation(db: Session, operation: Operation) -> Operation:
    db.add(operation)
    db.flush()
    return operation


def create_store(
    db: Session,
    name: str,
    initial_capital: Decimal,
    parent_store_id: int | None = None,
) -> Store:
    """
    Создаёт магазин и записывает внесение начального капитала.
    """
    capital = _money(initial_capital)

    if not name.strip():
        raise ValueError("Название магазина не может быть пустым")

    if capital <= ZERO:
        raise ValueError("Начальный капитал должен быть больше нуля")

    parent = None
    if parent_store_id is not None:
        parent = db.get(Store, parent_store_id)
        if parent is None or not parent.is_active:
            raise ValueError("Головной магазин не найден или неактивен")
        if parent.stage != "chain":
            raise ValueError(
                "Дополнительный магазин можно открыть только на стадии сети"
            )
        if parent.parent_store_id is not None:
            raise ValueError(
                "Дополнительный магазин открывается только от головной точки"
            )

    try:
        store = Store(
            name=name.strip(),
            stage="kiosk",
            cash_balance=capital,
            parent_store_id=parent.id if parent else None,
        )
        db.add(store)
        db.flush()

        _save_operation(
            db,
            Operation(
                store_id=store.id,
                operation_type="initial_capital",
                cash_delta=capital,
                owner_cash_delta=ZERO,
                revenue=ZERO,
                cost_of_goods=ZERO,
                expense=ZERO,
                profit=ZERO,
                description="Внесён начальный капитал",
            ),
        )

        db.commit()
        db.refresh(store)
        return store

    except Exception:
        db.rollback()
        raise


def purchase(
    db: Session,
    store_id: int,
    product_id: int,
    quantity: int,
    *,
    commit: bool = True,
    description: str | None = None,
) -> Operation:
    """
    Закупает товар: уменьшает деньги и увеличивает остаток.

    commit=True — ручной вызов со своей транзакцией.
    commit=False — часть уже открытой транзакции (автозакупка).
    Проверки количества, кассы и товара не ослабляются.
    """
    if quantity <= 0:
        raise ValueError("Количество для закупки должно быть больше нуля")

    def perform() -> Operation:
        store = db.scalar(
            select(Store)
            .where(Store.id == store_id)
            .with_for_update()
        )

        if store is None or not store.is_active:
            raise ValueError("Магазин не найден или неактивен")

        product = db.scalar(
            select(Product).where(
                Product.id == product_id,
                Product.is_active.is_(True),
            )
        )

        if product is None:
            raise ValueError("Товар не найден или неактивен")

        inventory = get_or_create_inventory(db, store, product)

        unit_cost = _money(inventory.purchase_price)
        total = _money(unit_cost * quantity)

        if store.cash_balance < total:
            raise ValueError(
                f"Недостаточно денег. Нужно: {total}, "
                f"в кассе: {store.cash_balance}"
            )

        old_quantity = inventory.quantity
        new_quantity = old_quantity + quantity

        old_value = _money(inventory.average_cost * old_quantity)
        new_average_cost = _money(
            (old_value + total) / new_quantity
        )

        inventory.quantity = new_quantity
        inventory.average_cost = new_average_cost
        store.cash_balance = _money(store.cash_balance - total)

        operation = _save_operation(
            db,
            Operation(
                store_id=store_id,
                operation_type="purchase",
                cash_delta=-total,
                owner_cash_delta=ZERO,
                revenue=ZERO,
                cost_of_goods=ZERO,
                expense=ZERO,
                profit=ZERO,
                description=description or (
                    f"Закупка товара «{product.name}»"
                ),
            ),
        )

        db.add(
            OperationItem(
                operation_id=operation.id,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                stock_delta=quantity,
                unit_price=unit_cost,
                unit_cost=unit_cost,
                line_total=total,
            )
        )
        db.flush()
        return operation

    if not commit:
        with db.begin_nested():
            operation = perform()
        return operation

    try:
        operation = perform()
        db.commit()
        db.refresh(operation)
        return operation
    except Exception:
        db.rollback()
        raise


def sell(
    db: Session,
    store_id: int,
    product_id: int,
    quantity: int,
    *,
    commit: bool = True,
) -> Operation:
    """
    Продаёт товар: уменьшает остаток и увеличивает деньги.

    commit=True — ручной вызов. Операция фиксируется своей транзакцией.
    commit=False — часть уже открытой транзакции, например симуляции
    посетителей. Успешная продажа остаётся в ней, а нехватка товара
    откатывается только до savepoint.
    """
    if quantity <= 0:
        raise ValueError("Количество для продажи должно быть больше нуля")

    def perform() -> Operation:
        store = db.scalar(
            select(Store)
            .where(Store.id == store_id)
            .with_for_update()
        )

        if store is None or not store.is_active:
            raise ValueError("Магазин не найден или неактивен")

        product = db.scalar(
            select(Product).where(
                Product.id == product_id,
                Product.is_active.is_(True),
            )
        )

        if product is None:
            raise ValueError("Товар не найден или неактивен")

        inventory = db.scalar(
            select(Inventory)
            .where(
                Inventory.store_id == store_id,
                Inventory.product_id == product_id,
            )
            .with_for_update()
        )

        if inventory is None or inventory.quantity < quantity:
            available = inventory.quantity if inventory else 0
            raise ValueError(
                f"Недостаточно товара на складе. "
                f"Доступно: {available}, требуется: {quantity}"
            )

        unit_price = _money(inventory.selling_price)
        unit_cost = _money(inventory.average_cost)

        revenue = _money(unit_price * quantity)
        cost_of_goods = _money(unit_cost * quantity)
        profit = _money(revenue - cost_of_goods)

        inventory.quantity -= quantity
        store.cash_balance = _money(store.cash_balance + revenue)

        operation = _save_operation(
            db,
            Operation(
                store_id=store_id,
                operation_type="sale",
                cash_delta=revenue,
                owner_cash_delta=ZERO,
                revenue=revenue,
                cost_of_goods=cost_of_goods,
                expense=ZERO,
                profit=profit,
                description=f"Продажа товара «{product.name}»",
            ),
        )

        db.add(
            OperationItem(
                operation_id=operation.id,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                stock_delta=-quantity,
                unit_price=unit_price,
                unit_cost=unit_cost,
                line_total=revenue,
            )
        )
        db.flush()
        return operation

    if not commit:
        with db.begin_nested():
            operation = perform()
        return operation

    try:
        operation = perform()
        db.commit()
        db.refresh(operation)
        return operation
    except Exception:
        db.rollback()
        raise


def withdraw(
    db: Session,
    store_id: int,
    amount: Decimal,
) -> Operation:
    """
    Переводит деньги из кассы магазина в кошелёк владельца.
    Не расход и не уменьшение прибыли.
    """
    amount = _money(amount)

    if amount <= ZERO:
        raise ValueError("Сумма изъятия должна быть больше нуля")

    try:
        wallet = lock_owner_wallet(db)
        store = db.scalar(
            select(Store)
            .where(Store.id == store_id)
            .with_for_update()
        )

        if store is None or not store.is_active:
            raise ValueError("Магазин не найден или неактивен")

        if store.cash_balance < amount:
            raise ValueError(
                f"Недостаточно денег в кассе. Нужно: {amount}, "
                f"в кассе: {store.cash_balance}"
            )

        store.cash_balance = _money(store.cash_balance - amount)
        wallet.cash_balance = _money(wallet.cash_balance + amount)
        wallet.updated_at = datetime.now(timezone.utc)

        operation = _save_operation(
            db,
            Operation(
                store_id=store_id,
                operation_type="withdrawal",
                cash_delta=-amount,
                owner_cash_delta=amount,
                revenue=ZERO,
                cost_of_goods=ZERO,
                expense=ZERO,
                profit=ZERO,
                description="Перевод в кошелёк владельца",
            ),
        )

        db.commit()
        db.refresh(operation)
        return operation

    except Exception:
        db.rollback()
        raise


def deposit_from_wallet(
    db: Session,
    store_id: int,
    amount: Decimal,
) -> Operation:
    """
    Пополняет кассу выбранного магазина из кошелька владельца.
    Не выручка.
    """
    amount = _money(amount)

    if amount <= ZERO:
        raise ValueError("Сумма пополнения должна быть больше нуля")

    try:
        wallet = lock_owner_wallet(db)
        store = db.scalar(
            select(Store)
            .where(Store.id == store_id)
            .with_for_update()
        )

        if store is None or not store.is_active:
            raise ValueError("Магазин не найден или неактивен")

        if wallet.cash_balance < amount:
            raise ValueError(
                f"Недостаточно денег в кошельке. Нужно: {amount}, "
                f"в кошельке: {wallet.cash_balance}"
            )

        wallet.cash_balance = _money(wallet.cash_balance - amount)
        store.cash_balance = _money(store.cash_balance + amount)
        wallet.updated_at = datetime.now(timezone.utc)

        operation = _save_operation(
            db,
            Operation(
                store_id=store_id,
                operation_type="owner_deposit",
                cash_delta=amount,
                owner_cash_delta=-amount,
                revenue=ZERO,
                cost_of_goods=ZERO,
                expense=ZERO,
                profit=ZERO,
                description="Пополнение кассы из кошелька владельца",
            ),
        )

        db.commit()
        db.refresh(operation)
        return operation

    except Exception:
        db.rollback()
        raise

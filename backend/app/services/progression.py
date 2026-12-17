from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import GameState, Inventory, Operation, Store
from app.models.automation import AutomationRule


ZERO = Decimal("0.00")


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


STAGE_KIOSK = "kiosk"
STAGE_STORE = "store"
STAGE_CHAIN = "chain"

STAGE_ORDER = (STAGE_KIOSK, STAGE_STORE, STAGE_CHAIN)

STAGE_LABELS = {
    STAGE_KIOSK: "Ларёк",
    STAGE_STORE: "Полноценный магазин",
    STAGE_CHAIN: "Торговая сеть",
}

NEXT_STAGE = {
    STAGE_KIOSK: STAGE_STORE,
    STAGE_STORE: STAGE_CHAIN,
}

UPGRADE_TITLES = {
    STAGE_STORE: "Улучшение до полноценного магазина",
    STAGE_CHAIN: "Улучшение до торговой сети",
}

THRESHOLDS = {
    STAGE_STORE: {
        "revenue": Decimal("10000.00"),
        "game_days": 5,
        "sales_count": 30,
        "cost": Decimal("2000.00"),
    },
    STAGE_CHAIN: {
        "revenue": Decimal("100000.00"),
        "game_days": 15,
        "sales_count": 150,
        "cost": Decimal("15000.00"),
    },
}

MAX_ASSORTMENT = {
    STAGE_KIOSK: 10,
    STAGE_STORE: 50,
    STAGE_CHAIN: 100,
}

MAX_AUTOMATION_RULES = {
    STAGE_KIOSK: 3,
    STAGE_STORE: 20,
    STAGE_CHAIN: 20,
}

CAPABILITIES = {
    STAGE_KIOSK: [
        "Одна торговая точка",
        "Базовый ассортимент до 10 позиций",
        "До 3 правил автозакупки",
        "Закупки, продажи и финансовый журнал",
    ],
    STAGE_STORE: [
        "Расширенный ассортимент до 50 позиций",
        "До 20 правил автозакупки",
        "Расширенное управление торговой точкой",
        "Журнал, сверка кассы и автоматизация",
    ],
    STAGE_CHAIN: [
        "Можно открывать дополнительные магазины",
        "У каждого магазина своя касса, остатки и журнал",
        "Общая сводка по сети",
        "Ассортимент до 100 позиций на точку, до 20 правил автозакупки",
    ],
}


def next_stage_for(stage: str) -> str | None:
    return NEXT_STAGE.get(stage)


def assortment_limit(stage: str) -> int:
    return MAX_ASSORTMENT.get(stage, MAX_ASSORTMENT[STAGE_KIOSK])


def automation_limit(stage: str) -> int:
    return MAX_AUTOMATION_RULES.get(stage, MAX_AUTOMATION_RULES[STAGE_KIOSK])


def store_revenue(db: Session, store_id: int) -> Decimal:
    value = db.scalar(
        select(func.coalesce(func.sum(Operation.revenue), ZERO)).where(
            Operation.store_id == store_id
        )
    )
    return _money(value)


def store_sales_count(db: Session, store_id: int) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(Operation).where(
                Operation.store_id == store_id,
                Operation.operation_type == "sale",
            )
        )
        or 0
    )


def store_game_days(db: Session, store_id: int) -> int:
    state = db.scalar(select(GameState).where(GameState.store_id == store_id))
    if state is None:
        return 0
    return int(state.day_number)


def assortment_size(db: Session, store_id: int) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(Inventory).where(
                Inventory.store_id == store_id
            )
        )
        or 0
    )


def active_rules_count(db: Session, store_id: int) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(AutomationRule).where(
                AutomationRule.store_id == store_id,
                AutomationRule.is_active.is_(True),
            )
        )
        or 0
    )


def store_finance_slice(db: Session, store: Store) -> dict:
    totals = db.execute(
        select(
            func.coalesce(func.sum(Operation.revenue), ZERO).label("revenue"),
            func.coalesce(func.sum(Operation.expense), ZERO).label("expenses"),
            func.coalesce(func.sum(Operation.profit), ZERO).label("gross_profit"),
            func.coalesce(
                func.sum(
                    case(
                        (Operation.operation_type == "sale", 1),
                        else_=0,
                    )
                ),
                0,
            ).label("sales_count"),
            func.count(Operation.id).label("operations_count"),
        ).where(Operation.store_id == store.id)
    ).one()
    sku_count = assortment_size(db, store.id)
    net_profit = _money(totals.gross_profit - totals.expenses)
    return {
        "store_id": store.id,
        "name": store.name,
        "stage": store.stage,
        "cash_balance": store.cash_balance,
        "revenue": totals.revenue,
        "expenses": totals.expenses,
        "net_profit": net_profit,
        "sales_count": int(totals.sales_count or 0),
        "sku_count": sku_count,
        "operations_count": int(totals.operations_count or 0),
    }


def network_finance_payload(db: Session, store: Store) -> dict:
    ids = network_store_ids(db, store)
    headquarters_id = store.parent_store_id or store.id
    branches = []
    for store_id in ids:
        item = db.get(Store, store_id)
        if item is None:
            continue
        branches.append(store_finance_slice(db, item))

    return {
        "headquarters_id": headquarters_id,
        "store_ids": ids,
        "cash_balance": _money(sum((row["cash_balance"] for row in branches), ZERO)),
        "revenue": _money(sum((row["revenue"] for row in branches), ZERO)),
        "expenses": _money(sum((row["expenses"] for row in branches), ZERO)),
        "net_profit": _money(sum((row["net_profit"] for row in branches), ZERO)),
        "sales_count": sum(row["sales_count"] for row in branches),
        "operations_count": sum(row["operations_count"] for row in branches),
        "branches": branches,
    }


def network_store_ids(db: Session, store: Store) -> list[int]:
    headquarters_id = store.parent_store_id or store.id
    rows = db.scalars(
        select(Store.id).where(
            (Store.id == headquarters_id) | (Store.parent_store_id == headquarters_id)
        ).order_by(Store.id)
    ).all()
    return list(rows)


def collect_blockers(
    store: Store,
    *,
    revenue: Decimal,
    game_days: int,
    sales_count: int,
) -> list[str]:
    if not store.is_active:
        return ["Магазин неактивен"]

    target = next_stage_for(store.stage)
    if target is None:
        return ["Магазин уже на максимальной стадии"]

    need = THRESHOLDS[target]
    blockers: list[str] = []

    if revenue < need["revenue"]:
        blockers.append(
            f"Недостаточно выручки: {revenue} из {need['revenue']}"
        )
    if game_days < need["game_days"]:
        blockers.append(
            f"Недостаточно игровых дней: {game_days} из {need['game_days']}"
        )
    if sales_count < need["sales_count"]:
        blockers.append(
            f"Недостаточно продаж: {sales_count} из {need['sales_count']}"
        )
    if store.cash_balance < need["cost"]:
        blockers.append(
            f"Недостаточно денег на улучшение: {store.cash_balance} из {need['cost']}"
        )

    return blockers


def progression_payload(db: Session, store: Store) -> dict:
    revenue = store_revenue(db, store.id)
    game_days = store_game_days(db, store.id)
    sales_count = store_sales_count(db, store.id)
    target = next_stage_for(store.stage)
    need = THRESHOLDS.get(target) if target else None
    blockers = collect_blockers(
        store,
        revenue=revenue,
        game_days=game_days,
        sales_count=sales_count,
    )

    requirements = []
    if need:
        requirements = [
            {
                "key": "revenue",
                "label": "Накопленная выручка",
                "required": need["revenue"],
                "current": revenue,
                "met": revenue >= need["revenue"],
            },
            {
                "key": "game_days",
                "label": "Игровые дни",
                "required": need["game_days"],
                "current": game_days,
                "met": game_days >= need["game_days"],
            },
            {
                "key": "sales_count",
                "label": "Количество продаж",
                "required": need["sales_count"],
                "current": sales_count,
                "met": sales_count >= need["sales_count"],
            },
            {
                "key": "cash",
                "label": "Деньги на улучшение",
                "required": need["cost"],
                "current": store.cash_balance,
                "met": store.cash_balance >= need["cost"],
            },
        ]

    members = []
    if store.stage == STAGE_CHAIN or store.parent_store_id:
        hq = store.parent_store_id or store.id
        for item in db.scalars(
            select(Store).where(
                (Store.id == hq) | (Store.parent_store_id == hq)
            ).order_by(Store.id)
        ).all():
            members.append(
                {
                    "id": item.id,
                    "name": item.name,
                    "stage": item.stage,
                    "cash_balance": item.cash_balance,
                    "is_headquarters": item.id == hq,
                }
            )

    return {
        "store_id": store.id,
        "stage": store.stage,
        "stage_label": STAGE_LABELS[store.stage],
        "next_stage": target,
        "next_stage_label": STAGE_LABELS.get(target) if target else None,
        "upgrade_cost": need["cost"] if need else None,
        "upgrade_title": UPGRADE_TITLES.get(target) if target else None,
        "can_upgrade": len(blockers) == 0,
        "blockers": blockers,
        "requirements": requirements,
        "capabilities": CAPABILITIES[store.stage],
        "assortment_limit": assortment_limit(store.stage),
        "automation_limit": automation_limit(store.stage),
        "network_stores": members,
    }


def upgrade_store(db: Session, store_id: int) -> Store:
    store = db.scalar(
        select(Store).where(Store.id == store_id).with_for_update()
    )
    if store is None:
        raise ValueError("Магазин не найден")

    revenue = store_revenue(db, store.id)
    game_days = store_game_days(db, store.id)
    sales_count = store_sales_count(db, store.id)
    blockers = collect_blockers(
        store,
        revenue=revenue,
        game_days=game_days,
        sales_count=sales_count,
    )
    if blockers:
        raise ValueError("; ".join(blockers))

    target = next_stage_for(store.stage)
    cost = _money(THRESHOLDS[target]["cost"])
    title = UPGRADE_TITLES[target]

    store.cash_balance = _money(store.cash_balance - cost)
    store.stage = target

    operation = Operation(
        store_id=store.id,
        operation_type="expense",
        cash_delta=-cost,
        owner_cash_delta=ZERO,
        revenue=ZERO,
        cost_of_goods=ZERO,
        expense=cost,
        profit=ZERO,
        description=title,
    )
    db.add(operation)
    db.commit()
    db.refresh(store)
    return store

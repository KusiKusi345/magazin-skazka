from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schema_errors import raise_if_missing_schema
from app.models import Store, Operation, OwnerWallet
from app.schemas.finance import (
    CashReconciliation,
    FinanceSummary,
    OwnerTransferOut,
    OwnerWalletOut,
)
from app.services.journal import reconcile_store_cash
from app.services.periods import (
    calendar_period_label,
    utc_range_end_exclusive,
    utc_range_start,
    validate_date_range,
)


router = APIRouter(prefix="/api", tags=["Финансы"])

ZERO = Decimal("0.00")


@router.get(
    "/stores/{store_id}/finance",
    response_model=FinanceSummary,
)
def get_finance_summary(
    store_id: int,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """
    Финансовая сводка магазина за выбранный календарный период UTC.

    Если даты не указаны, учитывается вся история операций.
    Текущий баланс кассы показывается отдельно от результата периода.
    Период не является игровыми днями.
    """

    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    validate_date_range(date_from, date_to)
    period_kind, period_label = calendar_period_label(date_from, date_to)

    filters = [Operation.store_id == store_id]

    if date_from:
        filters.append(Operation.created_at >= utc_range_start(date_from))

    if date_to:
        filters.append(
            Operation.created_at < utc_range_end_exclusive(date_to)
        )

    statement = select(
        func.coalesce(
            func.sum(
                case(
                    (
                        Operation.operation_type == "initial_capital",
                        Operation.cash_delta,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("initial_capital"),

        func.coalesce(
            func.sum(
                case(
                    (
                        Operation.operation_type == "purchase",
                        -Operation.cash_delta,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("purchases_total"),

        func.coalesce(
            func.sum(Operation.revenue),
            ZERO,
        ).label("revenue"),

        func.coalesce(
            func.sum(Operation.cost_of_goods),
            ZERO,
        ).label("cost_of_goods"),

        func.coalesce(
            func.sum(Operation.profit),
            ZERO,
        ).label("gross_profit"),

        func.coalesce(
            func.sum(Operation.expense),
            ZERO,
        ).label("expenses"),

        func.coalesce(
            func.sum(
                case(
                    (
                        Operation.operation_type == "withdrawal",
                        Operation.owner_cash_delta,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("owner_withdrawals"),

        func.coalesce(
            func.sum(
                case(
                    (
                        Operation.operation_type == "owner_deposit",
                        Operation.cash_delta,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("owner_deposits"),

        func.count(Operation.id).label("operations_count"),
    ).where(*filters)

    result = db.execute(statement).one()

    net_profit = result.gross_profit - result.expenses

    return FinanceSummary(
        store_id=store.id,
        date_from=date_from,
        date_to=date_to,
        period_kind=period_kind,
        period_label=period_label,
        initial_capital=result.initial_capital,
        purchases_total=result.purchases_total,
        revenue=result.revenue,
        cost_of_goods=result.cost_of_goods,
        gross_profit=result.gross_profit,
        expenses=result.expenses,
        net_profit=net_profit,
        owner_withdrawals=result.owner_withdrawals,
        owner_deposits=result.owner_deposits,
        cash_balance=store.cash_balance,
        operations_count=result.operations_count,
    )


@router.get(
    "/stores/{store_id}/cash-reconciliation",
    response_model=CashReconciliation,
)
def get_cash_reconciliation(
    store_id: int,
    db: Session = Depends(get_db),
):
    """
    Сверка кассы со всей историей операций магазина.

    Фильтры журнала на этот расчёт не влияют.
    """
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    return CashReconciliation(**reconcile_store_cash(db, store))


@router.get("/owner/wallet", response_model=OwnerWalletOut)
def get_owner_wallet(db: Session = Depends(get_db)):
    """
    Общий кошелёк владельца. Не входит в кассу магазинов и прибыль сети.
    """
    try:
        wallet = db.get(OwnerWallet, 1)
        operations_total = db.scalar(
            select(func.coalesce(func.sum(Operation.owner_cash_delta), ZERO))
        )
    except ProgrammingError as error:
        db.rollback()
        raise_if_missing_schema(
            error,
            "Кошелёк владельца недоступен: в базе нет нужной таблицы",
        )
        raise
    current = wallet.cash_balance if wallet is not None else ZERO
    difference = current - operations_total
    is_balanced = difference == ZERO
    return OwnerWalletOut(
        cash_balance=current,
        operations_owner_cash_delta=operations_total,
        is_balanced=is_balanced,
        status_label="Сходится" if is_balanced else "Есть расхождение",
        updated_at=wallet.updated_at if wallet is not None else None,
        formula=(
            "Кошелёк = SUM(owner_cash_delta) по всем магазинам. "
            "Снятие увеличивает кошелёк, пополнение кассы уменьшает. "
            "Эти суммы не входят в выручку, расходы и прибыль."
        ),
    )


@router.get(
    "/owner/wallet/transfers",
    response_model=list[OwnerTransferOut],
)
def get_owner_transfers(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(Operation, Store.name)
        .join(Store, Store.id == Operation.store_id)
        .where(
            Operation.operation_type.in_(("withdrawal", "owner_deposit"))
        )
        .order_by(Operation.created_at.desc(), Operation.id.desc())
        .limit(limit)
    ).all()
    return [
        OwnerTransferOut(
            id=operation.id,
            store_id=operation.store_id,
            store_name=store_name,
            operation_type=operation.operation_type,
            cash_delta=operation.cash_delta,
            owner_cash_delta=operation.owner_cash_delta,
            revenue=operation.revenue,
            expense=operation.expense,
            profit=operation.profit,
            description=operation.description,
            created_at=operation.created_at,
        )
        for operation, store_name in rows
    ]

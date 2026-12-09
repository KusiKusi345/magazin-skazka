
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Store, Operation
from app.schemas.finance import FinanceSummary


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
    Финансовая сводка магазина за выбранный период.

    Если даты не указаны, учитывается вся история операций.
    Текущий баланс кассы показывается отдельно от результата периода.
    """

    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="Начальная дата не может быть позже конечной",
        )

    filters = [Operation.store_id == store_id]

    if date_from:
        start_datetime = datetime.combine(
            date_from,
            time.min,
            tzinfo=timezone.utc,
        )
        filters.append(Operation.created_at >= start_datetime)

    if date_to:
        end_datetime = datetime.combine(
            date_to + timedelta(days=1),
            time.min,
            tzinfo=timezone.utc,
        )
        filters.append(Operation.created_at < end_datetime)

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
            func.sum(Operation.owner_cash_delta),
            ZERO,
        ).label("owner_withdrawals"),

        func.count(Operation.id).label("operations_count"),
    ).where(*filters)

    result = db.execute(statement).one()

    net_profit = result.gross_profit - result.expenses

    return FinanceSummary(
        store_id=store.id,
        date_from=date_from,
        date_to=date_to,
        initial_capital=result.initial_capital,
        purchases_total=result.purchases_total,
        revenue=result.revenue,
        cost_of_goods=result.cost_of_goods,
        gross_profit=result.gross_profit,
        expenses=result.expenses,
        net_profit=net_profit,
        owner_withdrawals=result.owner_withdrawals,
        cash_balance=store.cash_balance,
        operations_count=result.operations_count,
    )

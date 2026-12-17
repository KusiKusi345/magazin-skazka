from decimal import Decimal

from sqlalchemy import case, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Operation, OperationItem, Store
from app.services.periods import utc_range_end_exclusive, utc_range_start


ZERO = Decimal("0.00")
OPERATION_TYPES = (
    "initial_capital",
    "purchase",
    "sale",
    "withdrawal",
    "owner_deposit",
    "expense",
)


def escape_ilike(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def apply_operation_filters(
    statement,
    store_id: int,
    *,
    search: str | None = None,
    operation_type: str | None = None,
    date_from=None,
    date_to=None,
):
    statement = statement.where(Operation.store_id == store_id)

    if operation_type:
        statement = statement.where(Operation.operation_type == operation_type)

    if date_from:
        statement = statement.where(
            Operation.created_at >= utc_range_start(date_from)
        )

    if date_to:
        statement = statement.where(
            Operation.created_at < utc_range_end_exclusive(date_to)
        )

    query = (search or "").strip()
    if query:
        pattern = f"%{escape_ilike(query)}%"
        item_match = exists(
            select(OperationItem.id).where(
                OperationItem.operation_id == Operation.id,
                OperationItem.product_name.ilike(pattern, escape="\\"),
            )
        )
        statement = statement.where(
            or_(
                Operation.description.ilike(pattern, escape="\\"),
                item_match,
            )
        )

    return statement


def list_store_operations(
    db: Session,
    store_id: int,
    *,
    limit: int,
    search: str | None = None,
    operation_type: str | None = None,
    date_from=None,
    date_to=None,
) -> list[Operation]:
    statement = apply_operation_filters(
        select(Operation).options(selectinload(Operation.items)),
        store_id,
        search=search,
        operation_type=operation_type,
        date_from=date_from,
        date_to=date_to,
    )

    return list(
        db.scalars(
            statement.order_by(
                Operation.created_at.desc(),
                Operation.id.desc(),
            ).limit(limit)
        ).all()
    )


def reconcile_store_cash(db: Session, store: Store) -> dict:
    """
    Сверка кассы по всей истории магазина.

    Начальный капитал проводится отдельной операцией с cash_delta.
    Поэтому расчётная касса:

        начальный капитал
        + сумма cash_delta по всем остальным операциям

    Это то же самое, что сумма cash_delta по всем операциям,
    без двойного учёта капитала.
    """
    totals = db.execute(
        select(
            func.coalesce(
                func.sum(Operation.cash_delta),
                ZERO,
            ).label("all_cash_delta"),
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
                            Operation.operation_type != "initial_capital",
                            Operation.cash_delta,
                        ),
                        else_=ZERO,
                    )
                ),
                ZERO,
            ).label("other_cash_delta"),
            func.count(Operation.id).label("operations_count"),
        ).where(Operation.store_id == store.id)
    ).one()

    initial_capital = totals.initial_capital
    other_cash_delta = totals.other_cash_delta
    calculated_cash = initial_capital + other_cash_delta
    current_cash = store.cash_balance
    difference = current_cash - calculated_cash
    is_balanced = difference == ZERO

    return {
        "store_id": store.id,
        "current_cash": current_cash,
        "initial_capital": initial_capital,
        "operations_cash_delta": other_cash_delta,
        "all_operations_cash_delta": totals.all_cash_delta,
        "calculated_cash": calculated_cash,
        "difference": difference,
        "is_balanced": is_balanced,
        "status_label": "Сходится" if is_balanced else "Есть расхождение",
        "operations_count": totals.operations_count,
        "formula": (
            "Текущая касса = Начальный капитал + SUM(cash_delta) "
            "по операциям кроме внесения начального капитала. "
            "Операция начального капитала уже содержит этот капитал "
            "в cash_delta, поэтому она не суммируется повторно."
        ),
    }

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GameState, Operation, Store


ZERO = Decimal("0.00")

# Временные тарифы. Суммы подлежат замене после согласования баланса.
DAILY_RENT = Decimal("10.00")
DAILY_SALARY = Decimal("10.00")
DAILY_UTILITIES = Decimal("10.00")

CLOSING_MINUTE = 1200

EXPENSE_ITEMS = (
    (DAILY_RENT, "Аренда помещения"),
    (DAILY_SALARY, "Зарплата"),
    (DAILY_UTILITIES, "Коммунальные услуги"),
)


def _money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def daily_expense_total() -> Decimal:
    return _money(DAILY_RENT + DAILY_SALARY + DAILY_UTILITIES)


def closing_days(
    start_day: int,
    start_minute: int,
    elapsed_minutes: int,
) -> list[int]:
    """
    Игровые дни, чьё закрытие 20:00 попадает в интервал продвижения.

    Интервал полуоткрытый слева и закрытый справа: стартовая минута
    не входит, конечная входит. Старт ровно в 20:00 это закрытие
    не учитывает.
    """

    if elapsed_minutes <= 0:
        return []

    start_abs = start_day * 1440 + start_minute
    end_abs = start_abs + elapsed_minutes
    last_day = (end_abs - CLOSING_MINUTE) // 1440

    if start_minute < CLOSING_MINUTE:
        first_day = start_day
    else:
        first_day = start_day + 1

    if last_day < first_day:
        return []

    return list(range(first_day, last_day + 1))


def next_closing_abs(day_number: int, minute_of_day: int) -> int:
    if minute_of_day < CLOSING_MINUTE:
        return day_number * 1440 + CLOSING_MINUTE
    return (day_number + 1) * 1440 + CLOSING_MINUTE


def iter_advance_segments(
    start_day: int,
    start_minute: int,
    elapsed_minutes: int,
):
    """
    Делит продвижение времени на отрезки до ближайшего закрытия 20:00.

    Каждый элемент: (start_day, start_minute, elapsed, closing_day | None).
    closing_day задан, если отрезок заканчивается на закрытии, входящем
    в интервал (start, end].
    """

    if elapsed_minutes <= 0:
        return

    cursor_abs = start_day * 1440 + start_minute
    end_abs = cursor_abs + elapsed_minutes

    while cursor_abs < end_abs:
        day_number = cursor_abs // 1440
        minute_of_day = cursor_abs % 1440
        close_abs = next_closing_abs(day_number, minute_of_day)

        if close_abs <= end_abs:
            yield (
                day_number,
                minute_of_day,
                close_abs - cursor_abs,
                close_abs // 1440,
            )
            cursor_abs = close_abs
        else:
            yield (
                day_number,
                minute_of_day,
                end_abs - cursor_abs,
                None,
            )
            break


def apply_daily_expenses(
    db: Session,
    store_id: int,
    start_day: int,
    start_minute: int,
    elapsed_minutes: int,
) -> dict:
    """
    Начисляет постоянные расходы за каждое пересечение 20:00.

    Изменения остаются в текущей транзакции. commit делает вызывающий код.
    """

    result = {
        "days_charged": 0,
        "operations": 0,
        "skipped_items": 0,
        "total": ZERO,
    }

    state = db.scalar(
        select(GameState).where(GameState.store_id == store_id)
    )

    if state is None:
        return result

    store = db.scalar(
        select(Store)
        .where(Store.id == store_id)
        .with_for_update()
    )

    if store is None or not store.is_active:
        return result

    last_expense_day = state.last_expense_day

    for current_day in closing_days(
        start_day,
        start_minute,
        elapsed_minutes,
    ):
        if current_day <= last_expense_day:
            continue

        paid_any = False

        for amount, title in EXPENSE_ITEMS:
            amount = _money(amount)
            cash = _money(store.cash_balance)

            if cash < amount:
                result["skipped_items"] += 1
                continue

            store.cash_balance = _money(cash - amount)
            db.add(
                Operation(
                    store_id=store_id,
                    operation_type="expense",
                    cash_delta=-amount,
                    owner_cash_delta=ZERO,
                    revenue=ZERO,
                    cost_of_goods=ZERO,
                    expense=amount,
                    profit=ZERO,
                    description=f"{title}, день {current_day}",
                )
            )

            paid_any = True
            result["operations"] += 1
            result["total"] = _money(result["total"] + amount)

        last_expense_day = current_day
        if paid_any:
            result["days_charged"] += 1

    if result["operations"]:
        db.flush()

    state.last_expense_day = last_expense_day
    return result

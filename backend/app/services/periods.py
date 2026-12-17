from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException


def validate_date_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400,
            detail="Начальная дата не может быть позже конечной",
        )


def utc_range_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def utc_range_end_exclusive(day: date) -> datetime:
    return datetime.combine(day + timedelta(days=1), time.min, tzinfo=timezone.utc)


def calendar_period_label(
    date_from: date | None,
    date_to: date | None,
) -> tuple[str, str]:
    """
    Возвращает (period_kind, period_label).

    Период финансовой сводки — календарные даты UTC,
    а не игровые дни магазина.
    """
    if date_from is None and date_to is None:
        return (
            "all_history",
            "Вся история операций. Даты операций — календарное время UTC, "
            "это не игровые дни.",
        )

    if date_from and date_to:
        return (
            "calendar_utc",
            (
                f"Календарный период UTC: с {date_from.isoformat()} "
                f"по {date_to.isoformat()} включительно. "
                "Это не игровые дни."
            ),
        )

    if date_from:
        return (
            "calendar_utc",
            (
                f"Календарный период UTC: с {date_from.isoformat()} "
                "без верхней границы. Это не игровые дни."
            ),
        )

    return (
        "calendar_utc",
        (
            f"Календарный период UTC: по {date_to.isoformat()} "
            "включительно, без нижней границы. Это не игровые дни."
        ),
    )

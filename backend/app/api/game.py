
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, load_only

from app.core.database import get_db
from app.models import Store, GameState, GameEvent
from app.schemas.game import (
    GameAdvanceRequest,
    GameStateOut,
    GameEventOut,
)
from app.services.automation import apply_automation
from app.services.customers import simulate_customers
from app.services.demand import apply_demand_adaptation
from app.services.expenses import apply_daily_expenses, iter_advance_segments


router = APIRouter(prefix="/api", tags=["Игровое время"])


def get_or_create_game_state(db: Session, store_id: int) -> GameState:
    state = db.scalar(select(GameState).where(GameState.store_id == store_id))
    if state is not None:
        return state

    try:
        with db.begin_nested():
            state = GameState(
                store_id=store_id,
                day_number=1,
                minute_of_day=480,
                total_minutes=0,
                last_expense_day=0,
            )
            db.add(state)
            db.flush()
    except IntegrityError:
        state = db.scalar(select(GameState).where(GameState.store_id == store_id))

    if state is None:
        raise HTTPException(
            status_code=500,
            detail="Не удалось создать игровые часы",
        )
    return state


def load_existing_game_state(db: Session, store_id: int) -> GameState | None:
    """
    Читает часы без создания записи.

    last_expense_day не выбирается: колонки может не быть
    в ещё не мигрированной базе, а для отображения времени она не нужна.
    """

    try:
        return db.scalar(
            select(GameState)
            .where(GameState.store_id == store_id)
            .options(
                load_only(
                    GameState.id,
                    GameState.store_id,
                    GameState.day_number,
                    GameState.minute_of_day,
                    GameState.total_minutes,
                    GameState.updated_at,
                )
            )
        )
    except ProgrammingError:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail=(
                "Игровые часы не удалось прочитать: "
                "схема базы не совпадает с приложением"
            ),
        )


def format_game_state(state: GameState) -> GameStateOut:
    hours = state.minute_of_day // 60
    minutes = state.minute_of_day % 60

    return GameStateOut(
        id=state.id,
        store_id=state.store_id,
        day_number=state.day_number,
        minute_of_day=state.minute_of_day,
        total_minutes=state.total_minutes,
        current_time=f"{hours:02d}:{minutes:02d}",
        updated_at=state.updated_at,
    )


@router.post(
    "/stores/{store_id}/game",
    response_model=GameStateOut,
    status_code=201,
)
def initialize_game(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    existing = db.scalar(
        select(GameState).where(GameState.store_id == store_id)
    )

    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="Игровые часы для этого магазина уже созданы",
        )

    state = GameState(
        store_id=store_id,
        day_number=1,
        minute_of_day=480,
        total_minutes=0,
    )

    db.add(state)
    db.commit()
    db.refresh(state)

    return format_game_state(state)


@router.get(
    "/stores/{store_id}/game",
    response_model=GameStateOut,
)
def get_game_state(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    state = load_existing_game_state(db, store_id)
    if state is None:
        raise HTTPException(
            status_code=404,
            detail="Игровые часы не созданы",
        )
    return format_game_state(state)


def _advance_clock(state: GameState, minutes: int) -> None:
    total = state.minute_of_day + minutes
    state.day_number += total // 1440
    state.minute_of_day = total % 1440
    state.total_minutes += minutes
    state.updated_at = datetime.now(timezone.utc)


@router.post(
    "/stores/{store_id}/game/advance",
    response_model=GameStateOut,
)
def advance_game_time(
    store_id: int,
    data: GameAdvanceRequest,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    get_or_create_game_state(db, store_id)
    state = db.scalar(
        select(GameState)
        .where(GameState.store_id == store_id)
        .with_for_update()
    )

    if state is None:
        raise HTTPException(
            status_code=404,
            detail="Сначала создайте игровые часы",
        )

    old_day = state.day_number
    old_minute = state.minute_of_day

    try:
        # Часы уже заблокированы. Посетители, расходы и автозакупка
        # идут по отрезкам до закрытия, в одной транзакции.
        automation_days: list[int] = []

        for start_day, start_minute, chunk, closing_day in iter_advance_segments(
            old_day,
            old_minute,
            data.minutes,
        ):
            simulate_customers(
                db=db,
                store_id=store_id,
                start_day=start_day,
                start_minute=start_minute,
                elapsed_minutes=chunk,
            )
            _advance_clock(state, chunk)

            if closing_day is not None:
                apply_daily_expenses(
                    db=db,
                    store_id=store_id,
                    start_day=start_day,
                    start_minute=start_minute,
                    elapsed_minutes=chunk,
                )
                apply_automation(
                    db=db,
                    store_id=store_id,
                    game_day=closing_day,
                )
                automation_days.append(closing_day)

        if state.day_number not in automation_days:
            apply_automation(
                db=db,
                store_id=store_id,
                game_day=state.day_number,
            )

        apply_demand_adaptation(
            db=db,
            store_id=store_id,
            game_day=state.day_number,
        )

        db.commit()
        db.refresh(state)
        return format_game_state(state)

    except Exception:
        db.rollback()
        raise


@router.get(
    "/stores/{store_id}/game/events",
    response_model=list[GameEventOut],
)
def get_game_events(
    store_id: int,
    day_number: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(
            status_code=404,
            detail="Магазин не найден",
        )

    statement = select(GameEvent).where(
        GameEvent.store_id == store_id
    )

    if day_number is not None:
        statement = statement.where(
            GameEvent.day_number == day_number
        )

    events = db.scalars(
        statement
        .order_by(GameEvent.id.desc())
        .limit(limit)
    ).all()

    return events

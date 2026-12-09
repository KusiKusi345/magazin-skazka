
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Store, GameState, GameEvent
from app.schemas.game import (
    GameAdvanceRequest,
    GameStateOut,
    GameEventOut,
)
from app.services.customers import simulate_customers


router = APIRouter(prefix="/api", tags=["Игровое время"])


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

    state = db.scalar(
        select(GameState).where(GameState.store_id == store_id)
    )

    if state is None:
        raise HTTPException(
            status_code=404,
            detail="Игровые часы ещё не созданы",
        )

    return format_game_state(state)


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
        total = state.minute_of_day + data.minutes

        state.day_number += total // 1440
        state.minute_of_day = total % 1440
        state.total_minutes += data.minutes
        state.updated_at = datetime.now(timezone.utc)

        # Часы уже заблокированы. Посетители пишутся в ту же транзакцию.
        simulate_customers(
            db=db,
            store_id=store_id,
            start_day=old_day,
            start_minute=old_minute,
            elapsed_minutes=data.minutes,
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

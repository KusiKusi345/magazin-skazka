from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schema_errors import raise_if_missing_schema
from app.models import Store, GameState
from app.schemas.demand import DemandResetOut, DemandStateOut
from app.services.demand import demand_state, reset_demand_adaptation


router = APIRouter(prefix="/api", tags=["Адаптация спроса"])


@router.get(
    "/stores/{store_id}/demand",
    response_model=DemandStateOut,
)
def get_demand_state(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    try:
        game_day = db.scalar(
            select(GameState.day_number).where(GameState.store_id == store_id)
        ) or 1
        items = demand_state(db, store.id, game_day)
    except ProgrammingError as error:
        db.rollback()
        raise_if_missing_schema(
            error,
            "Адаптация спроса недоступна: в базе нет нужных таблиц",
        )
        raise

    return DemandStateOut(
        store_id=store.id,
        game_day=game_day,
        note=(
            "Коэффициенты меняют только будущий выбор товаров покупателями. "
            "Прошлые операции и продажи не переписываются."
        ),
        items=items,
    )


@router.post(
    "/stores/{store_id}/demand/reset",
    response_model=DemandResetOut,
)
def post_reset_demand(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    state = db.scalar(select(GameState).where(GameState.store_id == store_id))
    game_day = state.day_number if state is not None else 1

    result = reset_demand_adaptation(db, store.id)

    return DemandResetOut(
        store_id=store.id,
        game_day=game_day,
        reset_count=result["reset_count"],
        note=(
            f"Сброшено коэффициентов: {result['reset_count']}. "
            "История продаж, касса и остатки не изменены. "
            "Следующий игровой шаг снова адаптирует спрос."
        ),
        items=demand_state(db, store.id, game_day),
    )

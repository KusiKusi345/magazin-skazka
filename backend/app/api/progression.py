from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.schema_errors import raise_if_missing_schema
from app.models import Store
from app.schemas.progression import NetworkFinanceOut, ProgressionOut
from app.services.progression import (
    network_finance_payload,
    progression_payload,
    upgrade_store,
)


router = APIRouter(prefix="/api", tags=["Развитие"])


@router.get(
    "/stores/{store_id}/progression",
    response_model=ProgressionOut,
)
def get_progression(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")
    try:
        return progression_payload(db, store)
    except ProgrammingError as error:
        db.rollback()
        raise_if_missing_schema(
            error,
            "Развитие недоступно: схема базы не совпадает с приложением",
        )
        raise


@router.post(
    "/stores/{store_id}/progression/upgrade",
    response_model=ProgressionOut,
)
def post_upgrade(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    try:
        store = upgrade_store(db, store_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return progression_payload(db, store)


@router.get(
    "/stores/{store_id}/network/finance",
    response_model=NetworkFinanceOut,
)
def get_network_finance(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    if store.stage != "chain" and store.parent_store_id is None:
        raise HTTPException(
            status_code=400,
            detail="Общая сводка доступна только торговой сети",
        )

    return NetworkFinanceOut(**network_finance_payload(db, store))

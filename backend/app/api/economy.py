
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models import Store, Product, Inventory, Operation
from app.schemas.economy import (
    StoreCreate,
    StoreOut,
    ProductCreate,
    ProductOut,
    TransactionRequest,
    WithdrawalRequest,
    OperationOut,
    InventoryOut,
)
from app.services.economy import create_store, purchase, sell, withdraw


router = APIRouter(prefix="/api", tags=["Экономика"])


@router.post("/stores", response_model=StoreOut, status_code=201)
def create_new_store(
    data: StoreCreate,
    db: Session = Depends(get_db),
):
    try:
        return create_store(
            db=db,
            name=data.name,
            initial_capital=data.initial_capital,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/stores", response_model=list[StoreOut])
def get_stores(db: Session = Depends(get_db)):
    return db.scalars(
        select(Store).order_by(Store.id)
    ).all()


@router.post("/products", response_model=ProductOut, status_code=201)
def create_new_product(
    data: ProductCreate,
    db: Session = Depends(get_db),
):
    product = Product(
        name=data.name.strip(),
        category=data.category.strip(),
        purchase_price=data.purchase_price,
        selling_price=data.selling_price,
    )

    if not product.name:
        raise HTTPException(
            status_code=400,
            detail="Название товара не может быть пустым",
        )

    if not product.category:
        raise HTTPException(
            status_code=400,
            detail="Категория товара не может быть пустой",
        )

    db.add(product)
    db.commit()
    db.refresh(product)

    return product


@router.get("/products", response_model=list[ProductOut])
def get_products(db: Session = Depends(get_db)):
    return db.scalars(
        select(Product)
        .where(Product.is_active.is_(True))
        .order_by(Product.name)
    ).all()


@router.post(
    "/stores/{store_id}/purchases",
    response_model=OperationOut,
    status_code=201,
)
def make_purchase(
    store_id: int,
    data: TransactionRequest,
    db: Session = Depends(get_db),
):
    try:
        return purchase(
            db=db,
            store_id=store_id,
            product_id=data.product_id,
            quantity=data.quantity,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/stores/{store_id}/sales",
    response_model=OperationOut,
    status_code=201,
)
def make_sale(
    store_id: int,
    data: TransactionRequest,
    db: Session = Depends(get_db),
):
    try:
        return sell(
            db=db,
            store_id=store_id,
            product_id=data.product_id,
            quantity=data.quantity,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post(
    "/stores/{store_id}/withdrawals",
    response_model=OperationOut,
    status_code=201,
)
def make_withdrawal(
    store_id: int,
    data: WithdrawalRequest,
    db: Session = Depends(get_db),
):
    try:
        return withdraw(
            db=db,
            store_id=store_id,
            amount=data.amount,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get(
    "/stores/{store_id}/inventory",
    response_model=list[InventoryOut],
)
def get_inventory(
    store_id: int,
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    rows = db.execute(
        select(Inventory, Product)
        .join(Product, Product.id == Inventory.product_id)
        .where(Inventory.store_id == store_id)
        .order_by(Product.name)
    ).all()

    return [
        InventoryOut(
            id=inventory.id,
            product_id=product.id,
            product_name=product.name,
            category=product.category,
            quantity=inventory.quantity,
            average_cost=inventory.average_cost,
            selling_price=product.selling_price,
        )
        for inventory, product in rows
    ]


@router.get(
    "/stores/{store_id}/operations",
    response_model=list[OperationOut],
)
def get_operations(
    store_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    return db.scalars(
        select(Operation)
        .options(selectinload(Operation.items))
        .where(Operation.store_id == store_id)
        .order_by(Operation.created_at.desc(), Operation.id.desc())
        .limit(limit)
    ).all()

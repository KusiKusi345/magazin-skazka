
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Store, Product, Inventory, OperationItem
from app.schemas.economy import (
    StoreCreate,
    StoreOut,
    ProductCreate,
    ProductUpdate,
    ProductOut,
    TransactionRequest,
    WithdrawalRequest,
    OperationOut,
    InventoryOut,
)
from app.services.economy import (
    create_store,
    deposit_from_wallet,
    get_or_create_inventory,
    purchase,
    sell,
    withdraw,
)
from app.services.journal import OPERATION_TYPES, escape_ilike, list_store_operations
from app.services.periods import validate_date_range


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
            parent_store_id=data.parent_store_id,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/stores", response_model=list[StoreOut])
def get_stores(db: Session = Depends(get_db)):
    return db.scalars(
        select(Store).order_by(Store.id)
    ).all()


@router.get("/stores/{store_id}", response_model=StoreOut)
def get_store(store_id: int, db: Session = Depends(get_db)):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")
    return store


def _product_out(
    product: Product,
    inventory: Inventory | None = None,
    *,
    include_stock: bool = False,
) -> ProductOut:
    qty = inventory.quantity if inventory is not None else None
    avg = inventory.average_cost if inventory is not None else None
    return ProductOut(
        id=product.id,
        name=product.name,
        category=product.category,
        description=product.description or "",
        purchase_price=(
            inventory.purchase_price if inventory is not None else product.purchase_price
        ),
        selling_price=(
            inventory.selling_price if inventory is not None else product.selling_price
        ),
        is_active=product.is_active,
        quantity=qty if include_stock else None,
        average_cost=avg if include_stock else None,
        stock_value=(avg * qty) if include_stock and inventory is not None else None,
    )


@router.post("/products", response_model=ProductOut, status_code=201)
def create_new_product(
    data: ProductCreate,
    store_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    name = data.name.strip()
    category = data.category.strip()
    if not name:
        raise HTTPException(
            status_code=400,
            detail="Название товара не может быть пустым",
        )
    if not category:
        raise HTTPException(
            status_code=400,
            detail="Категория товара не может быть пустой",
        )

    product = Product(
        name=name,
        category=category,
        description=(data.description or "").strip(),
        purchase_price=data.purchase_price,
        selling_price=data.selling_price,
    )
    db.add(product)
    db.flush()

    inventory = None
    if store_id is not None:
        store = db.get(Store, store_id)
        if store is None or not store.is_active:
            raise HTTPException(status_code=404, detail="Магазин не найден")
        try:
            inventory = get_or_create_inventory(
                db,
                store,
                product,
                purchase_price=data.purchase_price,
                selling_price=data.selling_price,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    db.commit()
    db.refresh(product)
    if inventory is not None:
        db.refresh(inventory)

    return _product_out(product, inventory, include_stock=inventory is not None)


@router.get("/products", response_model=list[ProductOut])
def get_products(
    q: str | None = Query(default=None, max_length=150),
    category: str | None = Query(default=None, max_length=100),
    store_id: int | None = Query(default=None, gt=0),
    sort_by: str = Query(default="name"),
    sort_dir: str = Query(default="asc"),
    db: Session = Depends(get_db),
):
    if store_id is not None and db.get(Store, store_id) is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    allowed_sort = {"name", "purchase_price", "selling_price", "quantity"}
    if sort_by not in allowed_sort:
        raise HTTPException(status_code=400, detail="Недопустимое поле сортировки")
    if sort_dir not in {"asc", "desc"}:
        raise HTTPException(status_code=400, detail="Недопустимое направление сортировки")

    quantity_col = func.coalesce(Inventory.quantity, 0)
    average_col = func.coalesce(Inventory.average_cost, 0)
    purchase_col = func.coalesce(Inventory.purchase_price, Product.purchase_price)
    selling_col = func.coalesce(Inventory.selling_price, Product.selling_price)
    if store_id is None:
        join_on = and_(Inventory.product_id == Product.id, Inventory.id == -1)
    else:
        join_on = and_(
            Inventory.product_id == Product.id,
            Inventory.store_id == store_id,
        )

    statement = (
        select(Product, quantity_col, average_col, purchase_col, selling_col)
        .outerjoin(Inventory, join_on)
        .where(Product.is_active.is_(True))
    )

    query = (q or "").strip()
    if query:
        pattern = f"%{escape_ilike(query)}%"
        statement = statement.where(Product.name.ilike(pattern, escape="\\"))

    if category:
        statement = statement.where(Product.category == category.strip())

    sort_map = {
        "name": Product.name,
        "purchase_price": purchase_col,
        "selling_price": selling_col,
        "quantity": quantity_col,
    }
    order_col = sort_map[sort_by]
    statement = statement.order_by(
        order_col.desc() if sort_dir == "desc" else order_col.asc()
    )

    rows = db.execute(statement).all()
    result = []
    for product, quantity, average_cost, purchase_price, selling_price in rows:
        qty = int(quantity or 0)
        avg = Decimal(str(average_cost or 0))
        result.append(
            ProductOut(
                id=product.id,
                name=product.name,
                category=product.category,
                description=product.description or "",
                purchase_price=purchase_price,
                selling_price=selling_price,
                is_active=product.is_active,
                quantity=qty if store_id is not None else None,
                average_cost=avg if store_id is not None else None,
                stock_value=(avg * qty) if store_id is not None else None,
            )
        )
    return result


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    data: ProductUpdate,
    store_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")

    if data.name is not None:
        name = data.name.strip()
        if not name:
            raise HTTPException(
                status_code=400,
                detail="Название товара не может быть пустым",
            )
        product.name = name
    if data.category is not None:
        category = data.category.strip()
        if not category:
            raise HTTPException(
                status_code=400,
                detail="Категория товара не может быть пустой",
            )
        product.category = category
    if data.description is not None:
        product.description = data.description.strip()

    inventory = None
    changing_prices = (
        data.purchase_price is not None or data.selling_price is not None
    )
    if changing_prices:
        if store_id is None:
            raise HTTPException(
                status_code=400,
                detail="Чтобы изменить цены, укажите магазин",
            )
        store = db.get(Store, store_id)
        if store is None or not store.is_active:
            raise HTTPException(status_code=404, detail="Магазин не найден")
        try:
            inventory = get_or_create_inventory(
                db,
                store,
                product,
                purchase_price=data.purchase_price,
                selling_price=data.selling_price,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        if data.purchase_price is not None:
            inventory.purchase_price = data.purchase_price
        if data.selling_price is not None:
            inventory.selling_price = data.selling_price
    elif store_id is not None:
        store = db.get(Store, store_id)
        if store is None:
            raise HTTPException(status_code=404, detail="Магазин не найден")
        inventory = db.scalar(
            select(Inventory).where(
                Inventory.store_id == store_id,
                Inventory.product_id == product_id,
            )
        )

    db.commit()
    db.refresh(product)
    if inventory is not None:
        db.refresh(inventory)

    return _product_out(
        product,
        inventory,
        include_stock=store_id is not None,
    )


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Товар не найден")

    has_history = db.scalar(
        select(OperationItem.id).where(
            OperationItem.product_id == product_id
        ).limit(1)
    )
    if has_history is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "Нельзя удалить товар с историей операций. "
                "Он останется в каталоге."
            ),
        )

    product.is_active = False
    db.commit()
    return None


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


@router.post(
    "/stores/{store_id}/deposits",
    response_model=OperationOut,
    status_code=201,
)
def make_deposit(
    store_id: int,
    data: WithdrawalRequest,
    db: Session = Depends(get_db),
):
    try:
        return deposit_from_wallet(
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
    sort_by: str = Query(default="name"),
    sort_dir: str = Query(default="asc"),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    allowed_sort = {"name", "quantity", "selling_price", "average_cost"}
    if sort_by not in allowed_sort or sort_dir not in {"asc", "desc"}:
        raise HTTPException(status_code=400, detail="Недопустимая сортировка склада")

    sort_map = {
        "name": Product.name,
        "quantity": Inventory.quantity,
        "selling_price": Inventory.selling_price,
        "average_cost": Inventory.average_cost,
    }
    order_col = sort_map[sort_by]
    order = order_col.desc() if sort_dir == "desc" else order_col.asc()

    rows = db.execute(
        select(Inventory, Product)
        .join(Product, Product.id == Inventory.product_id)
        .where(Inventory.store_id == store_id)
        .order_by(order)
    ).all()

    return [
        InventoryOut(
            id=inventory.id,
            product_id=product.id,
            product_name=product.name,
            category=product.category,
            quantity=inventory.quantity,
            average_cost=inventory.average_cost,
            purchase_price=inventory.purchase_price,
            selling_price=inventory.selling_price,
            stock_value=inventory.average_cost * inventory.quantity,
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
    q: str | None = Query(default=None, max_length=150),
    operation_type: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)

    if store is None:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    if operation_type and operation_type not in OPERATION_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Неизвестный тип операции",
        )

    validate_date_range(date_from, date_to)

    return list_store_operations(
        db,
        store_id,
        limit=limit,
        search=q,
        operation_type=operation_type,
        date_from=date_from,
        date_to=date_to,
    )

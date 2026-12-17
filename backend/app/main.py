
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

logger = logging.getLogger("magazin-skazka")

from app.api.automation import router as automation_router
from app.api.economy import router as economy_router
from app.api.finance import router as finance_router
from app.api.game import router as game_router
from app.api.demand import router as demand_router
from app.api.progression import router as progression_router

ALLOWED_ORIGINS = [
    "http://localhost:3100",
    "http://127.0.0.1:3100",
    "http://localhost:8100",
    "http://127.0.0.1:8100",
]


app = FastAPI(
    title="Магазин Сказка",
    description="Экономическая игра от ларька до торговой сети",
    version="0.4.1",
)

# Разрешаем frontend обращаться к backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(economy_router)
app.include_router(finance_router)
app.include_router(game_router)
app.include_router(automation_router)
app.include_router(progression_router)
app.include_router(demand_router)


def _russian_validation_message(error: dict) -> str:
    message = str(error.get("msg") or "Некорректные данные")
    location = ".".join(
        str(part)
        for part in error.get("loc", [])
        if part not in {"body", "query", "path"}
    )
    translations = (
        ("Input should be greater than 0", "значение должно быть больше нуля"),
        ("Input should be greater than or equal to 0", "значение не может быть отрицательным"),
        ("Field required", "обязательное поле"),
        ("Input should be a valid integer", "нужно целое число"),
        ("Input should be a valid number", "нужно число"),
        ("Input should be a valid string", "нужна строка"),
        ("String should have at least 1 character", "поле не может быть пустым"),
        ("Value error, ", ""),
    )
    for english, russian in translations:
        if english in message:
            message = message.replace(english, russian)
            break
    if location:
        return f"{location}: {message}"
    return message


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
):
    parts = [_russian_validation_message(item) for item in exc.errors()]
    detail = "; ".join(part for part in parts if part) or "Проверьте введённые данные"
    return JSONResponse(status_code=422, content={"detail": detail})


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
):
    logger.exception("Необработанное исключение в приложении")
    response = JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера"},
    )
    origin = request.headers.get("origin")
    if origin is not None and origin in ALLOWED_ORIGINS:
        response.headers["access-control-allow-origin"] = origin
    return response


@app.get("/")
def root():
    return {
        "message": "Добро пожаловать в Магазин Сказка!",
        "status": "working",
    }


@app.get("/health")
def health():
    return {"status": "ok"}

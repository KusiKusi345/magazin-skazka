
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.economy import router as economy_router
from app.api.finance import router as finance_router
from app.api.game import router as game_router


app = FastAPI(
    title="Магазин Сказка",
    description="Экономическая игра от ларька до торговой сети",
    version="0.4.0",
)

# Разрешаем frontend обращаться к backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3100",
        "http://127.0.0.1:3100",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(economy_router)
app.include_router(finance_router)
app.include_router(game_router)


@app.get("/")
def root():
    return {
        "message": "Добро пожаловать в Магазин Сказка!",
        "status": "working",
    }


@app.get("/health")
def health():
    return {"status": "ok"}

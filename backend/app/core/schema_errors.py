from fastapi import HTTPException
from sqlalchemy.exc import ProgrammingError


def raise_if_missing_schema(error: Exception, message: str) -> None:
    orig = getattr(error, "orig", None)
    name = type(orig).__name__ if orig is not None else ""
    if isinstance(error, ProgrammingError) or name in {
        "UndefinedTable",
        "UndefinedColumn",
    }:
        raise HTTPException(status_code=503, detail=message) from error

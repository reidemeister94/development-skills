"""HTTP routes of the freight backend."""

from typing import Any, Protocol

from fastapi import APIRouter, Depends

from app.repository import LIST_BUONI, LIST_SHIPMENTS


class Database(Protocol):
    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]: ...


def get_db() -> Database:
    raise NotImplementedError("wired at startup")


router = APIRouter()


@router.get("/shipments", tags=["shipments"])
async def list_shipments(db: Database = Depends(get_db)) -> list[dict[str, Any]]:
    return await db.fetch(LIST_SHIPMENTS)


@router.get("/buoni", tags=["buoni"])
async def list_buoni(db: Database = Depends(get_db)) -> list[dict[str, Any]]:
    return await db.fetch(LIST_BUONI)

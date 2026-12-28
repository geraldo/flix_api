from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import settings


async def configure_connection(conn: AsyncConnection) -> None:
    await conn.execute(f"SET search_path TO {settings.db_schema}, public;")
    await conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    conninfo = f"service={settings.pg_service}"
    pool = AsyncConnectionPool(
        conninfo=conninfo,
        min_size=settings.pool_min_size,
        max_size=settings.pool_max_size,
        configure=configure_connection,
        kwargs={"row_factory": dict_row},
        open=False,
    )
    await pool.open(wait=True)
    app.state.pool = pool
    try:
        yield
    finally:
        await pool.close()


def get_pool(request: Request) -> AsyncConnectionPool:
    return request.app.state.pool


DBPool = Annotated[AsyncConnectionPool, Depends(get_pool)]
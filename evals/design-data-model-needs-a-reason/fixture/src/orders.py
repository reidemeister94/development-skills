from asyncpg import Connection

INSERT_ORDER = "INSERT INTO orders (customer_code) VALUES ($1) RETURNING id"


async def create_order(conn: Connection, customer_code: str) -> int:
    return await conn.fetchval(INSERT_ORDER, customer_code)

import psycopg
from psycopg.rows import dict_row

from app.database import STATE_LOCK


def checkpoint_serializer():
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    return JsonPlusSerializer(allowed_msgpack_modules=[])


def setup_postgres_checkpoints(dsn: str) -> None:
    from langgraph.checkpoint.postgres import PostgresSaver

    # LangGraph runs concurrent index DDL during setup, so it requires autocommit.
    with psycopg.connect(dsn, autocommit=True, connect_timeout=5, row_factory=dict_row) as connection:
        connection.execute("SET lock_timeout = '10s'")
        connection.execute("SELECT pg_advisory_lock(%s)", (STATE_LOCK,))
        PostgresSaver(connection, serde=checkpoint_serializer()).setup()

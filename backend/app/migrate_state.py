"""Offline import of a Custodian SQLite database and its companion checkpoints."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from psycopg.types.json import Jsonb

from app.checkpoints import checkpoint_serializer, setup_postgres_checkpoints
from app.database import IDENTITY_COLUMNS, Database, PostgresConnection

# In foreign-key order. Original payments must likewise precede reversals.
TABLES = (
    "invoices", "invoice_numbers", "vendors", "purchase_orders", "receipts", "decisions",
    "payments", "settled_receipts", "ledger", "audit", "notifications", "agent_runs",
    "tenant_policy_versions", "switches", "demo_sessions",
)
CHECKPOINT_TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


def copy_tables(source: sqlite3.Connection, target: PostgresConnection) -> dict[str, int]:
    counts = {}
    for table in TABLES:
        columns = [row[1] for row in source.execute(f"PRAGMA main.table_info({table})")]
        if not columns:
            raise ValueError(f"SQLite source is missing table {table}")
        if any(not column.isascii() or not column.replace("_", "").isalnum() for column in columns):
            raise ValueError(f"Unexpected SQLite column name in {table}")
        names = ",".join(f'"{column}"' for column in columns)
        order = " ORDER BY reverses IS NOT NULL" if table == "payments" else ""
        with closing(source.execute(f"SELECT {names} FROM main.{table}{order}")) as rows:
            placeholders = ",".join("?" for _ in columns)
            count = 0
            while batch := rows.fetchmany(128):
                target.executemany(f"INSERT INTO {table} ({names}) VALUES ({placeholders})", batch)
                count += len(batch)
        if target.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != count:
            raise ValueError(f"Row count mismatch for {table}")
        counts[table] = count
        if column := IDENTITY_COLUMNS.get(table):
            next_id = target.execute(f"SELECT greatest(coalesce(max({column}),0),0)+1 FROM {table}").fetchone()[0]
            target.execute(f"ALTER TABLE {table} ALTER COLUMN {column} RESTART WITH {int(next_id)}")
    return counts


def copy_checkpoints(source: sqlite3.Connection, target: PostgresConnection) -> dict[str, int]:
    serializer = checkpoint_serializer()
    count = 0
    for thread, namespace, checkpoint_id, parent, tag, payload, metadata in source.execute(
        "SELECT thread_id,checkpoint_ns,checkpoint_id,parent_checkpoint_id,type,checkpoint,metadata "
        "FROM graph.checkpoints ORDER BY thread_id,checkpoint_ns,checkpoint_id"
    ):
        checkpoint = serializer.loads_typed((tag, payload))
        if checkpoint["id"] != checkpoint_id:
            raise ValueError("SQLite checkpoint ID does not match its payload")
        # SQLite stores all channel values in the checkpoint. The PostgreSQL saver stores
        # serialized channel blobs keyed by version, with structural data in JSONB.
        values = checkpoint.pop("channel_values")
        target.execute("INSERT INTO checkpoints "
                       "(thread_id,checkpoint_ns,checkpoint_id,parent_checkpoint_id,checkpoint,metadata) "
                       "VALUES(?,?,?,?,?,?)",
                       (thread, namespace, checkpoint_id, parent, Jsonb(checkpoint),
                        Jsonb(json.loads(metadata) if metadata is not None else {})))
        target.executemany("INSERT INTO checkpoint_blobs(thread_id,checkpoint_ns,channel,version,type,blob) "
                           "VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING", [
            (thread, namespace, channel, str(checkpoint["channel_versions"][channel]), *serializer.dumps_typed(value))
            for channel, value in values.items()
        ])
        count += 1

    columns = {row[1] for row in source.execute("PRAGMA graph.table_info(writes)")}
    task_path = "task_path" if "task_path" in columns else "''"
    writes = 0
    with closing(source.execute("SELECT thread_id,checkpoint_ns,checkpoint_id,task_id,"
                                f"{task_path},idx,channel,type,value FROM graph.writes")) as rows:
        while batch := rows.fetchmany(512):
            target.executemany("INSERT INTO checkpoint_writes "
                               "(thread_id,checkpoint_ns,checkpoint_id,task_id,task_path,idx,channel,type,blob) "
                               "VALUES(?,?,?,?,?,?,?,?,?)", batch)
            writes += len(batch)
    if (target.execute("SELECT count(*) FROM checkpoints").fetchone()[0] != count
            or target.execute("SELECT count(*) FROM checkpoint_writes").fetchone()[0] != writes):
        raise ValueError("Checkpoint row counts do not match the SQLite source")
    return {"checkpoints": count, "checkpoint_writes": writes}


def import_state(path: Path, dsn: str, *, engine: str = "langgraph") -> dict[str, int]:
    if not dsn or engine not in {"langgraph", "local"}:
        raise ValueError("Provide a PostgreSQL DSN and choose langgraph or local")
    path = path.resolve(strict=True)
    graph = path.with_suffix(".checkpoints.sqlite3")
    graph_exists = graph.exists()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        if graph_exists:
            source.execute("ATTACH DATABASE ? AS graph", (graph.as_uri() + "?mode=ro",))
        source.execute("BEGIN")
        has_checkpoints = graph_exists and source.execute(
            "SELECT count(*) FROM graph.sqlite_schema WHERE type='table' AND name='checkpoints'"
        ).fetchone()[0] > 0
        for schema in ("main", "graph") if has_checkpoints else ("main",):
            if (source.execute(f"PRAGMA {schema}.quick_check").fetchall() != [("ok",)]
                    or source.execute(f"PRAGMA {schema}.foreign_key_check").fetchone()):
                raise ValueError(f"SQLite source failed integrity checks in {schema}")
        graph_threads = set()
        if has_checkpoints:
            graph_threads = {row[0] for row in source.execute(
                "SELECT DISTINCT thread_id FROM graph.checkpoints WHERE checkpoint_ns=''"
            )}
        for invoice, status, recorded_engine in source.execute(
            "SELECT i.id,i.status,json_extract(a.detail,'$.engine') FROM invoices i "
            "LEFT JOIN audit a ON a.invoice_id=i.id AND a.tenant=i.tenant AND a.kind='evidence_recorded'"
        ):
            if recorded_engine == "langgraph" and invoice not in graph_threads:
                raise ValueError("LangGraph checkpoint is missing from the companion SQLite database")
            if status in {"awaiting_approval", "queued", "processing"}:
                if (engine == "local" and invoice in graph_threads) or (
                    engine == "langgraph" and recorded_engine == "sqlite-state-machine"
                ):
                    raise ValueError("Selected engine differs from the engine of an in-flight invoice")
                if status == "awaiting_approval" and (
                    not recorded_engine or (engine == "langgraph" and not source.execute(
                        "SELECT 1 FROM graph.writes WHERE thread_id=? AND checkpoint_ns='' AND channel='__interrupt__' "
                        "AND checkpoint_id=(SELECT max(checkpoint_id) FROM graph.checkpoints "
                        "WHERE thread_id=? AND checkpoint_ns='')", (invoice, invoice)
                    ).fetchone())
                ):
                    raise ValueError("Pending approval is missing its workflow state")

        database = Database(dsn=dsn)
        setup_postgres_checkpoints(dsn)
        with database.open(write=True) as target:
            assert isinstance(target, PostgresConnection)
            for table in (*TABLES, *CHECKPOINT_TABLES):
                if target.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise ValueError("PostgreSQL target already contains Custodian state")
            counts = copy_tables(source, target)
            counts.update(copy_checkpoints(source, target) if has_checkpoints else {"checkpoints": 0, "checkpoint_writes": 0})
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="SQLite database with its companion checkpoint file beside it")
    parser.add_argument("--engine", default="langgraph", choices=("langgraph", "local"))
    parser.add_argument("--offline", action="store_true", help="Confirm all source and target API and workers are stopped")
    args = parser.parse_args()
    dsn = os.getenv("CUSTODIAN_STATE_DSN", "")
    if not args.offline or not dsn:
        parser.error("Stop both deployments, put the destination DSN in CUSTODIAN_STATE_DSN and pass --offline")
    print(json.dumps(import_state(args.source, dsn, engine=args.engine), sort_keys=True))


if __name__ == "__main__":
    main()

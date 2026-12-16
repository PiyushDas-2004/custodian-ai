import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, SupportsIndex, overload

import psycopg

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, filename TEXT NOT NULL, document BLOB NOT NULL,
 mime TEXT NOT NULL, submitted_by TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, extracted TEXT, findings TEXT NOT NULL DEFAULT '[]', risk TEXT,
 citations TEXT NOT NULL DEFAULT '[]', route TEXT, payment_ref TEXT, attempts INTEGER NOT NULL DEFAULT 0,
 active_at TEXT, approval TEXT, evidence_at TEXT
);
CREATE INDEX IF NOT EXISTS invoice_queue ON invoices(status, created_at);
CREATE INDEX IF NOT EXISTS invoice_tenant ON invoices(tenant, created_at);
CREATE TABLE IF NOT EXISTS invoice_numbers (
 tenant TEXT NOT NULL, vendor TEXT NOT NULL, number TEXT NOT NULL, invoice TEXT UNIQUE NOT NULL,
 PRIMARY KEY (tenant, vendor, number), FOREIGN KEY (invoice) REFERENCES invoices(id)
);
CREATE TABLE IF NOT EXISTS vendors (
 id TEXT, tenant TEXT, name TEXT NOT NULL, status TEXT NOT NULL, account_ref TEXT NOT NULL,
 created_at TEXT NOT NULL, PRIMARY KEY (tenant, id)
);
CREATE TABLE IF NOT EXISTS purchase_orders (
 id TEXT, tenant TEXT, vendor TEXT NOT NULL, currency TEXT NOT NULL, price_cents INTEGER NOT NULL,
 quantity INTEGER NOT NULL, PRIMARY KEY (tenant,id), FOREIGN KEY (tenant,vendor) REFERENCES vendors(tenant,id)
);
CREATE TABLE IF NOT EXISTS receipts (
 tenant TEXT, po TEXT, quantity INTEGER NOT NULL, PRIMARY KEY(tenant,po),
 FOREIGN KEY (tenant,po) REFERENCES purchase_orders(tenant,id)
);
CREATE TABLE IF NOT EXISTS decisions (
 id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, invoice_id TEXT NOT NULL REFERENCES invoices(id),
 action TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS decisions_invoice ON decisions(tenant, invoice_id, id);
CREATE TABLE IF NOT EXISTS payments (
 reference TEXT PRIMARY KEY, tenant TEXT NOT NULL, invoice_id TEXT NOT NULL REFERENCES invoices(id),
 cents INTEGER NOT NULL CHECK(cents > 0), currency TEXT NOT NULL, idempotency_key TEXT NOT NULL,
 reverses TEXT UNIQUE REFERENCES payments(reference), created_at TEXT NOT NULL,
 UNIQUE(tenant, idempotency_key)
);
CREATE UNIQUE INDEX IF NOT EXISTS payment_invoice ON payments(invoice_id) WHERE reverses IS NULL;
CREATE TABLE IF NOT EXISTS settled_receipts (
 tenant TEXT NOT NULL, po TEXT NOT NULL, payment TEXT NOT NULL UNIQUE REFERENCES payments(reference),
 PRIMARY KEY(tenant, po), FOREIGN KEY(tenant,po) REFERENCES receipts(tenant,po)
);
CREATE TABLE IF NOT EXISTS ledger (
 id INTEGER PRIMARY KEY, payment TEXT REFERENCES payments(reference), account TEXT NOT NULL,
 cents INTEGER NOT NULL CHECK(cents != 0), UNIQUE(payment, account)
);
CREATE TABLE IF NOT EXISTS audit (
 sequence INTEGER PRIMARY KEY, tenant TEXT NOT NULL, invoice_id TEXT, actor TEXT NOT NULL,
 kind TEXT NOT NULL, at TEXT NOT NULL, detail TEXT NOT NULL, previous TEXT NOT NULL, hash TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_tenant ON audit(tenant, sequence);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, invoice_id TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL,
 message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_runs (
 id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, invoice_id TEXT NOT NULL REFERENCES invoices(id),
 stage TEXT NOT NULL, outcome TEXT NOT NULL, duration_ms REAL NOT NULL, at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS agent_runs_tenant ON agent_runs(tenant,id);
CREATE TABLE IF NOT EXISTS tenant_policy_versions (
 tenant TEXT NOT NULL, policy_id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version > 0),
 title TEXT NOT NULL, effective TEXT NOT NULL, roles TEXT NOT NULL, clauses TEXT NOT NULL,
 editor TEXT NOT NULL, published_at TEXT NOT NULL, PRIMARY KEY(tenant,policy_id,version)
);
CREATE TABLE IF NOT EXISTS switches (tenant TEXT PRIMARY KEY, stopped INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS demo_sessions (
 digest TEXT PRIMARY KEY, tenant TEXT NOT NULL, subject TEXT NOT NULL, role TEXT NOT NULL, expires INTEGER NOT NULL
);
"""
JSON_COLUMNS = {"extracted", "findings", "risk", "citations", "detail", "approval"}
IDENTITY_COLUMNS = {"decisions": "id", "ledger": "id", "notifications": "id", "agent_runs": "id"}
STATE_LOCK = 476593031
WORKFLOW_LOCK_NAMESPACE = 476593032
DATABASE_ERRORS = (sqlite3.Error, psycopg.Error)


class PostgresRow(tuple[Any, ...]):
    columns: tuple[str, ...]

    def __new__(cls, values, columns):
        row = super().__new__(cls, values)
        row.columns = columns
        return row

    @overload
    def __getitem__(self, key: str | SupportsIndex, /) -> Any: ...

    @overload
    def __getitem__(self, key: slice, /) -> tuple[Any, ...]: ...

    def __getitem__(self, key: str | SupportsIndex | slice, /) -> Any:
        return super().__getitem__(self.columns.index(key) if isinstance(key, str) else key)

    def keys(self) -> tuple[str, ...]:
        return self.columns


def postgres_row(cursor):
    columns = tuple(column.name for column in cursor.description or ())
    return lambda values: PostgresRow(values, columns)


class PostgresConnection:
    def __init__(self, connection: psycopg.Connection[PostgresRow]):
        self.connection = connection

    def execute(self, sql: str, params=()):
        return self.connection.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql: str, params) -> None:
        with self.connection.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), params)


Connection = sqlite3.Connection | PostgresConnection
Row = sqlite3.Row | PostgresRow


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def pack(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def row_dict(row: Row) -> dict:
    return {
        key: json.loads(row[key]) if key in JSON_COLUMNS and row[key] is not None else row[key]
        for key in row.keys() if key != "document"
    }


class Database:
    def __init__(self, path: str | Path = ".custodian/custodian.sqlite3", *, dsn: str = ""):
        self.dsn = dsn
        self.path = None
        if dsn:
            schema = (SCHEMA.replace("INTEGER", "BIGINT").replace("BLOB", "BYTEA")
                      .replace("REAL", "DOUBLE PRECISION")
                      .replace("id BIGINT PRIMARY KEY", "id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"))
            with self.open(write=True) as db:
                for statement in schema.split(";"):
                    if statement.strip():
                        db.execute(statement)
            return
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.open_sqlite() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def open(self, write: bool = False) -> Iterator[Connection]:
        if self.dsn:
            with psycopg.connect(self.dsn, autocommit=True, connect_timeout=5, row_factory=postgres_row) as connection:
                db = PostgresConnection(connection)
                if write:
                    with connection.transaction():
                        connection.execute("SET LOCAL lock_timeout = '10s'")
                        # Match SQLite's single writer for audit-chain and settlement read/modify/write operations.
                        connection.execute("SELECT pg_advisory_xact_lock(%s)", (STATE_LOCK,))
                        yield db
                else:
                    yield db
        else:
            with self.open_sqlite(write) as sqlite:
                yield sqlite

    @contextmanager
    def workflow_lock(self, invoice_id: str) -> Iterator[bool]:
        """Keep a PostgreSQL session lock for the lifetime of one graph execution."""
        with psycopg.connect(self.dsn, autocommit=True, connect_timeout=5) as connection:
            row = connection.execute("SELECT pg_try_advisory_lock(%s, hashtext(%s))",
                                     (WORKFLOW_LOCK_NAMESPACE, invoice_id)).fetchone()
            assert row is not None
            yield row[0]

    @contextmanager
    def open_sqlite(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        assert self.path is not None
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def seed_register(db: Connection, tenant: str) -> None:
        db.executemany("INSERT INTO vendors VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING", [
            ("V-100", tenant, "Northstar Office Supply", "active", "SANDBOX-100", "2022-01-01"),
            ("V-200", tenant, "Harborline Procurement", "blocked", "SANDBOX-200", "2024-09-12"),
        ])
        db.executemany("INSERT INTO purchase_orders VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING", [
            ("PO-100", tenant, "V-100", "USD", 100000, 1),
            ("PO-200", tenant, "V-100", "USD", 1200000, 1),
            ("PO-300", tenant, "V-200", "USD", 100000, 1),
        ])
        db.executemany("INSERT INTO receipts VALUES(?,?,?) ON CONFLICT DO NOTHING", [
            (tenant, po, 1) for po in ("PO-100", "PO-200", "PO-300")
        ])

    def json_text(self, column: str, key: str) -> str:
        if self.dsn:
            return f"({column}::json ->> '{key}')"
        return f"json_extract({column},'$.{key}')"

    def contains(self, field: str) -> str:
        if self.dsn:
            return f"strpos(lower({field}),lower(?))>0"
        return f"instr(lower({field}),lower(?))>0"


def record(db: Connection, tenant: str, invoice_id: str | None, actor: str, kind: str, detail: dict) -> None:
    last = db.execute("SELECT sequence,hash FROM audit WHERE tenant=? ORDER BY sequence DESC LIMIT 1", (tenant,)).fetchone()
    sequence = db.execute("SELECT coalesce(max(sequence),0)+1 FROM audit").fetchone()[0]
    body = dict(sequence=sequence, tenant=tenant, invoice_id=invoice_id, actor=actor, kind=kind,
                at=now(), detail=detail, previous=last["hash"] if last else "0" * 64)
    digest = hashlib.sha256(pack(body).encode()).hexdigest()
    db.execute(
        "INSERT INTO audit VALUES(?,?,?,?,?,?,?,?,?)",
        (sequence, tenant, invoice_id, actor, kind, body["at"], pack(detail), body["previous"], digest),
    )


def verify_audit(events: list[dict]) -> bool:
    previous = "0" * 64
    for event in events:
        body = {key: value for key, value in event.items() if key != "hash"}
        digest = hashlib.sha256(pack(body).encode()).hexdigest()
        if body["previous"] != previous or event["hash"] != digest:
            return False
        previous = digest
    return True


def notify(db: Connection, tenant: str, invoice: str, kind: str, message: str) -> None:
    db.execute("INSERT INTO notifications(tenant,invoice_id,kind,at,message) VALUES(?,?,?,?,?)",
               (tenant, invoice, kind, now(), message))


def stopped(db: Connection, tenant: str) -> bool:
    row = db.execute("SELECT stopped FROM switches WHERE tenant=?", (tenant,)).fetchone()
    return bool(row and row[0])


def configured_db() -> Database:
    return Database(os.getenv("CUSTODIAN_DB", ".custodian/custodian.sqlite3"),
                    dsn=os.getenv("CUSTODIAN_STATE_DSN", ""))

import os
from functools import lru_cache
from uuid import UUID

import psycopg
from celery import Celery

from app.database import Database
from app.workflow import Workflow

broker = os.environ["CUSTODIAN_REDIS_URL"]
if not broker.startswith(("redis://", "rediss://")):
    raise ValueError("CUSTODIAN_REDIS_URL must point to a Redis broker")

app = Celery("custodian", broker=broker)
app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_default_queue="custodian.workflows",
    task_ignore_result=True,
    task_time_limit=240,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 600},
    worker_prefetch_multiplier=1,
    worker_cancel_long_running_tasks_on_connection_loss=True,
    beat_schedule={"scan-invoice-queue": {
        "task": "custodian.scan", "schedule": 2.0, "options": {"expires": 15},
    }},
)


@lru_cache(maxsize=1)
def workflow() -> Workflow:
    # Called inside a worker process, after Celery forks.
    dsn = os.environ["CUSTODIAN_STATE_DSN"]
    if not dsn:
        raise ValueError("Celery requires a PostgreSQL state database")
    return Workflow(Database(dsn=dsn))


@app.task(name="custodian.scan")
def scan() -> None:
    for invoice_id in workflow().ready_invoices():
        process.apply_async(args=[invoice_id], expires=300)


@app.task(name="custodian.process", acks_late=True, reject_on_worker_lost=True,
          autoretry_for=(psycopg.OperationalError,), retry_backoff=True, max_retries=3)
def process(invoice_id: str) -> None:
    try:
        canonical = UUID(invoice_id).hex
    except (ValueError, TypeError, AttributeError):
        return
    if canonical == invoice_id:
        workflow().run_once(invoice_id)

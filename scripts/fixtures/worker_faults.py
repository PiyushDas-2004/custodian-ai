"""Faults loaded only by the isolated distributed integration containers."""

import logging
import os

from app.workflow import Workflow
from celery.signals import task_prerun

LOGGER = logging.getLogger(__name__)
original_payment = Workflow.payment


def faulted_payment(self, state):
    invoice_id = state["invoice_id"]
    with self.db.open() as db:
        row = self.get(db, invoice_id)
    if row["filename"] == "demo-standard.pdf" and row["attempts"] == 1:
        LOGGER.warning("test-worker-loss-before-commit %s", invoice_id)
        os._exit(74)
    if row["filename"] == "demo-high_value.pdf" and row["attempts"] == 1:
        LOGGER.warning("test-retry-before-commit %s", invoice_id)
        raise RuntimeError("synthetic transient payment failure")
    result = original_payment(self, state)
    if row["filename"] == "demo-high_value.pdf" and row["attempts"] == 2:
        LOGGER.warning("test-worker-loss-after-commit %s", invoice_id)
        os._exit(75)
    return result


@task_prerun.connect
def observe_redelivery(task=None, args=None, **kwargs):
    if task.name == "custodian.process" and task.request.delivery_info.get("redelivered"):
        LOGGER.warning("test-broker-redelivery %s", args[0])


Workflow.payment = faulted_payment

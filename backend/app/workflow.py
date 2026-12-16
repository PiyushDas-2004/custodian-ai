import logging
import os
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from threading import Event, Thread
from time import perf_counter
from typing import Any, TypedDict

from psycopg import Connection as PostgresSession
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from app.checkpoints import checkpoint_serializer, setup_postgres_checkpoints
from app.database import DATABASE_ERRORS, Connection, Database, Row, notify, now, pack, record, row_dict, stopped
from app.fraud import assess
from app.governance import POLICY_VERSION, Denied, PolicyUnavailable, route_for
from app.intelligence import DocumentError, extract_invoice, read_document
from app.model_advisory import summarize
from app.payables import finding, post_payment, validate
from app.rag import search

LOGGER = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
LEASE = timedelta(minutes=5)
QUEUE_READY = ("((i.status='queued' AND (i.active_at IS NULL OR i.active_at<=?)) OR "
               "(i.status='processing' AND i.active_at<?))")


class State(TypedDict, total=False):
    invoice_id: str
    fields: dict
    findings: list[dict]
    cents: int
    risk: dict
    citations: list[dict]
    route: str
    decision: str


class Workflow:
    def __init__(self, database: Database):
        self.db = database
        self.engine = "langgraph"
        self.graph: Any = None
        self.checkpoints: sqlite3.Connection | ConnectionPool[PostgresSession[DictRow]] | None = None
        self.retry_delay_ms = max(0, min(30000, int(os.getenv("CUSTODIAN_RETRY_DELAY_MS", "250"))))
        choice = os.getenv("CUSTODIAN_ENGINE", "auto")
        if choice == "local":
            self.engine = "postgres-state-machine" if database.dsn else "sqlite-state-machine"
            return
        if choice not in ("auto", "langgraph"):
            raise ValueError("Unknown CUSTODIAN_ENGINE")
        try:
            self.build_graph()
        except ImportError:
            if choice == "langgraph" or database.dsn:
                raise
            self.engine = "sqlite-state-machine"
            LOGGER.warning("LangGraph unavailable, using the local persisted state machine")

    def build_graph(self) -> None:
        from langgraph.checkpoint.base import BaseCheckpointSaver
        from langgraph.checkpoint.postgres import PostgresSaver
        from langgraph.checkpoint.sqlite import SqliteSaver
        from langgraph.graph import END, START, StateGraph
        from langchain_core.runnables import RunnableLambda

        serializer = checkpoint_serializer()
        saver: BaseCheckpointSaver
        if self.db.dsn:
            setup_postgres_checkpoints(self.db.dsn)
            pool: ConnectionPool[PostgresSession[DictRow]] = ConnectionPool(
                self.db.dsn, min_size=0, max_size=4, timeout=10, open=True,
                kwargs={"autocommit": True, "connect_timeout": 5, "row_factory": dict_row},
            )
            self.checkpoints = pool
            saver = PostgresSaver(pool, serde=serializer)
        else:
            assert self.db.path is not None
            checkpoints = sqlite3.connect(self.db.path.with_suffix(".checkpoints.sqlite3"), check_same_thread=False)
            self.checkpoints = checkpoints
            saver = SqliteSaver(checkpoints, serde=serializer)
        graph = StateGraph(State)
        nodes = {
            "supervisor": self.supervise, "document_intelligence": self.document,
            "invoice_validation": self.validation, "fraud_detection": self.fraud,
            "compliance_retrieval": self.retrieval, "risk_assessment": self.risk,
            "approval_routing": self.routing, "audit_governance": self.audit,
            "sandbox_payment": self.payment, "notification_reporting": self.reporting,
            "human_review": self.review,
        }
        for name, node in nodes.items():
            graph.add_node(name, RunnableLambda(self.instrument(name, node)))
        stages = list(nodes)[:8]
        graph.add_edge(START, stages[0])
        for before, after in zip(stages, stages[1:]):
            graph.add_edge(before, after)
        graph.add_conditional_edges("audit_governance", self.next_stage,
                                    {"human_review": "human_review", "sandbox_payment": "sandbox_payment",
                                     "notification_reporting": "notification_reporting"})
        graph.add_conditional_edges("human_review", lambda state: state["decision"],
                                    {"approve": "sandbox_payment", "reject": "notification_reporting",
                                     "request_info": "notification_reporting"})
        graph.add_edge("sandbox_payment", "notification_reporting")
        graph.add_edge("notification_reporting", END)
        self.graph = graph.compile(checkpointer=saver)

    def instrument(self, stage: str, node: Callable[[State], State]) -> Callable[[State], State]:
        @wraps(node)
        def run(state: State) -> State:
            started = perf_counter()
            outcome = "completed"
            try:
                return node(state)
            except Exception as error:
                outcome = "waiting" if type(error).__name__ == "GraphInterrupt" else "failed"
                raise
            finally:
                duration = round((perf_counter() - started) * 1000, 3)
                with self.db.open(write=True) as db:
                    invoice = self.get(db, state["invoice_id"])
                    db.execute("INSERT INTO agent_runs(tenant,invoice_id,stage,outcome,duration_ms,at) "
                               "VALUES(?,?,?,?,?,?)",
                               (invoice["tenant"], invoice["id"], stage, outcome, duration, now()))
        return run

    def get(self, db: Connection, invoice_id: str) -> Row:
        row = db.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if row is None:
            raise LookupError("Workflow invoice not found")
        return row

    def supervise(self, state: State) -> State:
        with self.db.open() as db:
            row = self.get(db, state["invoice_id"])
            if row["status"] != "processing" or stopped(db, row["tenant"]):
                raise Denied("Workflow is stopped or inactive")
        return {}

    def document(self, state: State) -> State:
        with self.db.open() as db:
            row = self.get(db, state["invoice_id"])
        try:
            pages = read_document(row["document"], row["filename"])
            fields = extract_invoice(pages)
        except DocumentError as error:
            return {"fields": {}, "findings": [finding("DOCUMENT_UNREADABLE", str(error))]}
        # Raw page content is kept out of graph state and agent/audit logs.
        return {"fields": fields}

    def validation(self, state: State) -> State:
        with self.db.open() as db:
            row = self.get(db, state["invoice_id"])
            findings, cents = validate(db, row["tenant"], row["id"], state["fields"])
        return {"findings": [*state.get("findings", []), *findings], "cents": cents}

    def fraud(self, state: State) -> State:
        with self.db.open() as db:
            row = self.get(db, state["invoice_id"])
            vendor = db.execute("SELECT created_at FROM vendors WHERE tenant=? AND id=?",
                                (row["tenant"], state["fields"].get("vendor_id"))).fetchone()
            history = [
                row_dict(item)["extracted"] for item in db.execute(
                    "SELECT extracted FROM invoices WHERE tenant=? AND id<>? AND extracted IS NOT NULL "
                    "ORDER BY created_at DESC LIMIT 100", (row["tenant"], row["id"])
                )
            ]
        features = {**state["fields"], "vendor_created_at": vendor["created_at"] if vendor else None}
        return {"risk": assess(features, state["findings"], history)}

    def retrieval(self, state: State) -> State:
        topics = ["accounts payable invoice three-way match approval payment limits"]
        if state["risk"]["category"] != "low":
            topics.append("suspected fraud vendor controls escalation")
        with self.db.open() as db:
            row = self.get(db, state["invoice_id"])
            citations = search(" ".join(topics), row["tenant"], role="compliance", limit=4)
        return {"citations": citations}

    def risk(self, state: State) -> State:
        result = dict(state["risk"])
        result["score_type"] = "triage_score"
        result["extraction_confidence"] = state["fields"].get("confidence")
        result["policy_version"] = POLICY_VERSION
        result["advisory"] = summarize(state["fields"], result)
        if not state["citations"]:
            result["category"] = "high"
            result["indicators"] = [*result.get("indicators", []), "No policy evidence returned"]
        return {"risk": result}

    def routing(self, state: State) -> State:
        return {"route": route_for(state["cents"], state["findings"], state["risk"], state["citations"])}

    def audit(self, state: State) -> State:
        invoice_id = state["invoice_id"]
        with self.db.open(write=True) as db:
            row = self.get(db, invoice_id)
            if row["evidence_at"]:
                stored = row_dict(row)
                return {"route": stored["route"], "findings": stored["findings"]}
            tenant = row["tenant"]
            route = state["route"]
            fields = state["fields"]
            findings = state["findings"]
            current_findings, _ = validate(db, tenant, invoice_id, fields)
            if any(item["code"] == "DUPLICATE" for item in current_findings) and not any(
                item["code"] == "DUPLICATE" for item in findings
            ):
                findings = [*findings, finding("DUPLICATE", "Vendor invoice number has already been registered")]
                route = "reject"
            if route in {"automatic", "standard", "senior", "compliance"}:
                db.execute("INSERT INTO invoice_numbers VALUES(?,?,?,?)",
                           (tenant, fields["vendor_id"], fields["invoice_number"].strip().upper(), invoice_id))
            timestamp = now()
            db.execute("UPDATE invoices SET extracted=?,findings=?,risk=?,citations=?,route=?,evidence_at=?,updated_at=? WHERE id=?",
                       (pack(fields), pack(findings), pack(state["risk"]), pack(state["citations"]), route,
                        timestamp, timestamp, invoice_id))
            record(db, tenant, invoice_id, "governance-agent", "evidence_recorded", {
                "route": route, "policy_version": POLICY_VERSION, "findings": findings,
                "score": state["risk"]["score"],
                "citations": [item["id"] for item in state["citations"]],
                "engine": self.engine, "extraction_model": fields.get("model", "offline"),
                "advisory": {key: value for key, value in state["risk"]["advisory"].items() if key != "observation"},
            })
        return {"route": route, "findings": findings}

    @staticmethod
    def next_stage(state: State) -> str:
        if state["route"] == "automatic":
            return "sandbox_payment"
        if state["route"] in {"reject", "information"}:
            return "notification_reporting"
        return "human_review"

    @staticmethod
    def review(state: State) -> State:
        from langgraph.types import interrupt

        result = interrupt({"invoice_id": state["invoice_id"], "route": state["route"]})
        if result not in {"approve", "reject", "request_info"}:
            raise ValueError("Invalid workflow decision")
        return {"decision": result}

    def payment(self, state: State) -> State:
        with self.db.open(write=True) as db:
            row = self.get(db, state["invoice_id"])
            post_payment(db, row, engine=self.engine)
        return {}

    def reporting(self, state: State) -> State:
        invoice_id = state["invoice_id"]
        with self.db.open(write=True) as db:
            row = self.get(db, invoice_id)
            target = {"reject": "rejected", "request_info": "needs_information"}.get(state.get("decision", ""))
            if not target:
                target = {"reject": "rejected", "information": "needs_information"}.get(state["route"], row["status"])
            if target != row["status"]:
                db.execute("UPDATE invoices SET status=?,updated_at=? WHERE id=?", (target, now(), invoice_id))
            prior = db.execute("SELECT 1 FROM notifications WHERE tenant=? AND invoice_id=? AND kind=?",
                               (row["tenant"], invoice_id, target)).fetchone()
            if not prior:
                notify(db, row["tenant"], invoice_id, target, target.replace("_", " ").capitalize())
                record(db, row["tenant"], invoice_id, "reporting-agent", "workflow_status", {"status": target})
        return {}

    def pause(self, invoice_id: str) -> None:
        with self.db.open(write=True) as db:
            row = self.get(db, invoice_id)
            if row["status"] == "processing" and not row["approval"]:
                db.execute("UPDATE invoices SET status='awaiting_approval',active_at=NULL,updated_at=? WHERE id=?",
                           (now(), invoice_id))
                notify(db, row["tenant"], invoice_id, "awaiting_approval", "Independent review required")
                record(db, row["tenant"], invoice_id, "approval-agent", "awaiting_approval", {"route": row["route"]})

    def execute(self, invoice_id: str) -> None:
        with self.db.open() as db:
            row = self.get(db, invoice_id)
            decision = row_dict(row)["approval"]
        if self.graph is not None:
            from langgraph.types import Command

            config = {"configurable": {"thread_id": invoice_id}, "recursion_limit": 24}
            snapshot = self.graph.get_state(config)
            if snapshot.tasks and any(task.interrupts for task in snapshot.tasks):
                if not decision:
                    self.pause(invoice_id)
                    return
                graph_input: Any = Command(resume=decision["action"])
            elif snapshot.next:
                graph_input = None
            elif snapshot.values:
                return
            else:
                graph_input = {"invoice_id": invoice_id}
            self.graph.invoke(graph_input, config, durability="sync")
            updated = self.graph.get_state(config)
            if any(task.interrupts for task in updated.tasks):
                self.pause(invoice_id)
            return

        state: State = {"invoice_id": invoice_id}
        if row["evidence_at"]:
            state["route"] = row["route"]
        else:
            for name, node in (
                ("supervisor", self.supervise), ("document_intelligence", self.document),
                ("invoice_validation", self.validation), ("fraud_detection", self.fraud),
                ("compliance_retrieval", self.retrieval), ("risk_assessment", self.risk),
                ("approval_routing", self.routing), ("audit_governance", self.audit),
            ):
                state.update(self.instrument(name, node)(state))
        stage = self.next_stage(state)
        if stage == "human_review":
            if not decision:
                self.pause(invoice_id)
                return
            state["decision"] = decision["action"]
        if stage == "sandbox_payment" or state.get("decision") == "approve":
            self.instrument("sandbox_payment", self.payment)(state)
        self.instrument("notification_reporting", self.reporting)(state)

    def ready_invoices(self, limit: int = 16) -> list[str]:
        current = datetime.now(UTC)
        with self.db.open() as db:
            rows = db.execute(
                "SELECT i.id FROM invoices i LEFT JOIN switches s ON s.tenant=i.tenant "
                f"WHERE ((coalesce(s.stopped,0)=0 AND i.attempts<?) OR "
                f"(i.status='processing' AND i.attempts>=?)) AND {QUEUE_READY} "
                "ORDER BY i.created_at,i.id LIMIT ?",
                (MAX_ATTEMPTS, MAX_ATTEMPTS, current.isoformat(timespec="milliseconds"),
                 (current - LEASE).isoformat(timespec="milliseconds"), limit),
            )
            return [row[0] for row in rows]

    def run_once(self, invoice_id: str | None = None) -> bool:
        if not self.db.dsn:
            if invoice_id is not None:
                raise ValueError("Targeted workflow execution requires PostgreSQL")
            return self._run_claimed()
        for candidate in [invoice_id] if invoice_id is not None else self.ready_invoices():
            with self.db.workflow_lock(candidate) as acquired:
                if acquired and self._run_claimed(candidate):
                    return True
        return False

    def _run_claimed(self, target: str | None = None) -> bool:
        current = datetime.now(UTC)
        expiry = (current - LEASE).isoformat(timespec="milliseconds")
        filter_target = " AND i.id=?" if target is not None else ""
        target_params = (target,) if target is not None else ()
        with self.db.open(write=True) as db:
            expired = db.execute("SELECT i.id,i.tenant FROM invoices i WHERE i.status='processing' "
                                 f"AND i.active_at<? AND i.attempts>=?{filter_target}",
                                 (expiry, MAX_ATTEMPTS, *target_params)).fetchall()
            for exhausted in expired:
                db.execute("UPDATE invoices SET status='failed',updated_at=? WHERE id=?", (now(), exhausted["id"]))
                record(db, exhausted["tenant"], exhausted["id"], "supervisor", "workflow_failure",
                       {"category": "lease_expired", "retry": False})
                notify(db, exhausted["tenant"], exhausted["id"], "failed", "Processing lease expired")
            row = db.execute(
                "SELECT i.* FROM invoices i LEFT JOIN switches s ON s.tenant=i.tenant "
                f"WHERE coalesce(s.stopped,0)=0 AND i.attempts<? AND {QUEUE_READY}{filter_target} ORDER BY i.created_at,"
                f"{'i.id' if self.db.dsn else 'i.rowid'} LIMIT 1",
                (MAX_ATTEMPTS, current.isoformat(timespec="milliseconds"), expiry, *target_params),
            ).fetchone()
            if row is None:
                return False
            invoice_id = row["id"]
            db.execute("UPDATE invoices SET status='processing',attempts=attempts+1,active_at=?,updated_at=? WHERE id=?",
                       (now(), now(), invoice_id))
        try:
            self.execute(invoice_id)
        except Exception as error:
            LOGGER.error("Workflow %s failed at attempt %s (%s)", invoice_id, row["attempts"] + 1, type(error).__name__)
            with self.db.open(write=True) as db:
                updated = self.get(db, invoice_id)
                if updated["status"] == "processing":
                    retry = not isinstance(error, Denied) and updated["attempts"] < MAX_ATTEMPTS
                    status = "queued" if retry else "failed"
                    pause_ms = self.retry_delay_ms * 2 ** (updated["attempts"] - 1)
                    retry_at = ((datetime.now(UTC) + timedelta(milliseconds=pause_ms))
                                .isoformat(timespec="milliseconds") if retry else None)
                    db.execute("UPDATE invoices SET status=?,active_at=?,updated_at=? WHERE id=?",
                               (status, retry_at, now(), invoice_id))
                    kind = "policy_unavailable" if isinstance(error, PolicyUnavailable) else type(error).__name__
                    record(db, updated["tenant"], invoice_id, "supervisor", "workflow_failure",
                           {"category": kind, "retry": retry})
                    if not retry:
                        notify(db, updated["tenant"], invoice_id, "failed", "Processing stopped safely")
        return True

    def start(self, stop: Event) -> Thread:
        def loop() -> None:
            while not stop.is_set():
                try:
                    worked = self.run_once()
                except DATABASE_ERRORS:
                    LOGGER.error("Workflow queue database unavailable")
                    worked = False
                if not worked:
                    stop.wait(0.25)

        worker = Thread(target=loop, name="custodian-workflows", daemon=True)
        worker.start()
        return worker

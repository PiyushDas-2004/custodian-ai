import asyncio
import hashlib
import json
import os
import re
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
from threading import Event, Lock
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app.database import Connection, Row, Database, configured_db, now, pack, record, row_dict, stopped, verify_audit
from app.governance import MAX_DOCUMENT_BYTES, Denied, PolicyUnavailable, Principal, authenticate, check_review
from app.governance import demo_enabled, new_session, review_denial
from app.intelligence import demo_document
from app.payables import amount_text, reverse_payment
from app.rag import answer, catalog
from app.workflow import Workflow

Role = Literal["operator", "manager", "compliance", "auditor", "analyst", "admin"]
SIGNATURES = {".pdf": (b"%PDF-", "application/pdf"), ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
              ".jpeg": (b"\xff\xd8\xff", "image/jpeg"), ".jpg": (b"\xff\xd8\xff", "image/jpeg")}
STATUSES = ("queued", "processing", "awaiting_approval", "needs_information", "rejected", "paid", "failed", "reversed")
INVOICE_COLUMNS = (
    "id,tenant,filename,submitted_by,status,created_at,updated_at,extracted,findings,risk,citations,route,"
    "payment_ref,attempts,evidence_at"
)


class DemoLogin(BaseModel):
    role: Role


class Decision(BaseModel):
    action: Literal["approve", "reject", "request_info", "escalate"]
    reason: str = Field(min_length=3, max_length=500, pattern=r"\S")


class EmergencyStop(BaseModel):
    stopped: bool


class Reversal(BaseModel):
    reason: str = Field(min_length=3, max_length=500, pattern=r"\S")


class PolicyClause(BaseModel):
    clause: str = Field(pattern=r"^[A-Za-z0-9.-]{1,24}$")
    text: str = Field(min_length=10, max_length=2200, pattern=r"\S")


class PolicyDocument(BaseModel):
    id: str = Field(pattern=r"^TEN-[A-Z0-9][A-Z0-9-]{1,36}$")
    title: str = Field(min_length=3, max_length=100, pattern=r"\S")
    version: int = Field(ge=1, le=9999)
    effective: date
    clauses: list[PolicyClause] = Field(min_length=1, max_length=20)
    roles: list[Role] = Field(default_factory=list, max_length=6)


def tenant_policy_chunks(db: Connection, identity: Principal) -> list[dict]:
    as_of = datetime.now(UTC).date().isoformat()
    rows = db.execute(
        "SELECT * FROM tenant_policy_versions p WHERE p.tenant=? AND p.effective<=? AND p.version=("
        "SELECT max(version) FROM tenant_policy_versions WHERE tenant=p.tenant AND policy_id=p.policy_id "
        "AND effective<=?) ORDER BY p.policy_id",
        (identity.tenant, as_of, as_of),
    )
    return [
        {"id": row["policy_id"], "title": row["title"], "version": row["version"], "effective": row["effective"],
         "clause": clause["clause"], "text": clause["text"], "_tenant": identity.tenant,
         "source": f"Tenant document · {row['policy_id']} §{clause['clause']}"}
        for row in rows
        if not json.loads(row["roles"]) or identity.role in json.loads(row["roles"])
        for clause in json.loads(row["clauses"])
    ]


def create_app(database: Database | None = None, *, start_worker: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = database or configured_db()
        dispatch = os.getenv("CUSTODIAN_DISPATCH", "local")
        if dispatch not in {"local", "celery"}:
            raise ValueError("Unknown CUSTODIAN_DISPATCH")
        if dispatch == "celery" and (not db.dsn or not os.getenv("CUSTODIAN_REDIS_URL")):
            raise ValueError("Celery dispatch requires CUSTODIAN_STATE_DSN and CUSTODIAN_REDIS_URL")
        app.state.db = db
        app.state.workflow = Workflow(db)
        signal = Event()
        worker = app.state.workflow.start(signal) if start_worker and dispatch == "local" else None
        try:
            yield
        finally:
            signal.set()
            if worker:
                await asyncio.to_thread(worker.join, 10)
            checkpoint = app.state.workflow.checkpoints
            if checkpoint is not None and (worker is None or not worker.is_alive()):
                checkpoint.close()

    app = FastAPI(title="Custodian AI", version="0.4.0", lifespan=lifespan)
    origins = os.getenv("CUSTODIAN_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"])
    limiter: dict[str, deque[float]] = defaultdict(deque)
    metrics: dict[int, int] = defaultdict(int)
    lock = Lock()
    elapsed_sum = 0.0
    sweep_at = 0.0

    @app.middleware("http")
    async def controls(request: Request, call_next):
        nonlocal elapsed_sum, sweep_at
        started = time.monotonic()
        if request.url.path.startswith("/api"):
            host = request.client.host if request.client else "local"
            with lock:
                if started - sweep_at >= 60:
                    for key in list(limiter):
                        if not limiter[key] or limiter[key][-1] <= started - 60:
                            del limiter[key]
                    sweep_at = started
                if host not in limiter and len(limiter) >= 4096:
                    return JSONResponse({"detail": "Request rate limit reached"}, status_code=429)
                window = limiter[host]
                while window and window[0] <= started - 60:
                    window.popleft()
                if len(window) >= 480:
                    return JSONResponse({"detail": "Request rate limit reached"}, status_code=429)
                window.append(started)
            length = request.headers.get("content-length")
            if length and (not length.isascii() or not length.isdecimal() or len(length) > 12
                           or int(length) > MAX_DOCUMENT_BYTES + 64 * 1024):
                return JSONResponse({"detail": "Request is too large"}, status_code=413)
            if request.method == "POST" and request.headers.get("content-type", "").startswith("multipart/") and not length:
                return JSONResponse({"detail": "Content-Length required for uploads"}, status_code=411)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
            with lock:
                metrics[response.status_code] += 1
                elapsed_sum += time.monotonic() - started
        return response

    @app.exception_handler(Denied)
    async def denied(request: Request, error: Denied):
        identity = getattr(request.state, "identity", None)
        if identity is not None:
            with request.app.state.db.open(write=True) as db:
                record(db, identity.tenant, None, identity.subject, "authorization_denied", {"reason": str(error)})
        return JSONResponse({"detail": str(error)}, status_code=403)

    @app.exception_handler(PolicyUnavailable)
    async def policy_unavailable(request: Request, error: PolicyUnavailable):
        return JSONResponse({"detail": str(error)}, status_code=503)

    def principal(request: Request, authorization: Annotated[str | None, Header()] = None) -> Principal:
        if not authorization or not authorization.startswith("Bearer ") or len(authorization) > 8192:
            raise HTTPException(401, "Bearer authentication required", headers={"WWW-Authenticate": "Bearer"})
        with request.app.state.db.open() as db:
            try:
                identity = authenticate(db, authorization[7:])
            except Denied as error:
                raise HTTPException(401, str(error), headers={"WWW-Authenticate": "Bearer"}) from error
        request.state.identity = identity
        return identity

    def require(identity: Principal, *roles: str) -> None:
        if identity.role not in roles:
            raise Denied("Operation requires a different role")

    def visible_invoice(row: Row, identity: Principal) -> dict:
        result = row_dict(row)
        for field in ("active_at", "approval", "mime", "tenant"):
            result.pop(field, None)
        allowed = {(clause["id"], clause["version"], clause["clause"])
                   for clause in catalog(identity.tenant, identity.role)}
        result["citations"] = [citation for citation in result["citations"]
                               if (citation["id"], citation["version"], citation["clause"]) in allowed]
        return result

    def invoice_or_404(db: Connection, identity: Principal, invoice_id: str) -> Row:
        row = db.execute("SELECT * FROM invoices WHERE tenant=? AND id=?", (identity.tenant, invoice_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Invoice not found")
        return row

    def create_invoice(db: Connection, identity: Principal, filename: str, document: bytes, mime: str) -> dict:
        uid = uuid4().hex
        timestamp = now()
        db.execute(
            "INSERT INTO invoices(id,tenant,filename,document,mime,submitted_by,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,'queued',?,?)",
            (uid, identity.tenant, filename, document, mime, identity.subject, timestamp, timestamp),
        )
        record(db, identity.tenant, uid, identity.subject, "invoice_received",
               {"filename": filename, "sha256": hashlib.sha256(document).hexdigest(), "media_type": mime,
                "classification": "synthetic-only", "role": identity.role})
        return visible_invoice(invoice_or_404(db, identity, uid), identity)

    @app.get("/health")
    def health(request: Request):
        return {"status": "ok", "engine": request.app.state.workflow.engine,
                "mode": "live-configured" if os.getenv("CUSTODIAN_MODEL_MODE") == "live" else "offline"}

    @app.get("/ready")
    def readiness(request: Request):
        with request.app.state.db.open() as db:
            db.execute("SELECT 1").fetchone()
        return {"status": "ready"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus(request: Request):
        with lock:
            out = [f'custodian_http_requests_total{{status="{status}"}} {count}' for status, count in sorted(metrics.items())]
            out.extend([f"custodian_http_request_duration_seconds_sum {elapsed_sum:.8f}",
                        f"custodian_http_request_duration_seconds_count {sum(metrics.values())}"])
        with request.app.state.db.open() as db:
            counts = dict(db.execute("SELECT status,count(*) FROM invoices GROUP BY status"))
            out.extend(f'custodian_invoices{{status="{status}"}} {counts.get(status, 0)}' for status in STATUSES)
            out.append(f"custodian_audit_events {db.execute('SELECT count(*) FROM audit').fetchone()[0]}")
            out.append(f"custodian_failed_workflows {counts.get('failed', 0)}")
            runs = db.execute("SELECT stage,outcome,count(*),sum(duration_ms) FROM agent_runs GROUP BY stage,outcome")
            for stage, outcome, count, duration in runs:
                labels = f'stage="{stage}",outcome="{outcome}"'
                out.append(f"custodian_agent_runs_total{{{labels}}} {count}")
                out.append(f"custodian_agent_duration_seconds_sum{{{labels}}} {duration / 1000:.8f}")
        return PlainTextResponse("\n".join(out) + "\n", media_type="text/plain; version=0.0.4")

    @app.get("/api/auth/config")
    def auth_config():
        if demo_enabled():
            return {"mode": "demo"}
        issuer = os.getenv("CUSTODIAN_OIDC_ISSUER", "").rstrip("/")
        if not issuer or not os.getenv("CUSTODIAN_OIDC_JWKS"):
            raise HTTPException(503, "Keycloak identity is not configured")
        return {"mode": "keycloak", "issuer": issuer,
                "clientId": os.getenv("CUSTODIAN_OIDC_CLIENT_ID", "custodian-web")}

    @app.get("/api/auth/session")
    def auth_session(identity: Annotated[Principal, Depends(principal)]):
        return identity

    @app.post("/api/auth/demo")
    def demo_login(body: DemoLogin, request: Request):
        if not demo_enabled():
            raise HTTPException(404, "Demo authentication is disabled")
        with request.app.state.db.open(write=True) as db:
            Database.seed_register(db, "demo")
            token, identity = new_session(db, body.role)
        return {"token": token, "tenant": identity.tenant, "subject": identity.subject, "role": identity.role}

    @app.post("/api/invoices", status_code=202)
    def ingest(request: Request, identity: Annotated[Principal, Depends(principal)], file: Annotated[UploadFile, File()]):
        require(identity, "operator")
        original = file.filename or ""
        filename = PurePosixPath(original.replace("\\", "/")).name
        if not re.fullmatch(r"[^/\\\x00-\x1f\x7f]{1,140}", filename):
            raise HTTPException(422, "Invalid source filename")
        signature = SIGNATURES.get(PurePosixPath(filename).suffix.lower())
        data = file.file.read(MAX_DOCUMENT_BYTES + 1)
        if len(data) > MAX_DOCUMENT_BYTES:
            raise HTTPException(413, "Invoice exceeds the 8 MiB upload limit")
        if not signature or not data.startswith(signature[0]):
            raise HTTPException(415, "A PDF, PNG or JPEG invoice is required")
        with request.app.state.db.open(write=True) as db:
            return create_invoice(db, identity, filename, data, signature[1])

    @app.get("/api/invoices")
    def invoices(request: Request, identity: Annotated[Principal, Depends(principal)],
                 limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
                 status: str = Query("", max_length=30), q: str = Query("", max_length=100), flagged: bool = False):
        database = request.app.state.db
        category = database.json_text("risk", "category")
        number = database.json_text("extracted", "invoice_number")
        number_match = database.contains(f"coalesce({number},'')")
        query = ("FROM invoices WHERE tenant=? AND (?='' OR status=?) "
                 f"AND (?=0 OR {category} IN ('medium','high')) "
                 f"AND (?='' OR {database.contains('filename')} OR {number_match})")
        args = (identity.tenant, status, status, int(flagged), q, q, q)
        with request.app.state.db.open() as db:
            items = db.execute(f"SELECT {INVOICE_COLUMNS} {query} ORDER BY created_at DESC,id LIMIT ? OFFSET ?",
                               (*args, limit, offset))
            total = db.execute(f"SELECT count(*) {query}", args).fetchone()[0]
            return {"items": [visible_invoice(row, identity) for row in items], "total": total}

    @app.get("/api/invoices/{invoice_id}")
    def invoice(request: Request, invoice_id: str, identity: Annotated[Principal, Depends(principal)]):
        with request.app.state.db.open() as db:
            row = invoice_or_404(db, identity, invoice_id)
            result = visible_invoice(row, identity)
            actions: list[str] = []
            if (row["status"] == "awaiting_approval" and not review_denial(row, identity)
                    and not stopped(db, identity.tenant)):
                actions = ["approve", "reject", "request_info"]
                if row["route"] != "compliance":
                    actions.append("escalate")
            history = None
            if identity.subject == row["submitted_by"] or identity.role in {"manager", "compliance", "auditor"}:
                history = [dict(entry) for entry in db.execute(
                    "SELECT id, action, role, reason, created_at FROM decisions "
                    "WHERE tenant=? AND invoice_id=? ORDER BY id DESC", (identity.tenant, invoice_id),
                )]
            result["review"] = {"actions": actions, "history": history}
            return result

    @app.get("/api/invoices/{invoice_id}/document")
    def document(request: Request, invoice_id: str, identity: Annotated[Principal, Depends(principal)]):
        require(identity, "operator", "manager", "compliance", "auditor")
        with request.app.state.db.open() as db:
            row = invoice_or_404(db, identity, invoice_id)
            return Response(row["document"], media_type=row["mime"], headers={
                "Content-Disposition": "attachment", "Content-Security-Policy": "sandbox; default-src 'none'",
            })

    @app.get("/api/invoices/{invoice_id}/events")
    async def events(request: Request, invoice_id: str, identity: Annotated[Principal, Depends(principal)]):
        with request.app.state.db.open() as db:
            invoice_or_404(db, identity, invoice_id)

        async def stream():
            previous = None
            for _ in range(120):
                if await request.is_disconnected():
                    break
                with request.app.state.db.open() as db:
                    row = invoice_or_404(db, identity, invoice_id)
                    status = row["status"]
                    current = pack(visible_invoice(row, identity))
                if current != previous:
                    yield f"event: invoice\ndata: {current}\n\n"
                    previous = current
                if status not in ("queued", "processing"):
                    break
                await asyncio.sleep(0.5)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    @app.post("/api/invoices/{invoice_id}/decisions")
    def decide(request: Request, invoice_id: str, body: Decision, identity: Annotated[Principal, Depends(principal)]):
        with request.app.state.db.open(write=True) as db:
            row = invoice_or_404(db, identity, invoice_id)
            if row["status"] != "awaiting_approval":
                raise HTTPException(409, "Invoice is no longer awaiting review")
            if stopped(db, identity.tenant):
                raise Denied("Workflow dispatch is stopped")
            check_review(row, identity, body.action)
            if body.action == "escalate" and row["route"] == "compliance":
                raise HTTPException(409, "Invoice already has the compliance route")
            db.execute("INSERT INTO decisions(tenant,invoice_id,action,actor,role,reason,created_at) VALUES(?,?,?,?,?,?,?)",
                       (identity.tenant, invoice_id, body.action, identity.subject, identity.role, body.reason, now()))
            record(db, identity.tenant, invoice_id, identity.subject, "review_decision",
                   {"action": body.action, "reason": body.reason, "role": identity.role, "route": row["route"]})
            if body.action == "escalate":
                db.execute("UPDATE invoices SET route='compliance',updated_at=? WHERE id=?", (now(), invoice_id))
            else:
                db.execute("UPDATE invoices SET status='queued',approval=?,active_at=NULL,attempts=0,updated_at=? WHERE id=?",
                           (pack({"action": body.action}), now(), invoice_id))
            return visible_invoice(invoice_or_404(db, identity, invoice_id), identity)

    @app.get("/api/overview")
    def overview(request: Request, identity: Annotated[Principal, Depends(principal)]):
        tenant = identity.tenant
        database = request.app.state.db
        category = database.json_text("risk", "category")
        advisory = database.json_text("risk", "advisory")
        with database.open() as db:
            counts = dict(db.execute("SELECT status,count(*) FROM invoices WHERE tenant=? GROUP BY status", (tenant,)))
            aggregate = db.execute(
                "SELECT coalesce(sum(CASE WHEN reverses IS NULL THEN cents ELSE -cents END),0) "
                "FROM payments WHERE tenant=?", (tenant,)
            ).fetchone()[0]
            risk_counts = dict(db.execute(
                f"SELECT {category},count(*) FROM invoices WHERE tenant=? AND risk IS NOT NULL "
                f"GROUP BY {category}", (tenant,)
            ))
            activities = db.execute(
                "SELECT sequence,kind,actor,at,invoice_id FROM audit WHERE tenant=? ORDER BY sequence DESC LIMIT 6", (tenant,)
            ).fetchall()
            stage_counts = dict(db.execute(
                "SELECT outcome,count(*) FROM agent_runs WHERE tenant=? GROUP BY outcome", (tenant,)
            ))
            processing = db.execute(
                "SELECT avg(duration) FROM (SELECT sum(duration_ms) duration FROM agent_runs "
                "WHERE tenant=? GROUP BY invoice_id) AS invoice_durations", (tenant,),
            ).fetchone()[0]
            tokens, cost, measured = 0, Decimal("0"), 0
            for (raw,) in db.execute(f"SELECT {advisory} FROM invoices "
                                     "WHERE tenant=? AND risk IS NOT NULL", (tenant,)):
                if not raw:
                    continue
                usage = json.loads(raw)
                tokens += (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
                try:
                    if usage.get("estimated_cost_usd") is not None:
                        cost += Decimal(usage["estimated_cost_usd"])
                        measured += 1
                except (InvalidOperation, TypeError):
                    continue
            return {"counts": counts, "risk_counts": risk_counts, "recent_activity": [dict(row) for row in activities],
                    "agent_counts": stage_counts, "average_processing_ms": round(processing, 2) if processing else None,
                    "model_tokens": tokens, "estimated_model_cost_usd": str(cost) if measured else None,
                    "invoice_count": sum(counts.values()), "paid_total": amount_text(aggregate),
                    "audit_count": db.execute("SELECT count(*) FROM audit WHERE tenant=?", (tenant,)).fetchone()[0],
                    "notifications_count": db.execute("SELECT count(*) FROM notifications WHERE tenant=?", (tenant,)).fetchone()[0],
                    "stopped": stopped(db, tenant), **health(request)}

    def paginated(db: Connection, source: str, columns: str, tenant: str, order: str,
                  limit: int, offset: int) -> dict:
        rows = db.execute(f"SELECT {columns} FROM {source} WHERE tenant=? ORDER BY {order} LIMIT ? OFFSET ?",
                          (tenant, limit, offset))
        total = db.execute(f"SELECT count(*) FROM {source} WHERE tenant=?", (tenant,)).fetchone()[0]
        return {"items": [row_dict(row) for row in rows], "total": total}

    @app.get("/api/vendors")
    def vendors(request: Request, identity: Annotated[Principal, Depends(principal)],
                limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        with request.app.state.db.open() as db:
            return paginated(db, "vendors", "id,name,status,created_at", identity.tenant, "id", limit, offset)

    @app.get("/api/payments")
    def payments(request: Request, identity: Annotated[Principal, Depends(principal)],
                 limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        with request.app.state.db.open() as db:
            results = paginated(db, "payments", "reference,invoice_id,cents,currency,reverses,created_at",
                                identity.tenant, "created_at DESC,reference", limit, offset)
            for payment in results["items"]:
                lines = [dict(row) for row in db.execute("SELECT account,cents FROM ledger WHERE payment=? ORDER BY id",
                                                        (payment["reference"],))]
                payment["amount"] = amount_text(payment["cents"])
                payment["ledger"] = lines
                expected = payment["cents"] * (-1 if payment["reverses"] else 1)
                payment["reconciled"] = {line["account"]: line["cents"] for line in lines} == {
                    "Accounts payable": expected, "Sandbox cash": -expected,
                }
            return results

    @app.post("/api/payments/{reference}/reverse")
    def reverse(request: Request, reference: str, body: Reversal, identity: Annotated[Principal, Depends(principal)]):
        require(identity, "compliance")
        with request.app.state.db.open(write=True) as db:
            try:
                return {"reference": reverse_payment(db, identity.tenant, reference, identity.subject, body.reason)}
            except LookupError as error:
                raise HTTPException(404, str(error)) from error

    @app.get("/api/audit")
    def audit(request: Request, identity: Annotated[Principal, Depends(principal)],
              limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
              kind: str = Query("", max_length=60), q: str = Query("", max_length=100)):
        require(identity, "admin", "auditor", "compliance")
        database = request.app.state.db
        invoice_match = database.contains("coalesce(invoice_id,'')")
        where = (
            "FROM audit WHERE tenant=? AND (?='' OR kind=?) AND "
            f"(?='' OR {database.contains('actor')} OR {database.contains('kind')} OR {invoice_match})"
        )
        args = (identity.tenant, kind, kind, q, q, q, q)
        with request.app.state.db.open() as db:
            rows = db.execute(f"SELECT * {where} ORDER BY sequence DESC LIMIT ? OFFSET ?", (*args, limit, offset))
            return {"items": [row_dict(row) for row in rows],
                    "total": db.execute(f"SELECT count(*) {where}", args).fetchone()[0]}

    @app.get("/api/audit/export")
    def export(request: Request, identity: Annotated[Principal, Depends(principal)]):
        require(identity, "admin", "auditor", "compliance")
        with request.app.state.db.open() as db:
            events = [row_dict(row) for row in db.execute("SELECT * FROM audit WHERE tenant=? ORDER BY sequence", (identity.tenant,))]
        return JSONResponse({"chain_valid": verify_audit(events), "events": events},
                            headers={"Content-Disposition": 'attachment; filename="custodian-audit.json"'})

    @app.get("/api/notifications")
    def notifications(request: Request, identity: Annotated[Principal, Depends(principal)],
                      limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        with request.app.state.db.open() as db:
            return paginated(db, "notifications", "id,invoice_id,kind,at,message", identity.tenant,
                             "id DESC", limit, offset)

    @app.get("/api/policies")
    def policies(request: Request, identity: Annotated[Principal, Depends(principal)]):
        with request.app.state.db.open() as db:
            extensions = tenant_policy_chunks(db, identity)
        items = [*catalog(identity.tenant, identity.role),
                 *[{key: value for key, value in item.items() if key != "_tenant"} for item in extensions]]
        return {"items": items, "total": len(items)}

    @app.post("/api/policies", status_code=201)
    def publish_policy(request: Request, body: PolicyDocument, identity: Annotated[Principal, Depends(principal)]):
        require(identity, "compliance")
        if len({clause.clause for clause in body.clauses}) != len(body.clauses):
            raise HTTPException(422, "Clause identifiers must be unique")
        with request.app.state.db.open(write=True) as db:
            prior = db.execute("SELECT max(version) FROM tenant_policy_versions WHERE tenant=? AND policy_id=?",
                               (identity.tenant, body.id)).fetchone()[0]
            if body.version != (prior or 0) + 1:
                raise HTTPException(409, "Choose the next consecutive policy version")
            if db.execute("SELECT count(*) FROM tenant_policy_versions WHERE tenant=?", (identity.tenant,)).fetchone()[0] >= 100:
                raise HTTPException(409, "Tenant policy history has reached the local storage limit")
            clauses = [clause.model_dump() for clause in body.clauses]
            db.execute("INSERT INTO tenant_policy_versions VALUES(?,?,?,?,?,?,?,?,?)",
                       (identity.tenant, body.id, body.version, body.title.strip(), body.effective.isoformat(),
                        pack(sorted(set(body.roles))), pack(clauses), identity.subject, now()))
            record(db, identity.tenant, None, identity.subject, "policy_published",
                   {"id": body.id, "version": body.version, "effective": body.effective.isoformat(),
                    "sha256": hashlib.sha256(pack(body.model_dump(mode="json")).encode()).hexdigest()})
        return {"id": body.id, "version": body.version, "effective": body.effective}

    @app.get("/api/policies/versions")
    def policy_versions(request: Request, identity: Annotated[Principal, Depends(principal)],
                        limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        require(identity, "compliance", "auditor")
        with request.app.state.db.open() as db:
            return paginated(db, "tenant_policy_versions", "policy_id,version,title,effective,editor,published_at",
                             identity.tenant, "published_at DESC,policy_id", limit, offset)

    @app.get("/api/policies/search")
    def policy_search(request: Request, identity: Annotated[Principal, Depends(principal)],
                      q: str = Query(min_length=2, max_length=300)):
        with request.app.state.db.open() as db:
            extensions = tenant_policy_chunks(db, identity)
        result = answer(q, identity.tenant, role=identity.role, extra_chunks=extensions)
        items = result["citations"]
        return {"items": items, "total": len(items), "answer": result}

    @app.get("/api/runs")
    def runs(request: Request, identity: Annotated[Principal, Depends(principal)],
             limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0, le=100000)):
        with request.app.state.db.open() as db:
            return paginated(db, "agent_runs", "id,invoice_id,stage,outcome,duration_ms,at",
                             identity.tenant, "id DESC", limit, offset)

    @app.post("/api/controls/stop")
    def stop(request: Request, body: EmergencyStop, identity: Annotated[Principal, Depends(principal)]):
        require(identity, "admin")
        with request.app.state.db.open(write=True) as db:
            db.execute("INSERT INTO switches VALUES(?,?) ON CONFLICT(tenant) DO UPDATE SET stopped=excluded.stopped",
                       (identity.tenant, int(body.stopped)))
            record(db, identity.tenant, None, identity.subject, "emergency_switch", {"stopped": body.stopped})
        return {"stopped": body.stopped}

    @app.post("/api/demo/seed", status_code=202)
    def seed(request: Request, identity: Annotated[Principal, Depends(principal)]):
        if not demo_enabled():
            raise HTTPException(404, "Demo data is disabled")
        require(identity, "operator")
        scenarios = ("standard", "high_value", "mismatch", "suspicious", "missing")
        documents = [(f"demo-{scenario}.pdf", demo_document(scenario)) for scenario in scenarios]
        with request.app.state.db.open(write=True) as db:
            Database.seed_register(db, identity.tenant)
            items = [create_invoice(db, identity, filename, data, "application/pdf") for filename, data in documents
                     if not db.execute("SELECT 1 FROM invoices WHERE tenant=? AND filename=?",
                                       (identity.tenant, filename)).fetchone()]
        return {"items": items, "total": len(items)}

    return app


app = create_app()

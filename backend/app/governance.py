import hashlib
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass

import httpx

from app.database import record

ROLES = frozenset({"operator", "manager", "compliance", "auditor", "analyst", "admin"})
REVIEW_ROLES = {"standard": {"manager", "compliance"}, "senior": {"manager"}, "compliance": {"compliance"}}
PAYMENT_ROLE = {"automatic", *REVIEW_ROLES}
POLICY_VERSION = "AP-SANDBOX-2026.1"
AUTO_MAX_CENTS = 500_000
SENIOR_FROM_CENTS = 1_000_000
MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
SAFE_SUBJECT = re.compile(r"^[A-Za-z0-9_.:@-]{1,128}$")


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant: str
    role: str


class Denied(Exception):
    pass


class PolicyUnavailable(RuntimeError):
    pass


def demo_enabled() -> bool:
    return os.getenv("CUSTODIAN_DEMO", "1") == "1"


def new_session(db: sqlite3.Connection, role: str, tenant: str = "demo") -> tuple[str, Principal]:
    token = secrets.token_urlsafe(32)
    identity = Principal(f"demo-{role}", tenant, role)
    db.execute("DELETE FROM demo_sessions WHERE expires<=?", (int(time.time()),))
    db.execute("INSERT INTO demo_sessions VALUES(?,?,?,?,?)",
               (token_digest(token), tenant, identity.subject, role, int(time.time()) + 3600))
    record(db, tenant, None, identity.subject, "authenticated", {"role": role, "provider": "local-demo"})
    return token, identity


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db: sqlite3.Connection, token: str) -> Principal:
    if demo_enabled():
        row = db.execute("SELECT * FROM demo_sessions WHERE digest=? AND expires>?",
                         (token_digest(token), int(time.time()))).fetchone()
        if row is None:
            raise Denied("Invalid or expired session")
        return Principal(row["subject"], row["tenant"], row["role"])

    issuer = os.getenv("CUSTODIAN_OIDC_ISSUER")
    uri = os.getenv("CUSTODIAN_OIDC_JWKS")
    audience = os.getenv("CUSTODIAN_OIDC_AUDIENCE")
    if not issuer or not uri or not audience:
        raise Denied("Identity provider is unavailable")
    try:
        import jwt

        key = jwt.PyJWKClient(uri, cache_keys=True, timeout=3).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=audience, issuer=issuer,
                            options={"require": ["exp", "iat", "sub", "iss", "aud"]})
        roles = ROLES.intersection(claims.get("realm_access", {}).get("roles", []))
        tenant, subject = claims.get("tenant"), claims["sub"]
        if not (isinstance(tenant, str) and SAFE_SUBJECT.fullmatch(tenant)
                and isinstance(subject, str) and SAFE_SUBJECT.fullmatch(subject) and len(roles) == 1):
            raise Denied("Token tenant or role is invalid")
        return Principal(subject, tenant, next(iter(roles)))
    except Exception as error:
        raise Denied("Invalid or unavailable identity") from error


def route_for(cents: int, findings: list[dict], risk: dict, citations: list[dict]) -> str:
    codes = {finding["code"] for finding in findings if finding["severity"] == "error"}
    if codes & {"VENDOR_BLOCKED", "DUPLICATE"}:
        return "reject"
    if codes or not citations:
        return "information"
    if risk["category"] == "high":
        return "compliance"
    if cents >= SENIOR_FROM_CENTS:
        return "senior"
    if cents > AUTO_MAX_CENTS or risk["category"] == "medium":
        return "standard"
    return "automatic"


def external_policy(action: str, **payload: object) -> None:
    url = os.getenv("CUSTODIAN_OPA_URL")
    if not url:
        return
    try:
        response = httpx.post(url, json={"input": {"action": action, **payload}},
                              timeout=2.0, follow_redirects=False)
        response.raise_for_status()
        result = response.json().get("result")
        if not isinstance(result, bool):
            raise PolicyUnavailable("Policy response unavailable")
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        raise PolicyUnavailable("Policy engine unavailable") from error
    if result is not True:
        raise Denied("Policy blocked the operation")


def review_denial(invoice: sqlite3.Row, identity: Principal) -> str | None:
    if invoice["tenant"] != identity.tenant or invoice["submitted_by"] == identity.subject:
        return "Independent reviewer required"
    if identity.role not in REVIEW_ROLES.get(invoice["route"], set()):
        return "Reviewer role is insufficient for this route"
    return None


def check_review(invoice: sqlite3.Row, identity: Principal, action: str) -> None:
    if denial := review_denial(invoice, identity):
        raise Denied(denial)
    external_policy("review", role=identity.role, route=invoice["route"], independent=True, decision=action)

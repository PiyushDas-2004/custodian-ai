"""Policy evidence search with access filtering before hybrid retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.governance import PolicyUnavailable

TOKEN = re.compile(r"[a-z0-9]{2,}")
STOP = set("the a an is on in or to for and with from do of when that must be as their".split())
ALIASES = {
    "payout": ("payment",), "disbursement": ("payment",), "suspicious": ("fraud",),
    "account": ("reference",), "authorization": ("approval",), "permissions": ("access",),
    "exception": ("discrepancies",), "duplicate": ("repeated",), "attestation": ("evidence",),
    "sod": ("submitter", "reviewer", "approval"), "three-way": ("purchase", "receipt", "match"),
}
ROLE_ALIASES = {
    "finance_operator": "operator", "finance_manager": "manager", "system_administrator": "admin",
    "compliance_officer": "compliance", "read_only_analyst": "analyst",
}
ROLES = {"admin", "operator", "manager", "compliance", "auditor", "analyst"}
DIMENSIONS = 256
BUILT_IN = Path(__file__).resolve().parents[3] / "knowledge_base" / "policies.json"


def _catalog_path() -> Path:
    configured = os.environ.get("CUSTODIAN_POLICY_CATALOG")
    return Path(configured) if configured else BUILT_IN


def _role(role: str) -> str:
    normalized = role.casefold().replace("-", "_").replace(" ", "_")
    return ROLE_ALIASES.get(normalized, normalized)


@lru_cache(maxsize=4)
def _source(path: Path, modified: int) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _eligible(tenant: str, role: str, as_of: date) -> list[dict[str, Any]]:
    role = _role(role)
    if not tenant or role not in ROLES:
        return []
    path = _catalog_path()
    selected: dict[tuple[str, str], dict[str, Any]] = {}
    for item in _source(path, path.stat().st_mtime_ns):
        scope = item.get("tenant", "*")
        if scope not in {"*", tenant} or date.fromisoformat(item["effective"]) > as_of:
            continue
        key = (scope, item["id"])
        if key not in selected or item["version"] > selected[key]["version"]:
            selected[key] = item
    return [item for item in selected.values() if not item.get("roles") or role in item["roles"]]


def _catalog(tenant: str, role: str, as_of: date) -> list[dict[str, Any]]:
    records = []
    for document in _eligible(tenant, role, as_of):
        for clause in document["clauses"]:
            records.append({
                "id": document["id"], "title": document["title"], "version": document["version"],
                "effective": document["effective"], "clause": clause["clause"], "text": clause["text"],
                "source": f"{_catalog_path().name} · {document['id']} §{clause['clause']}",
                "_tenant": document.get("tenant", "*"),
            })
    return records


def catalog(tenant: str, role: str, *, as_of: date | None = None) -> list[dict[str, Any]]:
    """Return the current version's clauses, excluding inaccessible scopes."""
    return [
        {key: value for key, value in item.items() if not key.startswith("_")}
        for item in _catalog(tenant, role, as_of or date.today())
    ]


def _tokens(text: str) -> list[str]:
    return [token for token in TOKEN.findall(text.casefold()) if token not in STOP]


def _embedding(tokens: list[str]) -> list[float]:
    """Signed hashing gives deterministic, normalized local lexical embeddings."""
    features = tokens + [f"{left} {right}" for left, right in zip(tokens, tokens[1:])]
    vector = [0.0] * DIMENSIONS
    for token in features:
        digest = hashlib.blake2s(token.encode(), digest_size=4).digest()
        index = int.from_bytes(digest[:3], "big") % DIMENSIONS
        vector[index] += 1 if digest[3] & 1 else -1
    norm = math.sqrt(sum(value * value for value in vector))
    if not norm:
        vector[0] = 1.0
        return vector
    return [value / norm for value in vector]


def _key(chunk: dict[str, Any]) -> str:
    text = json.dumps(
        [chunk["_tenant"], chunk["id"], chunk["version"], chunk["clause"], chunk["text"]],
        ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(text.encode()).hexdigest()


def _pgvector_distances(
    dsn: str, embedded_query: list[float], chunks: list[dict[str, Any]],
) -> dict[str, float]:
    try:
        import psycopg
    except ImportError as exc:
        raise PolicyUnavailable("The policy vector driver is unavailable.") from exc

    try:
        with psycopg.connect(dsn, connect_timeout=3, prepare_threshold=None) as conn:
            conn.execute("SET LOCAL statement_timeout = '3s'")
            rows = conn.execute(
                "SELECT chunk_key, embedding <=> %s::vector FROM custodian_policy_vectors "
                "WHERE chunk_key = ANY(%s)",
                (json.dumps(embedded_query), [_key(chunk) for chunk in chunks]),
            ).fetchall()
    except psycopg.Error as exc:
        raise PolicyUnavailable("The policy vector index is unavailable.") from exc
    if len(rows) != len(chunks):
        raise PolicyUnavailable("The policy vector index is stale. Run the indexing command.")
    return {key: distance for key, distance in rows}


def index_catalog(dsn: str) -> int:
    """Materialize the corpus. Run explicitly with a DDL-capable database identity."""
    import psycopg

    path = _catalog_path()
    chunks = []
    for document in _source(path, path.stat().st_mtime_ns):
        for clause in document["clauses"]:
            chunk = {**document, **clause, "_tenant": document.get("tenant", "*")}
            text = f"{chunk['title']} {chunk['text']}"
            chunks.append((_key(chunk), json.dumps(_embedding(_tokens(text)))))
    with psycopg.connect(dsn, connect_timeout=3, prepare_threshold=None) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS custodian_policy_vectors ("
            "chunk_key TEXT PRIMARY KEY, embedding VECTOR(256) NOT NULL)"
        )
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO custodian_policy_vectors (chunk_key, embedding) VALUES (%s, %s::vector) "
                "ON CONFLICT (chunk_key) DO UPDATE SET embedding = EXCLUDED.embedding", chunks,
            )
    return len(chunks)


def search(
    query: str, tenant: str, role: str = "operator", limit: int = 4,
    *, as_of: date | None = None, extra_chunks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Rank deployment policies and caller-authorized tenant chunks by hybrid relevance."""
    chunks = _catalog(tenant, role, as_of or date.today())
    base_keys = {_key(item) for item in chunks}
    if tenant and _role(role) in ROLES and extra_chunks:
        chunks.extend(chunk for chunk in extra_chunks if chunk.get("_tenant") == tenant)
    query_tokens = _tokens(query[:1000])
    if not chunks or not query_tokens or limit <= 0:
        return []
    aliases = {alias for token in query_tokens for alias in ALIASES.get(token, ())}
    if "three-way" in query.casefold()[:1000]:
        aliases.update(ALIASES["three-way"])
    expanded = set(query_tokens) | aliases
    corpus = [_tokens(f"{chunk['title']} {chunk['text']}") for chunk in chunks]
    term_counts = [Counter(tokens) for tokens in corpus]
    average_length = sum(map(len, corpus)) / len(corpus)
    documents_with_term = Counter(token for counts in term_counts for token in counts)
    scores = []
    for chunk, tokens, counts in zip(chunks, corpus, term_counts):
        overlap = expanded & counts.keys()
        if not overlap:
            continue
        bm25 = sum(
            math.log(1 + (len(corpus) - documents_with_term[term] + 0.5)
                     / (documents_with_term[term] + 0.5))
            * (counts[term] * 2.5)
            / (counts[term] + 1.5 * (0.25 + 0.75 * len(tokens) / average_length))
            * (0.45 if term in aliases and term not in query_tokens else 1.0)
            for term in sorted(overlap)
        )
        scores.append((chunk, tokens, bm25, len(overlap)))
    if not scores:
        return []
    query_vector = _embedding(query_tokens + sorted(aliases))
    candidate_keys = [(_key(chunk), chunk, tokens) for chunk, tokens, _, _ in scores]
    dsn = os.environ.get("CUSTODIAN_POLICY_VECTOR_DSN")
    indexed = [chunk for key, chunk, _ in candidate_keys if key in base_keys] if dsn else []
    distances = _pgvector_distances(dsn, query_vector, indexed) if dsn and indexed else {}
    for key, _, tokens in candidate_keys:
        if key not in distances:
            distances[key] = 1 - sum(a * b for a, b in zip(query_vector, _embedding(tokens)))
    vector_ranked = sorted(distances, key=lambda key: (distances[key], key))
    vector_ranks = {key: rank for rank, key in enumerate(vector_ranked, 1)}
    lexical_ranked = sorted(scores, key=lambda entry: (-entry[2], _key(entry[0])))
    fused = []
    for lexical_rank, (chunk, _, _, matched_terms) in enumerate(lexical_ranked, 1):
        fused_score = 1 / (30 + lexical_rank) + 1 / (30 + vector_ranks[_key(chunk)])
        cited = {key: value for key, value in chunk.items() if not key.startswith("_")}
        cited["strength"] = round(fused_score, 6)
        cited["matched_terms"] = matched_terms
        fused.append(cited)
    return sorted(fused, key=lambda item: -item["strength"])[:min(limit, 25)]


def answer(
    query: str, tenant: str, role: str = "operator",
    *, extra_chunks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return an extractive answer that abstains if no accessible passage matches."""
    citations = search(query, tenant, role, limit=3, extra_chunks=extra_chunks)
    return {
        "status": "grounded" if citations else "insufficient_evidence",
        "answer": (
            "\n".join(f"{item['text']} [{item['id']} §{item['clause']}, v{item['version']}]"
                      for item in citations)
            or "No accessible policy passage supports an answer."
        ),
        "citations": citations,
    }

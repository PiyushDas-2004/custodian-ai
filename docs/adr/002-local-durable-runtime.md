# ADR 002 — Use a local durable database for the demo

**Status** Accepted for the core demo.

SQLite reduces the infrastructure needed by a first-time contributor and provides local ACID transactions. A durable queue can align case intake and workflow scheduling in one store. Financial operations need carefully bounded writes and uniqueness in the same database.

A PostgreSQL and external queue design can support independent workers and higher contention. It adds multiple recovery domains and needs integration tests for claim ownership, fencing, queue deduplication and concurrent ledger posting. The core demo uses one application deployment and records that production migration separately.

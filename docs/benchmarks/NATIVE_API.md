# Native API benchmark

A Windows run used Python 3.12.7, Uvicorn, the LangGraph engine, SQLite and offline model mode. The service and client ran on loopback on the same host. One warm-up request preceded 250 measured GET requests from up to eight client threads.

| Measurement | Result |
|---|---:|
| Requests | 250 |
| Concurrent clients | 8 |
| Failed requests | 0 |
| Throughput | 234.38 requests/s |
| Median latency | 31.56 ms |
| 95th-percentile latency | 47.25 ms |

The measured route was `/health`. These measurements do not include document extraction, retrieval, reviewer actions, ledger writes, real network latency or a Docker runtime.

A separate native run used the repository workflow smoke command with a local OPA sidecar. It seeded five synthetic cases and observed all at their first expected branch after 3.437 seconds from issuing the seed request. The five paths included paid, pending review, two requests for information and a rejection. This was one wall-clock measurement of a batch, with clients polling case status.

```sh
python scripts/benchmark.py --requests 250 --clients 8
```

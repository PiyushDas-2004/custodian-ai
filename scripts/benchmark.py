"""Measure a single local endpoint with bounded concurrent clients."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from statistics import median, quantiles
from time import perf_counter
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen


def probe(url: str) -> tuple[float, bool]:
    start = perf_counter()
    try:
        with urlopen(url, timeout=5) as response:
            response.read()
            return (perf_counter() - start) * 1000, response.status == 200
    except (URLError, TimeoutError):
        return (perf_counter() - start) * 1000, False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/health")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--clients", type=int, default=8)
    args = parser.parse_args()
    if urlparse(args.url).hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("benchmark target must use a loopback hostname")
    if not 2 <= args.requests <= 10000 or not 1 <= args.clients <= 64:
        parser.error("use 2–10000 requests and 1–64 concurrent clients")
    if not probe(args.url)[1]:
        parser.error("warm-up request failed")
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        results = list(pool.map(probe, [args.url] * args.requests))
    elapsed = perf_counter() - start
    latencies = [latency for latency, _ in results]
    failures = sum(not ok for _, ok in results)
    report = {
        "url": args.url,
        "requests": args.requests,
        "clients": args.clients,
        "failures": failures,
        "requests_per_second": round(len(results) / elapsed, 2),
        "p50_ms": round(median(latencies), 2),
        "p95_ms": round(quantiles(latencies, n=20, method="inclusive")[-1], 2),
    }
    print(json.dumps(report, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

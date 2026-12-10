"""Check policy retrieval against the local vector Compose profile via the web proxy."""

import argparse
from urllib.parse import urlencode

from workflow_smoke import Demo


def search(demo: Demo, query: str, *, status: int = 200) -> dict:
    return demo.request("/api/policies/search?" + urlencode({"q": query}), status=status)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", choices=("available", "unavailable"))
    args = parser.parse_args()
    demo = Demo("http://127.0.0.1:3000")
    demo.assume("operator")
    query = "match the vendor purchase order and goods receipt"
    if args.state == "unavailable":
        payload = search(demo, query, status=503)
        if payload != {"detail": "The policy vector index is unavailable."}:
            raise RuntimeError("Expected a controlled vector retrieval error")
        print("Policy search returned a controlled HTTP 503")
        return

    public = search(demo, query)
    if public["answer"]["status"] != "grounded" or not any(
        item["id"] == "AP-01" and item["clause"] == "1.1" and "goods receipt" in item["text"]
        for item in public["items"]
    ):
        raise RuntimeError("Expected the grounded three-way matching citation")
    restricted = "reviewers concise rationale"
    if any(item["id"] == "RM-01" for item in search(demo, restricted)["items"]):
        raise RuntimeError("Restricted policy was visible to an operator")
    demo.assume("compliance")
    if "RM-01" not in {item["id"] for item in search(demo, restricted)["items"]}:
        raise RuntimeError("Restricted policy was missing for the compliance role")
    print("Grounded PostgreSQL retrieval and role-filtered citations verified through the web proxy")


if __name__ == "__main__":
    main()

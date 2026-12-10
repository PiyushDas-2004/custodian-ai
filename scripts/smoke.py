"""Probe the configured local UI and API once the stack is running."""

import json
import os
from urllib.request import urlopen


def main() -> None:
    api = os.getenv("CUSTODIAN_SMOKE_API", "http://127.0.0.1:8000").rstrip("/")
    web = os.getenv("CUSTODIAN_SMOKE_WEB", "http://127.0.0.1:3000").rstrip("/")
    for base, path in (
        (api, "/health"),
        (api, "/ready"),
        (api, "/openapi.json"),
        (api, "/metrics"),
        (web, "/"),
    ):
        with urlopen(f"{base}{path}", timeout=10) as response:
            body = response.read()
            if not body or response.status != 200:
                raise RuntimeError(f"Unexpected response at {base}{path} ({response.status})")
            if path == "/openapi.json" and not json.loads(body).get("openapi"):
                raise RuntimeError("OpenAPI document lacks a version")
            print(f"{response.status} {base}{path}")


if __name__ == "__main__":
    main()

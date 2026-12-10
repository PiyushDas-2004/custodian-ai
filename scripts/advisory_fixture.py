"""Local OpenAI-compatible fixture for deterministic advisory gateway failures."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

COUNTS = {"required_fields_missing", "conflicting_fields", "review_index", "signal_count"}
MODELS = {"fixture-valid", "fixture-invalid", "fixture-unavailable"}


class Fixture(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        try:
            if self.path != "/v1/chat/completions":
                self.send_json(404, {"error": {"message": "Unknown fixture endpoint"}})
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            model = body["model"]
            system, user = body["messages"]
            context = json.loads(user["content"])
            if (
                model not in MODELS or system["role"] != "system" or user["role"] != "user"
                or set(context) != COUNTS | {"risk_category"}
                or any(type(context[key]) is not int or context[key] < 0 for key in COUNTS)
                or context["risk_category"] not in {"low", "medium", "high"}
                or body["response_format"].get("type") != "json_object" or body["max_tokens"] != 180
            ):
                raise ValueError("Invalid request envelope")
        except (KeyError, ValueError, TypeError, AttributeError):
            self.send_json(422, {"error": {"message": "Advisory fixture rejected the request envelope"}})
            return

        if model == "fixture-unavailable":
            self.send_json(503, {"error": {"message": "Planned local service failure", "type": "server_error"}})
            return
        advisory = {"observation": "Synthetic review evidence is available.", "evidence_tag": "completeness"}
        if model == "fixture-invalid":
            advisory["payment_approved"] = True
        self.send_json(200, {
            "id": "chatcmpl-local-fixture", "object": "chat.completion", "created": 1, "model": model,
            "choices": [{
                "index": 0, "finish_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps(advisory)},
            }],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110},
        })


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Fixture).serve_forever()

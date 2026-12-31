"""A local server that answers as Claude's Messages API does, for the real SDK.

A request with ``stream`` gets server-sent events, any other the whole message.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def rubric_entry(rubric_id, points):
    return {"id": rubric_id, "evidence": "seen", "point_awarded": points, "result": None}


def grade_reply(**overrides) -> dict:
    return {
        "full_explanation": "why", "feedback": "good", "result": None, "points": 5,
        "point_parts": None, "result_parts": None,
        "rubric_eval": [rubric_entry("setup", 2), rubric_entry("final", 1)], **overrides,
    }


class FakeClaude:
    def __init__(self) -> None:
        self.requests: list[tuple[dict, dict]] = []
        self.stop_reason = "end_turn"
        #: Seconds before anything is sent, headers included.
        self.delay = 0.0
        self.text = json.dumps(grade_reply())
        #: The summary of each thinking block, sent only if the request asks.
        self.thinking = ["secret thought"]
        #: Seconds of keepalive events, as Claude sends while it thinks.
        self.think_seconds = 0.0
        #: Error types to send inside the stream, one per request, first first.
        self.stream_errors: list[str] = []
        #: Pieces of the reply to stop before, until ``go`` is set.
        self.hold_at: str | None = None
        self.holding = threading.Event()
        self.go = threading.Event()
        #: Tool calls to make before the reply, ``[(name, input), ...]`` for each request.
        self.tool_rounds: list[list[tuple[str, dict]]] = []
        self.usage = {"input_tokens": 100}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append((dict(self.headers), body))
                time.sleep(fake.delay)
                try:
                    self.send_response(200)
                    if body.get("stream"):
                        self.send_header("Content-Type", "text/event-stream")
                        self.end_headers()
                        for event in fake.events(body):
                            self.wfile.write(
                                f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
                            self.wfile.flush()
                    else:
                        data = json.dumps(fake.message(body)).encode()
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                except OSError:
                    pass  # the client timed out

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self) -> None:
        self.go.set()
        self.server.shutdown()
        self.server.server_close()

    def message(self, body: dict) -> dict:
        return {
            "id": "msg", "type": "message", "role": "assistant", "model": body["model"],
            "content": [
                {"type": "thinking", "thinking": "", "signature": "x"},
                {"type": "text", "text": self.text},
            ],
            "stop_reason": self.stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 40},
        }

    def events(self, body: dict):
        yield {"type": "message_start", "message": {
            **self.message(body), "content": [], "stop_reason": None,
            "usage": {**self.usage, "output_tokens": 1}}}

        shown = body.get("thinking", {}).get("display") == "summarized"
        for index, summary in enumerate(self.thinking):
            def delta(**fields):
                return {"type": "content_block_delta", "index": index, "delta": fields}

            yield {"type": "content_block_start", "index": index,
                   "content_block": {"type": "thinking", "thinking": "", "signature": ""}}
            until = time.monotonic() + self.think_seconds
            while time.monotonic() < until:
                yield delta(type="thinking_delta", thinking="")
                time.sleep(0.02)
            if self.stream_errors:
                yield {"type": "error", "error": {"type": self.stream_errors.pop(0), "message": "no"}}
                return
            yield delta(type="thinking_delta", thinking=summary if shown else "")
            yield delta(type="signature_delta", signature="x")
            yield {"type": "content_block_stop", "index": index}

        index = len(self.thinking)
        if self.tool_rounds and body.get("tools") and body.get("tool_choice", {}).get("type") != "none":
            for number, (name, arguments) in enumerate(self.tool_rounds.pop(0), index):
                yield {"type": "content_block_start", "index": number, "content_block": {
                    "type": "tool_use", "id": f"call{len(self.requests)}_{number}", "name": name, "input": {}}}
                yield {"type": "content_block_delta", "index": number,
                       "delta": {"type": "input_json_delta", "partial_json": json.dumps(arguments)}}
                yield {"type": "content_block_stop", "index": number}
            yield {"type": "message_delta", "usage": {"output_tokens": 40},
                   "delta": {"stop_reason": "tool_use", "stop_sequence": None}}
            yield {"type": "message_stop"}
            return
        yield {"type": "content_block_start", "index": index,
               "content_block": {"type": "text", "text": ""}}
        cut = self.text.index(self.hold_at) if self.hold_at else len(self.text)
        for piece in (self.text[:cut], self.text[cut:]):
            for start in range(0, len(piece), 7):
                yield {"type": "content_block_delta", "index": index,
                       "delta": {"type": "text_delta", "text": piece[start:start + 7]}}
            if self.hold_at and not self.go.is_set():
                self.holding.set()
                self.go.wait(timeout=10)
        yield {"type": "content_block_stop", "index": index}
        yield {"type": "message_delta", "usage": {"output_tokens": 40},
               "delta": {"stop_reason": self.stop_reason, "stop_sequence": None}}
        yield {"type": "message_stop"}

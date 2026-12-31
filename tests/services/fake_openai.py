"""A local server that answers as OpenAI's Responses API does, for the real SDK."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOpenAI:
    def __init__(self, text: str) -> None:
        self.requests: list[dict] = []
        self.text = text
        #: Tool calls to make before the reply, ``[(name, input), ...]`` for each request.
        self.tool_rounds: list[list[tuple[str, dict]]] = []
        #: Statuses to answer with first, in place of a reply.
        self.fail: list[int] = []
        self.delay = 0.0
        self.usage = {"input_tokens": 100, "output_tokens": 40, "cached": 0}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                time.sleep(fake.delay)
                status = fake.fail.pop(0) if fake.fail else 200
                data = json.dumps(fake.reply(body) if status == 200 else {"error": {"message": "no"}}).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass  # the client timed out

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def reply(self, body: dict) -> dict:
        number = len(self.requests)
        output = [{"type": "reasoning", "id": f"rs{number}", "summary": [], "encrypted_content": f"sealed{number}"}]
        if self.tool_rounds and body.get("tools") and body.get("tool_choice") != "none":
            output += [{"type": "function_call", "id": f"fc{number}_{i}", "call_id": f"call{number}_{i}", "name": name,
                        "arguments": json.dumps(arguments), "status": "completed"}
                       for i, (name, arguments) in enumerate(self.tool_rounds.pop(0))]
        else:
            output.append({"type": "message", "id": f"msg{number}", "role": "assistant", "status": "completed",
                           "content": [{"type": "output_text", "text": self.text, "annotations": []}]})
        use = self.usage
        return {
            "id": f"resp{number}", "object": "response", "created_at": 0, "status": "completed", "model": body["model"],
            "output": output, "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": use["input_tokens"], "output_tokens": use["output_tokens"],
                      "input_tokens_details": {"cached_tokens": use["cached"]},
                      "output_tokens_details": {"reasoning_tokens": 0},
                      "total_tokens": use["input_tokens"] + use["output_tokens"]},
        }

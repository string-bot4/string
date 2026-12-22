"""The kit's real commands, as Remy runs them, against a gateway of ours on this machine: the daily check of a new kit
(`kit-update.yml`) must notice a command that changed. Nothing here leaves the machine."""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from remy import run
from remy.steps import problems_of


def offer(number, topic):
    return {"issue": number, "title": "A topic", "topic_id": topic, "subcategory": "tech/ai", "languages": "en, it",
            "reply_by": "2026-12-22T18:00:00+00:00", "trial": True, "open": True, "state": "awaiting_reply",
            "deliver_by": None}


class Desk(BaseHTTPRequestHandler):
    """GitHub's sign-in for the run and the gateway: two offers, the first one expired in the meantime."""

    def answer(self, status, data):
        self.server.calls.append((self.command, self.path.split("?")[0], self.headers.get("Authorization")))
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/oidc"):
            return self.answer(200, {"value": "run-token"})
        return self.answer(200, {"status": "trial", "deliveries": [],
                                 "assignments": [offer(4, "2026-12-22-one"), offer(5, "2026-12-22-two")]})

    def do_POST(self):
        if self.path == "/v1/assignments/4/accept":
            return self.answer(409, {"error": {"code": "expired", "message": "Too late"}})
        return self.answer(200, {})

    def log_message(self, *args):
        pass


@pytest.fixture
def desk(monkeypatch):
    with HTTPServer(("127.0.0.1", 0), Desk) as server:
        server.calls = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        address = f"http://127.0.0.1:{server.server_port}"
        monkeypatch.setenv("PATH", f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        monkeypatch.setenv("AISTRINGERS_GATEWAY", address)
        monkeypatch.delenv("AISTRINGERS_TOKEN_FILE", raising=False)
        monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", f"{address}/oidc?v=1")
        monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "request-token")
        yield server
        server.shutdown()


def test_poll_accepts_writes_the_request_and_reports_the_offer_not_accepted(desk, tmp_path):
    polled = run.kit("poll", "--auto-accept", "--requests", str(tmp_path / "requests"))
    assert polled.returncode == 3, polled.stderr
    assert polled.stdout.startswith("status: trial")
    assert [path.name for path in (tmp_path / "requests").glob("*.json")] == ["5.json"]
    request = json.loads((tmp_path / "requests" / "5.json").read_text(encoding="utf-8"))
    assert (request["issue"], request["topic_id"], request["trial"]) == (5, "2026-12-22-two", True)
    assert request["deliver_by_estimate"]
    assert ("POST", "/v1/assignments/5/accept", "Bearer run-token") in desk.calls


def test_check_gives_the_problems_the_model_is_asked_to_fix(desk, tmp_path):
    """A draft with a wrong format: its sources are never read, so nothing goes on the network."""
    draft = tmp_path / "5.json"
    draft.write_text(json.dumps({"topic_id": "2026-12-22-two"}))
    problems = problems_of(run.check(draft))
    assert problems["format"] and all(problem["where"] is not None and problem["message"] for problem in problems["format"])
    assert desk.calls == []

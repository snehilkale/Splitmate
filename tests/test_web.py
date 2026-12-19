import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from splitmate.web import make_handler


@pytest.fixture
def base(db_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(str(db_path), "₹"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def call(base, path, body=None, headers=None):
    req = urllib.request.Request(base + path, headers=headers or {"Content-Type": "application/json"},
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_full_flow(base):
    assert call(base, "/")[0] == 200
    for n in ("A", "B", "C"):
        assert call(base, "/api/members", {"name": n})[0] == 200
    status, _ = call(base, "/api/expenses", {"payer": "A", "amount": "100", "description": "x",
                                             "split": "equal", "participants": ["A", "B", "C"],
                                             "date": "2026-05-01"})
    assert status == 200
    status, _ = call(base, "/api/payments", {"from": "B", "to": "A", "amount": "10", "date": "2026-05-02"})
    assert status == 200
    state = json.loads(call(base, "/api/state?month=2026-05")[1])
    assert {m["name"]: m["balance"] for m in state["members"]} == {"A": 5666, "B": -2333, "C": -3333}
    assert state["summary"]["total"] == 10000 and state["plan"]
    status, csv_bytes = call(base, "/api/export?type=expenses&month=2026-05")
    assert status == 200 and csv_bytes.startswith(b"id,date,description")


def test_errors_are_400_json(base):
    status, body = call(base, "/api/expenses", {"payer": "Ghost", "amount": "10", "description": "x",
                                                "split": "equal", "participants": ["Ghost"]})
    assert status == 400 and "Unknown member" in json.loads(body)["error"]
    status, body = call(base, "/api/members", {"name": " "})
    assert status == 400


def test_rejects_non_json_and_foreign_host(base):
    assert call(base, "/api/members", {"name": "X"}, headers={"Content-Type": "text/plain"})[0] == 415
    assert call(base, "/api/state", headers={"Host": "evil.example"})[0] == 403

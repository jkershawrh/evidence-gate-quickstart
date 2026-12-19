"""End-to-end: the evidence gate over HTTP, one full preregister→falsify cycle."""

import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def server():
    g = load("gate_e2e", SRC / "gate.py")
    g._claims.clear()
    g._journal.clear()
    g.JOURNAL_PATH = ""
    server = g.Server(("127.0.0.1", 0), g.Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield g, port
    server.shutdown()


def call(port, method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=data, headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_full_discipline_over_http(server):
    g, port = server

    # 1. a measurement against an unregistered claim is rejected outright
    status, body = call(port, "POST", "/api/v1/measurements",
                        {"claim_id": "ghost", "value": 99, "producer": "h", "source_hash": "hash12345"})
    assert status == 404 and body["decision"] == "rejected"

    # 2. preregister with a hard bar
    status, body = call(port, "POST", "/api/v1/register",
                        {"claim_id": "accuracy", "description": "held-out accuracy",
                         "threshold": 90, "direction": "at_least", "producer": "eval-v1"})
    assert status == 201 and body["state"] == "PREREGISTERED"

    # 3. the criteria cannot be loosened after the fact
    status, body = call(port, "POST", "/api/v1/register",
                        {"claim_id": "accuracy", "threshold": 70,
                         "direction": "at_least", "producer": "eval-v1"})
    assert status == 409

    # 4. a passing measurement confirms
    status, body = call(port, "POST", "/api/v1/measurements",
                        {"claim_id": "accuracy", "value": 93, "producer": "eval-v1", "source_hash": "hash12345"})
    assert status == 200 and body["decision"] == "confirmed"

    # 5. a wrong producer is quarantined, not counted
    status, body = call(port, "POST", "/api/v1/measurements",
                        {"claim_id": "accuracy", "value": 99, "producer": "impostor", "source_hash": "hash12345"})
    assert status == 403 and body["decision"] == "quarantined"

    # 6. a failing measurement falsifies — and stays falsified
    status, body = call(port, "POST", "/api/v1/measurements",
                        {"claim_id": "accuracy", "value": 61, "producer": "eval-v1", "source_hash": "hash67890"})
    assert body["decision"] == "falsified"
    call(port, "POST", "/api/v1/measurements",
         {"claim_id": "accuracy", "value": 99, "producer": "eval-v1", "source_hash": "hashabcde"})
    status, body = call(port, "GET", "/api/v1/claims/accuracy")
    assert body["state"] == "FALSIFIED" and body["confirmed"] == 2

    # 7. the journal carries the whole story
    status, body = call(port, "GET", "/api/v1/journal")
    events = [e["event"] for e in body]
    for expected in ("registered", "confirmed", "quarantined", "falsified",
                     "submit_rejected"):
        assert expected in events


def test_bad_input_is_rejected(server):
    g, port = server
    status, _ = call(port, "POST", "/api/v1/register", {"claim_id": "x"})
    assert status == 400

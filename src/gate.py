"""An evidence gate for automated decisions: prove it before you claim it.

The failure mode this component exists for: an automated system makes a
claim ("the model is accurate", "the migration is safe"), someone asks for
proof, and the proof is assembled *after* the decision — when it is
marketing, not evidence. This gate enforces the order:

  PREREGISTER   a claim is registered with its acceptance criteria BEFORE
                any measurement exists: a threshold, a direction, and the
                producer whose output counts as evidence.
  SUBMIT        measurements arrive bound to their producer (a content
                hash); the gate evaluates them against the *registered*
                criteria — never against criteria chosen later.
  FALSIFY       a measurement that fails its preregistered criteria
                FALSIFIES the claim, and the falsification is sticky: no
                number of later passes erases it. Re-rolls are the failure
                mode this rule exists to prevent.
  QUARANTINE    a submission whose producer hash does not match the
                registration is quarantined — counted as neither confirm
                nor falsify, and visible in the claim's record.

Every decision is journaled: registration, confirmation, falsification,
quarantine, and rejected attempts (unregistered claims, post-hoc criteria
changes). The journal is the record; the live state is a cache.

The gate holds no opinions about what your claims mean. Threshold,
direction, and producer identity are yours; the arithmetic and the order
of operations are the whole discipline. It pairs with the
agent-authority-quickstart: a FALSIFIED claim should feed a revocation,
not a retry loop.
"""

import hashlib
import json
import logging
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

CONFIG_PATH = os.environ.get("EVIDENCE_CONFIG", "/etc/evidence-gate/policy.yaml")
JOURNAL_PATH = os.environ.get("EVIDENCE_JOURNAL", "")

log = logging.getLogger("evidence-gate")

# --- state --------------------------------------------------------------------
# claims: id -> {description, threshold, direction, producer, registered_at,
#                 confirmed: n, falsified: bool, quarantined: n, readings: [...]}
_claims = {}
_journal = []


def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def record(event, **fields):
    entry = {"ts": time.time(), "event": event, **fields}
    _journal.append(entry)
    if JOURNAL_PATH:
        with open(JOURNAL_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    return entry


def producer_hash(content):
    """Bind evidence to its producer: hash of the artifact that made it."""
    if isinstance(content, str):
        content = content.encode()
    return hashlib.sha256(content).hexdigest()[:16]


def register(claim_id, description, threshold, direction, producer):
    """PREREGISTER a claim. Fails if it already exists — criteria are immutable."""
    if claim_id in _claims:
        record("register_rejected", claim=claim_id,
               reason="already registered; criteria are immutable")
        return None
    if direction not in ("at_least", "at_most"):
        record("register_rejected", claim=claim_id, reason="direction must be at_least/at_most")
        return None
    claim = {
        "claim_id": claim_id,
        "description": description,
        "threshold": float(threshold),
        "direction": direction,
        "producer": producer,
        "registered_at": time.time(),
        "confirmed": 0,
        "falsified": False,
        "quarantined": 0,
        "readings": [],
    }
    _claims[claim_id] = claim
    record("registered", claim=claim_id, threshold=claim["threshold"],
           direction=direction, producer=producer)
    return claim


def submit(claim_id, value, producer, source_hash):
    """SUBMIT a measurement against a preregistered claim.

    Returns a decision: confirmed / falsified / quarantined / rejected,
    with the registered criteria echoed so the caller can see the gate
    applied the preregistered bar, not a retrofitted one.
    """
    claim = _claims.get(claim_id)
    if claim is None:
        record("submit_rejected", claim=claim_id, reason="not preregistered")
        return {"decision": "rejected", "reason": "claim is not preregistered"}
    if producer != claim["producer"]:
        record("quarantined", claim=claim_id, submitted_producer=producer,
               expected=claim["producer"], value=value)
        claim["quarantined"] += 1
        return {"decision": "quarantined",
                "reason": "producer does not match registration",
                "expected_producer": claim["producer"]}
    if len(source_hash) < 8:
        record("quarantined", claim=claim_id, reason="source hash too short",
               value=value)
        claim["quarantined"] += 1
        return {"decision": "quarantined", "reason": "source hash too short"}

    passed = (value >= claim["threshold"] if claim["direction"] == "at_least"
              else value <= claim["threshold"])
    reading = {"ts": time.time(), "value": value, "passed": passed,
               "source": source_hash}
    claim["readings"].append(reading)
    if passed:
        claim["confirmed"] += 1
        record("confirmed", claim=claim_id, value=value,
               threshold=claim["threshold"], source=source_hash)
        decision = "confirmed"
    else:
        # falsification is sticky: no count of later passes erases it
        if not claim["falsified"]:
            claim["falsified"] = True
            record("falsified", claim=claim_id, value=value,
                   threshold=claim["threshold"], source=source_hash)
        decision = "falsified"
    return {
        "decision": decision,
        "claim_id": claim_id,
        "value": value,
        "registered_threshold": claim["threshold"],
        "direction": claim["direction"],
        "falsified": claim["falsified"],
    }


def status_of(claim_id):
    claim = _claims.get(claim_id)
    if claim is None:
        return None
    if claim["falsified"]:
        state = "FALSIFIED"
    elif claim["confirmed"] > 0:
        state = "CONFIRMED"
    else:
        state = "PREREGISTERED"
    return {"claim_id": claim_id, "state": state,
            "confirmed": claim["confirmed"],
            "quarantined": claim["quarantined"],
            "threshold": claim["threshold"],
            "direction": claim["direction"],
            "producer": claim["producer"],
            "readings": len(claim["readings"])}


# --- http ---------------------------------------------------------------------

CONFIG = {}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _respond(self, status, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return body if isinstance(body, dict) else None

    def do_GET(self):  # noqa: N802 - http.server naming
        path = self.path.rstrip("/")
        if path in ("/healthz", "/readyz"):
            self._respond(200, {"status": "ok",
                                "claims": sorted(_claims)})
            return
        if path.startswith("/api/v1/claims/"):
            claim_id = path.rsplit("/", 1)[-1]
            status = status_of(claim_id)
            if status is None:
                self._respond(404, {"error": "unknown claim"})
                return
            self._respond(200, status)
            return
        if path == "/api/v1/journal":
            self._respond(200, _journal[-100:])
            return
        self._respond(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802 - http.server naming
        path = self.path.rstrip("/")
        body = self._read_body()
        if body is None:
            self._respond(400, {"error": "body is not a JSON object"})
            return
        if path == "/api/v1/register":
            for field in ("claim_id", "threshold", "direction", "producer"):
                if field not in body:
                    self._respond(400, {"error": f"{field} is required"})
                    return
            claim = register(body["claim_id"], body.get("description", ""),
                             body["threshold"], body["direction"], body["producer"])
            if claim is None:
                self._respond(409, {"error": "already registered, or invalid direction"})
                return
            self._respond(201, status_of(body["claim_id"]))
            return
        if path == "/api/v1/measurements":
            for field in ("claim_id", "value", "producer", "source_hash"):
                if field not in body:
                    self._respond(400, {"error": f"{field} is required"})
                    return
            decision = submit(body["claim_id"], body["value"],
                              body["producer"], body["source_hash"])
            code = {"confirmed": 200, "falsified": 200,
                    "quarantined": 403, "rejected": 404}[decision["decision"]]
            self._respond(code, decision)
            return
        self._respond(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        return


class Server(ThreadingHTTPServer):
    request_queue_size = 128


def main():
    global CONFIG  # noqa: PLW0603 - set once
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stdout)
    CONFIG = load_config()
    for claim in CONFIG.get("claims", []):
        register(claim["claim_id"], claim.get("description", ""),
                 claim["threshold"], claim["direction"], claim["producer"])
    listen = os.environ.get("EVIDENCE_LISTEN", "0.0.0.0:8080")
    host, _, port = listen.rpartition(":")
    log.info("evidence gate on %s, %d preregistered claim(s)",
             listen, len(_claims))
    Server((host or "0.0.0.0", int(port)), Handler).serve_forever()


if __name__ == "__main__":
    main()

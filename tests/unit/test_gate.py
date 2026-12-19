"""Unit tests: preregistration, immutability, sticky falsification, quarantine."""

import importlib.util
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def load_gate():
    spec = importlib.util.spec_from_file_location("gate", SRC / "gate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["gate"] = module
    spec.loader.exec_module(module)
    module._claims.clear()
    module._journal.clear()
    module.JOURNAL_PATH = ""
    return module


# --- PREREGISTER -----------------------------------------------------------------

def test_unregistered_claims_have_no_evidence_path():
    g = load_gate()
    decision = g.submit("ghost-claim", 99.0, "harness", "abcdef1234")
    assert decision["decision"] == "rejected"


def test_registration_records_criteria_before_any_measurement():
    g = load_gate()
    claim = g.register("c1", "p95 under 500ms", 500, "at_most", "harness-v1")
    assert claim["threshold"] == 500.0 and claim["direction"] == "at_most"
    assert g.status_of("c1")["state"] == "PREREGISTERED"


def test_criteria_are_immutable():
    g = load_gate()
    g.register("c1", "x", 500, "at_most", "harness-v1")
    again = g.register("c1", "x", 900, "at_most", "harness-v1")  # try to loosen
    assert again is None
    assert g._claims["c1"]["threshold"] == 500.0  # the original bar stands


def test_invalid_direction_is_rejected():
    g = load_gate()
    assert g.register("c1", "x", 5, "approximately", "h") is None


# --- SUBMIT: preregistered criteria, echoed ---------------------------------------

def test_passing_measurement_confirms():
    g = load_gate()
    g.register("c1", "accuracy", 90, "at_least", "eval-v1")
    decision = g.submit("c1", 93.5, "eval-v1", "hash12345")
    assert decision["decision"] == "confirmed"
    assert decision["registered_threshold"] == 90  # the registered bar, echoed


def test_failing_measurement_falsifies():
    g = load_gate()
    g.register("c1", "accuracy", 90, "at_least", "eval-v1")
    decision = g.submit("c1", 71.0, "eval-v1", "hash12345")
    assert decision["decision"] == "falsified"
    assert g.status_of("c1")["state"] == "FALSIFIED"


def test_falsification_is_sticky():
    # the re-roll is the failure mode this rule exists to prevent
    g = load_gate()
    g.register("c1", "accuracy", 90, "at_least", "eval-v1")
    g.submit("c1", 71.0, "eval-v1", "hash12345")   # fails
    g.submit("c1", 95.0, "eval-v1", "hash67890")   # later passes...
    g.submit("c1", 99.0, "eval-v1", "hashabcde")   # ...any number of them
    assert g.status_of("c1")["state"] == "FALSIFIED"
    assert g._claims["c1"]["confirmed"] == 2  # they are counted...
    # ...but they do not erase the falsification


# --- QUARANTINE -------------------------------------------------------------------

def test_wrong_producer_is_quarantined_not_counted():
    g = load_gate()
    g.register("c1", "accuracy", 90, "at_least", "eval-v1")
    decision = g.submit("c1", 99.0, "some-other-harness", "hash12345")
    assert decision["decision"] == "quarantined"
    status = g.status_of("c1")
    assert status["confirmed"] == 0 and status["quarantined"] == 1
    assert status["state"] == "PREREGISTERED"  # no evidence either way


def test_source_hash_binding_is_required():
    g = load_gate()
    g.register("c1", "accuracy", 90, "at_least", "eval-v1")
    assert g.submit("c1", 99.0, "eval-v1", "short")["decision"] == "quarantined"


def test_producer_hash_is_stable_and_short():
    g = load_gate()
    h1 = g.producer_hash("benchmark.py content")
    h2 = g.producer_hash("benchmark.py content")
    h3 = g.producer_hash("benchmark.py content ")
    assert h1 == h2 and h1 != h3 and len(h1) == 16


# --- the journal -----------------------------------------------------------------

def test_every_decision_is_journaled():
    g = load_gate()
    g.register("c1", "x", 1, "at_most", "h")
    g.submit("c1", 0.5, "h", "hash12345")          # confirmed
    g.submit("c1", 2.0, "h", "hash67890")          # falsified
    g.submit("c1", 0.1, "other", "hashabcde")      # quarantined
    g.submit("ghost", 1, "h", "hashfghij")         # rejected
    events = [e["event"] for e in g._journal]
    for expected in ("registered", "confirmed", "falsified",
                     "quarantined", "submit_rejected"):
        assert expected in events


def test_journal_carries_the_registered_bar_not_a_retrofitted_one():
    g = load_gate()
    g.register("c1", "x", 500, "at_most", "h")
    g.submit("c1", 400, "h", "hash12345")
    entry = [e for e in g._journal if e["event"] == "confirmed"][-1]
    assert entry["threshold"] == 500  # what was applied, on the record


def test_config_preregisters_on_startup():
    g = load_gate()
    config = g.load_config(SRC / "policy.yaml")
    for claim in config["claims"]:
        g.register(claim["claim_id"], claim.get("description", ""),
                   claim["threshold"], claim["direction"], claim["producer"])
    assert g.status_of("latency-p95-under-500ms")["state"] == "PREREGISTERED"
    # and its criteria are the file's, not the submitter's
    assert g._claims["accuracy-at-least-90"]["threshold"] == 90

"""Contract test stub — implement against contracts/openapi/evidence-gate-quickstart.yaml."""

import json
from pathlib import Path

import yaml

CONTRACT = (
    Path(__file__).resolve().parents[2]
    / "contracts" / "openapi" / "evidence-gate-quickstart.yaml"
)


def test_openapi_loads():
    with open(CONTRACT) as handle:
        contract = yaml.safe_load(handle)
    assert contract["openapi"].startswith("3.")


def test_contract_declares_the_discipline_shapes():
    with open(CONTRACT) as handle:
        contract = yaml.safe_load(handle)
    measurements = contract["paths"]["/api/v1/measurements"]["post"]["responses"]
    assert "403" in measurements, "quarantine shape must be declared"
    assert "404" in measurements, "unregistered rejection must be declared"
    assert "registered_threshold" in json.dumps(contract)

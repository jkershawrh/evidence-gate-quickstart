# Evidence Gate — Architecture

Your harness makes claims; the gate decides whether to count the proof. Claims are preregistered with a threshold, a direction, and the producer whose output counts. Measurements are judged against the registered bar and the journal is the record.

```mermaid
flowchart LR
    Preregister["Preregister<br/>claim + threshold + producer"] --> Submit["Submit<br/>value + producer + source_hash"]
    Submit --> Check{"Producer<br/>matches?"}
    Check -- "no / hash too short" --> Quarantine[(Quarantine<br/>visible, not counted)]
    Check -- "yes" --> Evaluate{"Value meets<br/>registered bar?"}
    Evaluate -- "pass" --> Confirm[(Confirmed<br/>counted)]
    Evaluate -- "fail" --> Falsify[(FALSIFIED<br/>sticky)]

    Confirm --> Journal[(Journal<br/>every decision + bar)]
    Falsify --> Journal
    Quarantine --> Journal
    Journal --> ClaimState["Claim state<br/>PREREGISTERED / CONFIRMED / FALSIFIED"]

    classDef reg fill:#EEF2FF,stroke:#4F46E5;
    classDef gate fill:#1E1B4B,stroke:#1E2761,color:#fff;
    classDef bad fill:#FEF2F2,stroke:#F87171;
    class Preregister reg;
    class Submit,Check,Evaluate gate;
    class Quarantine,Falsify bad;
```

Re-export the image committed at `docs/images/architecture.svg`:

```bash
npx --yes @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg
```

## Honesty rules (the contract this diagram encodes)

Every rule is tested:

* No measurement without preregistration — unregistered claims are rejected (404), not silently counted. `tests/unit/test_gate.py`
* Criteria are immutable — re-registering a claim fails with 409; the original bar stands. `tests/unit/test_gate.py`
* Falsification is sticky — a failing measurement marks the claim FALSIFIED and later passes never erase it. `tests/unit/test_gate.py`
* Evidence is bound to its producer — wrong producer or source hash shorter than 8 chars is quarantined (403), visible but never counted. `tests/unit/test_gate.py`
* Every decision — including rejections — is journaled with the bar that was applied. `tests/integration/test_discipline.py`

## What this does not claim

The gate cannot tell a real measurement from a fabricated one that quotes the right producer and hash. Source binding raises the cost of fabrication; defeating it needs cryptographic provenance (`are-immutable-ledger`) — deliberately not pretended here.

No benchmark baseline is recorded yet; `tests/benchmark_rubric.yaml` is empty until the gate's decision latency is measured in a target environment.

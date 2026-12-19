# Prove It Before You Claim It

Every automated decision that quotes a number — accuracy, latency, cost,
safety — has the same failure mode: the proof gets assembled *after* the
decision, when it's marketing. This quickstart deploys an **evidence gate**
that enforces the order of operations:

```
PREREGISTER ──▶ claim + acceptance criteria exist BEFORE any measurement
SUBMIT      ──▶ measurements are judged against the registered bar, echoed back
FALSIFY     ──▶ a failed measurement falsifies the claim — sticky; re-rolls don't erase it
QUARANTINE  ──▶ evidence from an unregistered producer is isolated, never counted
```

```
your harness ──POST /api/v1/measurements──▶ evidence gate
                    │  (claim_id, value, producer, source_hash)
                    ├─ 200 confirmed / falsified   (registered_threshold echoed)
                    ├─ 403 quarantined             (producer mismatch, no binding)
                    └─ 404 rejected                (claim was never preregistered)
```

## The four rules, tested

| Rule | Why |
|---|---|
| **No measurement without preregistration** | a claim with no registered criteria has no evidence path at all |
| **Criteria are immutable once registered** | re-registering a claim fails (409); the original bar stands — no retrospective goalpost moves |
| **Falsification is sticky** | a failing measurement marks the claim FALSIFIED and later passes are counted but never erase it — the re-roll is the failure mode this exists to prevent |
| **Evidence is bound to its producer** | a submission from the wrong producer, or without a source hash, is quarantined and visible |

Every decision — including rejections — is journaled with the bar that was
applied. The journal is the record; live state is a cache.

## Run it

```sh
python3 -m pip install pyyaml pytest
make test-all                                      # the five-stage matrix
EVIDENCE_CONFIG=src/policy.yaml python3 src/gate.py
# preregister, then measure, then try to cheat:
curl -s localhost:8080/api/v1/register -H 'Content-Type: application/json' \
  -d '{"claim_id":"accuracy","threshold":90,"direction":"at_least","producer":"eval-v1"}'
curl -s localhost:8080/api/v1/measurements -H 'Content-Type: application/json' \
  -d '{"claim_id":"accuracy","value":93,"producer":"eval-v1","source_hash":"run-42"}'
curl -s localhost:8080/api/v1/claims/accuracy
```

## The contract

| Env var | Meaning |
|---|---|
| `EVIDENCE_LISTEN` | listen address, default `0.0.0.0:8080` |
| `EVIDENCE_CONFIG` | policy YAML with claims preregistered at startup |
| `EVIDENCE_JOURNAL` | append the JSONL journal here (empty = in memory) |

## What this does not claim

- **The gate cannot tell a real measurement from a fabricated one that
  quotes the right producer and hash.** Source binding raises the cost of
  fabrication; defeating it needs cryptographic provenance (see
  [are-immutable-ledger]) — a different component, deliberately not
  pretended here.
- **The thresholds are yours.** The gate enforces that the bar exists
  before the measurement and never moves; it cannot tell whether 90% is
  the *right* bar. That judgment is the human's, and preregistration is
  what makes it reviewable.
- **Not a database**: process-local state, journal file optional, no
  multi-replica consensus.

## Evidence

- [validation matrix](tests/validation_matrix.yaml)
- [claim registry](tests/claim_registry.yaml) — this repo is graded by the
  same discipline it teaches (the `quickstart-factory` grader enforces it)

Provenance: the preregistration-and-falsification discipline is from the
[governed-evidence] and [governed-quant] projects; the quarantine rule
follows [earned-authority-kit]'s evidence-admission pattern. It pairs with
[agent-authority-quickstart]: a FALSIFIED claim should feed a revocation,
not a retry loop.

[governed-evidence]: https://github.com/jkershawrh/governed-evidence
[governed-quant]: https://github.com/jkershawrh/governed-quant
[earned-authority-kit]: https://github.com/jkershawrh/earned-authority-kit
[agent-authority-quickstart]: https://github.com/jkershawrh/agent-authority-quickstart
[are-immutable-ledger]: https://github.com/jkershawrh/are-immutable-ledger

Licensed under the [Apache License 2.0](LICENSE).

# Prove It Before You Claim It
> ✅ Published on [docs.redhat.com/learn/ai-quickstarts](https://www.docs.redhat.com/learn/ai-quickstarts) — part of the **Red Hat AI Quickstart** catalog. Source: `rhpds/showroom` via `ai-quickstart-pub`.

Deploy an evidence gate on OpenShift that enforces preregistration — claims declare their bar before any measurement, and falsification sticks.

## Table of Contents

- [Overview](#overview)
- [Detailed description](#detailed-description)
  - [See it in action](#see-it-in-action)
  - [Architecture diagrams](#architecture-diagrams)
- [Requirements](#requirements)
  - [Minimum hardware requirements](#minimum-hardware-requirements)
  - [Minimum software requirements](#minimum-software-requirements)
  - [Required user permissions](#required-user-permissions)
- [Deploy](#deploy)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Validating the deployment](#validating-the-deployment)
  - [Delete](#delete)
- [Repository structure](#repository-structure)
- [References](#references)
- [Technical details](#technical-details)
- [Tags](#tags)

## Overview

Teams that let automated harnesses quote numbers — accuracy, latency, cost, safety — routinely assemble proof after the decision, when it is marketing. This quickstart deploys a lightweight evidence gate that flips the order: claims are preregistered with threshold, direction, and producer before any measurement exists. Measurements are judged against the registered bar, echoed back to the caller; failed claims are sticky-falsified so re-rolls do not erase them; and evidence from an unregistered producer is quarantined, never counted, but left visible for review.

## Detailed description

Governance fails when the bar moves after the measurement. An evaluation harness reports 93% accuracy and the threshold is remembered as 90%; a second harness reports a different number and the story changes. The gate removes that discretion by making the claim the unit of governance: a claim is a named threshold with a direction (`at_least` / `at_most`) and the single producer whose output counts as evidence.

This quickstart deploys the gate as a single stateless HTTP service on Red Hat OpenShift. At startup it preregisters any claims declared in `src/policy.yaml` (mounted as a ConfigMap); at runtime callers preregister additional claims over `POST /api/v1/register` and submit measurements over `POST /api/v1/measurements`. Each decision — confirmed, falsified, quarantined, or rejected — is journaled with the bar that was applied, and claim state (`PREREGISTERED` / `CONFIRMED` / `FALSIFIED`) is visible at `GET /api/v1/claims/{id}` and `GET /api/v1/journal`.

Typical deployment: platform or QA engineers operate the gate and the policy ConfigMap; model and evaluation teams submit from their harnesses with a producer identity and a source hash. In a workshop the whole discipline is demonstrable in three `curl` calls: register, measure, try to cheat — and the journal shows the gate applied the preregistered bar, not a retrofitted one.

### See it in action

Live validation on `rhgaudi3s2` exercised the full discipline against a deployed gate in `qs-factory` (`docs/evidence/2026-12-19-live-discipline.md`):

* **Discipline lifecycle:** preregistration at startup, rejection of an unregistered claim (404), immutability on re-register (409), confirmation with the registered threshold echoed, quarantine for wrong producer (403) and for a short source hash (403) — even the live harness was refused for an inadequate binding — sticky falsification (later passes counted but state stays `FALSIFIED`), and a journal carrying every decision with its bar.
* **API demo (3 min):** `curl` sequence — register, submit, read claim, read journal — is reproducible with [Validating the deployment](#validating-the-deployment).
* **Walkthrough:** [Architecture & workflow](docs/ARCHITECTURE.md) describes the gate internals and honesty rules.

### Architecture diagrams

![Evidence gate flow: preregister a claim with threshold and producer, submit a measurement, quarantine on producer mismatch, confirm or falsify against the registered bar, journal every decision](docs/images/architecture.svg)

*Architecture: preregister → submit → falsify / quarantine → journal. The gate enforces four rules: no measurement without preregistration, immutable criteria, sticky falsification, and producer-bound quarantine. Every decision is journaled with the registered bar.*

Diagram source: `docs/ARCHITECTURE.md`'s `flowchart LR` (Preregister → Submit → Check producer → Evaluate → Journal). Re-export with `npx @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg`.

## Requirements

### Minimum hardware requirements

**Application (evidence gate):**

* CPU: 100m request / 1000m limit
* Memory: 128Mi request / 256Mi limit
* No GPU required
* Minimal persistent storage (optional journal file, < 100 MiB for typical workloads)

### Minimum software requirements

* Red Hat OpenShift 4.14 or later (tested: 4.16+)
* `oc` CLI 4.14+ (authenticated to your cluster)
* Python 3.11+ on the workstation for local validation (`make test-all`)
* `helm` CLI 3.12+ (only if deploying via Helm; plain `oc apply -k deploy/` works without it)

### Required user permissions

This quickstart is deployable by **regular project users with standard permissions** — no cluster-admin access required.

Sufficient permissions:

* Create a project/namespace on the target cluster
* Create Deployments, Services, Routes, and ConfigMaps inside that namespace
* Apply Kustomize overlays to that namespace

No `ClusterRole` or cluster-scoped creation is needed.

## Deploy

### Prerequisites

Before deploying, ensure you have:

* Access to a Red Hat OpenShift cluster (meet [Minimum software requirements](#minimum-software-requirements))
* `oc` CLI installed and `oc` logged in (`oc whoami` succeeds)
* Network reachability to the cluster's API and image registry

### Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/jkershawrh/evidence-gate-quickstart.git
   cd evidence-gate-quickstart
   ```

2. Create a new project:

   ```bash
   PROJECT="evidence-gate-demo"
   oc new-project ${PROJECT}
   ```

3. Deploy with Kustomize (no Helm required):

   ```bash
   oc apply -k deploy/ -n ${PROJECT}
   ```

   Or build and push your own image first:

   ```bash
   podman build -t quay.io/your-org/evidence-gate:latest -f Dockerfile .
   podman push quay.io/your-org/evidence-gate:latest
   # then update deploy/deployment.yaml image and re-apply
   ```

4. Wait for rollout:

   ```bash
   oc rollout status deploy/evidence-gate -n ${PROJECT} --timeout=120s
   ```

### Validating the deployment

1. Check pods:

   ```bash
   oc get pods -n ${PROJECT}
   # expect: evidence-gate-... 1/1 Running
   ```

2. Get the gate URL (OpenShift Route, edge TLS):

   ```bash
   GATE_URL="https://$(oc get route evidence-gate -n ${PROJECT} -o jsonpath='{.spec.host}')"
   echo "${GATE_URL}"
   ```

   If no Route was created, port-forward instead:

   ```bash
   oc port-forward svc/evidence-gate 8080:8080 -n ${PROJECT} &
   GATE_URL="http://localhost:8080"
   ```

3. Register a claim, submit evidence, and observe the discipline:

   ```bash
   curl -sf -H 'Content-Type: application/json' \
     -d '{"claim_id":"accuracy","threshold":90,"direction":"at_least","producer":"eval-v1"}' \
     "${GATE_URL}/api/v1/register" | jq .

   curl -sf -H 'Content-Type: application/json' \
     -d '{"claim_id":"accuracy","value":93,"producer":"eval-v1","source_hash":"run-42-abc12345"}' \
     "${GATE_URL}/api/v1/measurements" | jq .

   curl -sf "${GATE_URL}/api/v1/claims/accuracy" | jq .
   curl -sf "${GATE_URL}/api/v1/journal" | jq .
   ```

   Expected: `201` on register, `200 confirmed` on the passing measurement with `registered_threshold` echoed, claim state `CONFIRMED`, and a journal entry carrying the bar. See `docs/ARCHITECTURE.md` for the four rules (no preregistration → 404; re-register → 409; wrong producer → 403 quarantine; fail → sticky `FALSIFIED`).

### Delete

Remove the deployment and, optionally, its project:

```bash
oc delete -k deploy/ -n ${PROJECT}
oc delete project ${PROJECT}  # if you created it for this demo
```

No cluster-scoped resources remain (the manifests create none).

## Repository structure

```
.
├── contracts/
│   └── openapi/              # OpenAPI contract for the gate's public surface
├── deploy/                   # Kustomize manifests (ConfigMap, Deployment, Service)
│   ├── configmap.yaml        # Policy ConfigMap (preregistered claims)
│   ├── deployment.yaml       # Gate Deployment (non-root, readOnlyRootFilesystem)
│   ├── service.yaml          # ClusterIP Service
│   └── kustomization.yaml
├── docs/
│   ├── images/               # Architecture diagrams (keep < 200 KiB each)
│   │   └── architecture.svg  # Re-export via mermaid-cli when diagram changes
│   ├── ARCHITECTURE.md       # Gate internals (four rules, honesty notes)
│   ├── ATTRIBUTION.md        # Provenance of the discipline
│   └── evidence/             # Live-validation bundles
├── src/
│   ├── gate.py               # The gate — preregister, submit, quarantine, journal
│   ├── policy.yaml           # Claims preregistered at startup
│   └── requirements.txt
└── tests/                    # Five-stage validation matrix (CDD→publication, red/green)
```

## References

* [Red Hat OpenShift — Getting started](https://docs.redhat.com/en/documentation/openshift_container_platform/4.16/html/getting_started/index)
* [Praxis AI Gateway — Governed evidence patterns](https://github.com/jkershawrh/praxis-lab) — the evidence-gating discipline this quickstart operationalizes
* [earned-authority-kit](https://github.com/jkershawrh/earned-authority-kit) — evidence-admission pattern for the quarantine rule
* [agent-authority-quickstart](https://github.com/jkershawrh/agent-authority-quickstart) — pairs with this gate: feed `FALSIFIED` into a revocation, not a retry loop

## Technical details

The gate's behavior is the policy in `src/policy.yaml` plus four rules (tested):

* **Preregister** — no measurement is accepted against a claim that was not preregistered; unknown claims are rejected (404) and the journal records the rejection.
* **Immutable criteria** — re-registering a claim fails with 409; the original threshold, direction, and producer stand — no retrospective goalpost moves.
* **Sticky falsification** — a failing measurement marks the claim `FALSIFIED` and later passes are counted but never erase it; the re-roll is the failure mode this rule exists to prevent.
* **Producer-bound quarantine** — a submission from the wrong producer, or with a source hash shorter than 8 characters, is quarantined (403): visible in the claim's `quarantined` count and the journal, but never counted as confirmation or falsification.

Honesty rules (tested and part of the grade): the gate echoes `registered_threshold` on every evaluation so the caller can verify the preregistered bar was applied; the journal carries the bar on every decision; and the README states the unverified limit below.

Evidence-driven quality model: `tests/validation_matrix.yaml` → `tests/claim_registry.yaml` → unit/integration scenarios → `tests/benchmark_rubric.yaml`, exercised as red/green per `docs/ARCHITECTURE.md`.

## What this does not claim

The validation follows the same honesty rules the gate enforces. Each rule is tested and part of the factory's grade:

* The gate **does not** guarantee a measurement is real: a fabricated submission quoting the right producer and a long-enough hash passes. Source binding raises the cost of fabrication; defeating it needs cryptographic provenance (`are-immutable-ledger` territory) — a different component, deliberately not pretended here. See `tests/claim_registry.yaml` (`fabricated measurement` claim, `unverified`).
* Thresholds **do not** come from the gate: the gate enforces that the bar exists before the measurement and never moves; it cannot tell whether 90% is the *right* bar. That judgment is the human's, and preregistration is what makes it reviewable.
* The gate's own decision latency **does not** have a published baseline: `tests/benchmark_rubric.yaml` is empty until a target-environment baseline is recorded. No overhead claim is made without it.

See `tests/claim_registry.yaml` for the full honesty matrix.

## The contract

The gate's environment is the service's contract with its operator. Every expected key must be set either in the Deployment manifest or as an environment variable:

| Env var | Meaning |
|---|---|
| `EVIDENCE_LISTEN` | Listen address, default `0.0.0.0:8080` |
| `EVIDENCE_CONFIG` | Policy YAML with claims preregistered at startup |
| `EVIDENCE_JOURNAL` | Append the JSONL journal here (empty = in memory) |

Values are never baked into the image; see [Validating the deployment](#validating-the-deployment) for the ConfigMap wiring.

## Tags

* **Title:** Prove It Before You Claim It
* **Description:** Enforce preregistered evidence for every automated claim on Red Hat OpenShift — falsification sticks, re-rolls don't erase it
* **Industry:** Cross-industry
* **Product:** Red Hat OpenShift
* **Use case:** AI Governance — Evidence-Gated Decisions (Governed Evaluation)
* **Partner:** N/A

---

### Attribution & maintenance plan

* **Attribution:** This implementation adapts the preregistration-and-falsification discipline from the `praxis-lab` governed-evidence and governed-quant work and the `earned-authority-kit` evidence-admission pattern (see `docs/ATTRIBUTION.md`). The gate design and HTTP contract are original to this repo.
* **Maintenance plan:** Owned by the praxis-lab factory contributors under `jkershawrh/praxis-lab`'s maintainers. The image tag tracks the gate; policy compatibility is validated against the contract in `contracts/openapi/`. Issues and PRs welcome; releases follow `CHANGELOG.md` when present.

> **Status:** `work-in-progress` — not yet submitted to the AI Quickstart Catalog. See `docs/ATTRIBUTION.md` for contributor attributions; `docs/images/architecture.svg` is mermaid-rendered from `docs/ARCHITECTURE.md`.

Licensed under the [Apache License 2.0](LICENSE).
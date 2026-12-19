# Live evidence-discipline validation, 2026-12-19

The evidence gate was deployed into `qs-factory` on `rhgaudi3s2`
(`sha256:aada61d7…`) with two claims preregistered from its config at
startup, and the full discipline was exercised live over HTTP.

## The discipline, live

| Step | Result |
|---|---|
| startup preregistration | both config claims `PREREGISTERED` with their bars |
| measurement against an unregistered claim | `404 rejected` — no evidence path exists |
| re-register a claim with a looser bar | `409` — criteria are immutable |
| passing measurement | `confirmed`, with `registered_threshold: 90.0` echoed — the preregistered bar, not a retrofitted one |
| wrong producer | `403 quarantined` — counted as neither confirm nor falsify |
| **source hash shorter than 8 chars** | `403 quarantined` — the live harness itself was refused for an inadequate binding; the rule bites in practice |
| failing measurement (61 against ≥90) | `falsified` |
| later passes (93, 99) | counted (`confirmed: 2`) but **the state stays FALSIFIED** — the re-roll does not erase |
| journal | every decision present, each carrying the threshold that was applied |

## What this establishes

All four rules held against a live deployment: preregistration
enforcement, criteria immutability, sticky falsification, and
producer-bound quarantine (both the impostor-producer and
short-binding variants). The journal records the applied bar on every
evaluation.

## What this does not establish

- Fabrication resistance beyond source binding: still the stated,
  unverified limit — a fabricated measurement quoting the right producer
  and a long-enough hash passes; defeating that is
  `are-immutable-ledger` territory, stated in the README and registry.
- Overhead baseline: not measured.

# deploy/ — committed manifests from the live-validated deployment

These manifests are the sanitized form of the deployment that was live-validated
on the OpenShift lab cluster. They contain no image digests, no secret values,
and no hardcoded lab namespace.

## Prerequisites

- Build the image from this repo (`docker build -t evidence-gate .`) and push
  it to a registry your cluster can pull from.
- **Pin by digest for any real deployment** — the digest used in live validation
  is recorded in `docs/evidence/2026-12-19-live-discipline.md`
  (`sha256:aada61d7…`).

## Env / secret contract (from the main README)

| Env var | Meaning |
|---|---|
| `EVIDENCE_LISTEN` | listen address, default `0.0.0.0:8080` |
| `EVIDENCE_CONFIG` | policy YAML with claims preregistered at startup |
| `EVIDENCE_JOURNAL` | append the JSONL journal here (empty = in memory) |

## Apply

```sh
oc apply -k deploy/ -n <your-namespace>
# or, to have kustomize set the namespace:
# uncomment `namespace:` in kustomization.yaml, then:
# oc apply -k deploy/
```

## Live-validation evidence

See `docs/evidence/2026-12-19-live-discipline.md` for the full validation
record, including the image digest used.

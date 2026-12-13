# Foundry text-transform designer

Foundry currently supports one deterministic CPU preset. It generates a task
schema, response schema, reference implementation, behavioral tests, a saved
specification and documentation. It does not create a miner, service, wallet,
chain operation or a deployment. Supported configuration:

```json
{"version":1,"task":{"field":"text","max_length":256},"scoring":{"policy":"exact"}}
```

`field` is a lowercase identifier of up to 32 characters; `max_length` is an
integer from 1 to 4096. Scoring is `exact` or `casefold`. The implementation
uppercases text and rejects unexpected fields and oversized inputs. Unicode
uppercasing can expand text, so the output schema deliberately has no length
cap. This generated rule is an example, not a statement that a real commodity
can be evaluated with exact text equality.

The shared Python API provides a review-before-write flow:

```python
from pathlib import Path
from fettle.foundry import preview_foundry, apply_foundry

project = Path("my-project")
spec = {"version": 1, "task": {"field": "text", "max_length": 256},
        "scoring": {"policy": "exact"}}
plan = preview_foundry(project, spec)
# Inspect plan['status'], plan['conflicts'], and each plan['changes'][i]['diff'].
result = apply_foundry(project, spec, plan["plan_digest"])
```

Preview performs no writes or project-code execution. The digest binds the
specification, current manifest, output digests and reviewable diffs. Apply
recomputes the plan and requires the matching digest. Existing files which are
not recorded as generated, modified generated files, foreign schema references,
and unsafe paths block generation. A generated lock stores per-file digests;
custom files elsewhere are left intact. Existing generated files may be
regenerated only if they still match their previous recorded digests.

Writes use the shared per-file compare-and-swap implementation. This makes each
file replacement atomic and prevents overwriting a concurrent edit. A multi-file
apply is not an atomic transaction: if a later write fails, the exception lists
already written paths and the ownership lock is written last. Inspect the project
before retrying; an incomplete generation may need manual reconciliation. The lock
is a local ownership record rather than a cryptographic signature.

Generated tests can be run with `fettle test --project my-project --allow-project-code`
after review. There is no UI wiring yet; CLI and Studio
integration, more typed presets, custom extensions, graph invalidation and the
full Foundry acceptance requirement remain open.

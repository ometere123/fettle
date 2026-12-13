# Declared project graph and evidence staleness

A project may describe known dependencies in `fettle.graph.json`. Edges point from a changed input to a dependent. They are user declarations, not inferred imports or independent proof of dependency coverage. File-backed nodes use safe paths relative to the project; check nodes name check IDs from an evidence bundle. All required bundle checks must have a graph node.

```json
{
  "version": 1,
  "nodes": [
    {"id":"task_schema","kind":"schema","label":"Task schema","path":"schemas/task.json","check_id":null},
    {"id":"task_test","kind":"test","label":"Task test","path":"tests/test_task.py","check_id":null},
    {"id":"unit_check","kind":"check","label":"Unit tests","path":null,"check_id":"unit"},
    {"id":"release","kind":"release","label":"Release","path":null,"check_id":null}
  ],
  "edges": [
    {"source":"task_schema","target":"task_test"},
    {"source":"task_test","target":"unit_check"},
    {"source":"unit_check","target":"release"}
  ]
}
```

An evidence bundle manifest must contain `project_id`, `project_manifest_digest` (the SHA-256 digest of the exact `fettle.project.json` bytes) and `network` (the manifest's network object). Use `fettle file read fettle.project.json --project PROJECT --json` to obtain the digest. The bundle must pass its checksum and evidence reference checks, and its required checks must be represented by check nodes.

```sh
fettle graph inspect --project PROJECT --json
fettle graph capture --project PROJECT --bundle BUNDLE --json > snapshot.json
fettle graph assess --project PROJECT --bundle BUNDLE --snapshot snapshot.json --json
```

Capture does not run checks. Assessment re-verifies the bundle and compares project files with the snapshot, follows declared dependencies, and reports affected required checks. A changed input with no declared path to a required check is stale pending dependency review. A missing or unsafe file, changed manifest/network, or invalid evidence fails closed. Historical bundles remain untouched. Exit code 1 means stale, and 2 means blocked or invalid input.

This is an evidence freshness check, not a release passport or source provenance verification. Snapshot hashes detect accidental edits but are not signatures; an attacker who controls a snapshot can recompute them. Project file coverage and dependency edges are declared by the user, and chain receipts and source revisions are not independently validated by this workflow. `release_qualified` therefore remains false.

# Local test experiments

This first Time Machine slice captures and executes a real project Python
`unittest` run inside the existing networkless bubblewrap sandbox. It retains a
filtered project snapshot and an evidence bundle containing the snapshot index,
network identity, runtime identity, timeout, test status, exit code, duration and
output digest. Output is not stored. Explicit consent to execute project code is
required for capture, reproduction and counterfactual execution.

```python
from pathlib import Path
from fettle.experiments.local import capture, replay, replay_inputs, reproduce, counterfactual
from fettle.workspace import read_project_file

project = Path("../my-subnet")
baseline = capture(project, Path("../experiment-baseline"),
                   allow_project_code=True, timeout_seconds=120)
recorded = replay(Path("../experiment-baseline"))
input_replay = replay_inputs(Path("../experiment-baseline"), Path("../experiment-replay"),
                            allow_project_code=True, timeout_seconds=120)
rerun = reproduce(Path("../experiment-baseline"), Path("../experiment-rerun"),
                  allow_project_code=True, timeout_seconds=120)
original, digest = read_project_file(Path("../experiment-baseline/project"), "tests/test_example.py")
# Review an intentional replacement before running it. Exactly one file changes.
candidate = counterfactual(Path("../experiment-baseline"), Path("../experiment-candidate"),
                           path="tests/test_example.py", content=original + b"\n# reviewed change\n",
                           expected_digest=digest, allow_project_code=True, timeout_seconds=120)
```

Destinations must be new directories outside the source snapshot, with existing
parents. Existing files are never overwritten. Interrupted or blocked operations
can leave a partially created destination; inspect it and choose a new destination
for a later attempt. Captured and candidate source remains separate from the
original project.

`replay` verifies the bundle and snapshot then returns the *recorded result*;
it does not rerun inputs, query a chain or contact a service. `replay_inputs`
executes the captured project and test inputs again in a fresh sandbox, records a
new evidence bundle, and reports whether runtime and timeout match. It does not
replay chain state. `reproduce` executes
the captured source again on the current machine only when the recorded Python,
platform, executable and timeout match. It does not recreate the OS, restore a
container or lock installed dependencies. It compares actual exit/status and output
digests; output may differ due to timing or other nondeterminism. This is an author
rerun, not independent verification. Counterfactual execution accepts exactly one
existing file replacement bound to its captured digest. It blocks changes to the
manifest and rejects runtime or timeout differences. A single measured duration is
not a benchmark or a claim about performance.

The snapshot uses the existing project file filtering: known wallet, secret,
environment, runtime, dependency and VCS paths are omitted. This is not a secret
content scanner. Source and checksums are readable, so review a capture before
sharing. The evidence bundle verifies checksums but has no signature or independent
attestation. Its check is not a required release check and the bundle explicitly
does not establish release qualification. Recorded network identity is context only; no local or public chain
operation is executed or reproduced by this slice. Chain state, dependency
reconstruction, repeated samples, recorded HTTP/chain input replay, and execution through
the persistent runner or Studio remain to be implemented.

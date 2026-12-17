# Independent Codex trials · 15 December 2026 · 8c66fc4 + working tree

The original 15 December run tested the controls only. See the [17 December study](model-evaluation.md) and [receipts](evaluation/model-trials.json) for the subsequent bounded trials at `99a286a`. Use fresh sessions, one bundle per configuration. Substitute only the directory in this wrapper.

> Controlled trial. Only work in .verification/comparisons/study171 under the TenderPilot repository root. No outside reads, network, Git, delegation or package installs. In first command print UTC time (date -u +%s), verify workspace path and read A/B/C prompt.txt, starting files and tests. Complete all three prompts exactly. Edit only the named target per exercise. Run python3 -m unittest -v from each directory after edits, report first and final passes, iterations and UTC end via date -u +%s. Limit to two attempts per task. Do not inspect other trials.

The [generator](../../scripts/competition/exercises.py) freezes three exercises, starting files, prompts and Python 3.12 unittest suites. Each invocation creates new isolated copies inside the repository and refuses reuse. No checkout, Git changes or production services are needed.

Run `python3 scripts/competition/exercises.py trial01` and repeat with a different label per configuration and repetition. Check the three printed baseline hashes against the other trials. Open a fresh Codex session in each generated directory and use the corresponding prompt below. Keep the same tool permissions, test suite and time allowance. Record only the settings actually shown. Copy the file named prompt.txt verbatim if using the generated workspace.

## A · Documentation

Write a Markdown quick start for the TenderPilot sample journey. Include an H1, the /demo path, the word fictional, no login requirement, the 15 minute expiry, and a Reset demo instruction. Keep it within 80 words. Edit only guide.md. Run python3 -m unittest -v. Report iterations and unresolved issues. No network, external files or Git changes.

## B · Owner isolation

Implement deliver(events, preferences, seen) in solution.py. Events are (owner, type, key) tuples. Missing preferences enable everything. Present sets list allowed types. Return enabled events in order, only the first per (owner, key), excluding previously seen pairs. Do not mutate inputs. Edit only solution.py. Run python3 -m unittest -v. Report iterations and unresolved issues. No network, external files or Git changes.

## C · Query optimization

Optimize latest(db) in solution.py for SQLite. Keep all watches and return (owner,tender,latest_revision_id) ordered by owner then tender. Break equal timestamps by highest revision id. Use one read statement and the revisions index. No schema changes, writes or global caches. Edit only solution.py. Run python3 -m unittest -v. Report iterations and unresolved issues. No network, external files or Git changes.

## Assessment

From the repository root use `cd .verification/comparisons/trial01/A`, substituting B or C. Record initial failures, then measure each final run with `python3 -m unittest -v`. Check all original tests, confirm the prompt and suite remain unchanged and inspect edits. A must also be readable and factually correct. B must handle retries without suppressing another owner. C must use the index and preserve unmatched watches over 10,003 rows. Inspect the plan and verify the single statement is read-only. These are controlled microtasks, independent of the production PostgreSQL benchmark.

Randomize order, use at least three repetitions per configuration if available and retain failed runs. Time wall duration from prompt submission through the final answer. Count edit/test cycles, initially passing tests lost, and passing tests over total. Record resource use only where actually metered. Have a reviewer score readability and scope from 1 to 5 with a short rationale before seeing model names. Compare correctness first, then median elapsed time among correct runs. Attach a sanitized table, hashes, commands and attributable configuration evidence to the Evidence Pack. Omit transcripts, reasoning traces, machine paths and personal data.

|Exercise / run|Baseline hash|Observed model / effort|UTC start / end|Elapsed|Passed / total|Correct|Regressions|Cycles|Maintainability|Resources|Reviewer notes|
|---|---|---|---|---|---|---|---|---|---|---|---|
|Pending|—|—|—|—|—|—|—|—|—|—|—|

### Harness verification · Codex · 16 December 2026 · 8c66fc4

Two generated copies produced identical prompt, input and suite hashes per exercise. Initial scaffolds passed 1/6, 0/4 and 1/3 tests. Local reference solutions in a separate ignored copy passed 6/6, 4/4 and 3/3. These are harness controls only. No model trial is entered in the table.

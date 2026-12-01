# Integration testing and the failure recovery loop

## Running it

1. Make sure all code is committed (the code line in `hr status` says clean).
2. `hr verify --level all` runs every approved required test (task and integration) on **the same commit**.
   Tests marked `parallel_safe` run concurrently (up to `verification.max_parallel_tests`, or `--parallel N`).
   Tests sharing a resource, and exclusive tests, run alone. If the code changes mid-run, the result is `error`.
   Results recorded in task worktrees are for other code versions and never count here.
   At L2 and L3 a script test of new behaviour first runs against the commit the feature started from
   (`[BASE]` in the output) and only then on the current code. Its pass is accepted only after a failing
   run. Output says `[PASS, NOT ACCEPTED]` when it is not. See
   [Before the change](#fail-first-and-test-files).
3. Agent tests (`[AGENT]` in the output): for each, `hr test-brief TEST-020 --json`, spawn `hr-tester` with
   the `prompt` verbatim and the `agent` fields as the Agent tool's `model` and `effort`, then
   `hr record-agent TEST-020`. The runtime rejects a report that lacks a result or an evidence file for any
   step. Never perform an agent test yourself in the conversation that wrote the code, and never edit the
   report. Without sub-agents, run the steps yourself in a fresh pass, with the same evidence rules.
   The tester's `findings` (defects it noticed outside the steps) are recorded as `FND-NNN` with
   `source: tester`, the test and the run that found them. They appear in `verification.md` under the test
   and in the findings table. Each one needs a disposition before final approval, see
   [Tester findings](#tester-findings).
   A finding is checked before it is recorded (the triage gate). It is an object: `what`, `observed` (the
   output or text the tester saw) and `evidence` (a non-empty file under the test's evidence directory, the
   rule that applies to steps). The runtime refuses the whole report, records nothing and prints the
   reasons if a finding lacks one of them, is a bare sentence, or says what could happen instead of what
   was seen ("might", "could theoretically", "possibly", "I think", and the Korean "것 같다", "수도 있다",
   "아마", "이론적으로"; words inside quotation marks or backticks are not checked). Give the reasons to
   the tester and have it drop the weak leads or add the evidence. Never write the evidence or the report
   yourself. There is no "needs investigation" state: a finding is recorded and blocks final approval, or
   it is rejected. `hr metrics` shows the share rejected per tester and per code reviewer as a noise
   measure.
4. Human tests (`[HUMAN]`) come last, only when every script and agent test passes on the current code;
   the runtime refuses an earlier pass. Show the steps and their pass criteria from `verification.md`, and
   ask the human to report the result in chat. Record their reply:
   `hr record-manual TEST-013 passed --quote "<their words>" [--evidence <link>]`
5. **Search again for other users**, now from the code that was written. Read the diff, take the names it
   really touches (they often differ from the ones you planned with), and search for other places that use
   the same thing. Record it on the final commit: `hr impact --recheck --searched <names>`. At L2 and L3 the
   runtime refuses `awaiting_final_approval` without a record for the current code, and a later commit makes
   the record stale. If the search finds a place that is not in the impact table, add it to
   `requirements.json` with a task or a test. That is a plan change, so the design approval is invalidated
   and the human sees the new row before it is approved again. Do not record a search that found something
   as if it had found nothing.
6. **Have the written code reviewed**, at L2 and L3, by an agent that did not write it. The tests show
   that the code works. They do not show that anyone asked for it. `hr review-brief --json`, spawn
   `hr-code-reviewer` with the `prompt` verbatim and the `agent` fields as the Agent tool's `model` and
   `effort`, then `hr record-review`. Add nothing to the prompt: no summary of the work, no explanation of a
   choice. The reviewer gets the requirements, the approved design and the diff, and judges the code by the
   request. It reports three kinds of finding, each with a file and lines: a change that no requirement,
   task or recorded failure explains, code that repeats something the repository has, and code that nothing
   uses. At L3 (and at L2 when `code_review.extra_kind_modes` includes it) it reports three more, the
   shortcuts an agent takes to make the tests pass: `silent_fallback` (a handler that catches a broad error
   and carries on with a default or empty value, with no log, no re-raise and no message; retry loops that
   raise after the last attempt and cleanup in `finally` or `__exit__` are not this), `weakened_assertion`
   (a changed test, helper, fixture or mock that checks less than the starting commit did, whether or not
   `test_files` lists it) and `invariant_risk` (a change that bypasses or contradicts an invariant,
   constraint or forbidden item of `requirements.json`, or an invariant of the intent memory; the work order
   lists them). The runtime refuses a report that does not list every changed file as read, and a finding that
   points outside the changed files. It also refuses the whole report, with the reasons, for a finding
   that says what could happen instead of what the reviewer read ("might", "appears unused", and the Korean
   "것 같다", "수도 있다"), for an `unused` finding without `searched` (`{"symbol": ..., "scope": ...}`), and
   for a finding of the new kinds without its field: `fallback` (`catches`, `continues_with`), `weakened`
   (`before`, `after`) or `invariant` (an id the work order lists).
   Pass the reasons to the reviewer and have it drop the lead or back it. Never write or edit the report
   yourself. Without sub-agents, do the
   review in a fresh pass from the same work order.
   Each finding (`FND-NNN`) needs one of two outcomes before final approval:
   - **Remove the code.** That is a change like any other: commit it, and the results that cover it become
     `stale` and run again. Then run the review again. A review counts only for the commit it read, and the
     next one closes the findings whose code is gone.
   - **The human keeps it.** Show the finding and ask. This is the way out of a `silent_fallback` that is
     meant (a best-effort cache read, say): the human accepts it with a reason, and it is not reported again
     while its file is unchanged. Record the answer:
     `hr finding accept FND-002 --reason "<why it stays>" --quote "<their words>"`. You cannot accept a
     finding yourself, and you do not argue a finding away in the documents.
   Run the review last, after the tests pass and the second search is recorded, because every later commit
   makes it stale. At L2 and L3 the runtime refuses `awaiting_final_approval` without a review of the
   current code, and refuses the final approval while a finding has no outcome.
7. `hr render` refreshes the result tables in `verification.md` and `overview.md`, the impact table, and
   the findings in `verification.md`: code review findings and tester findings in one table.

## Fail first and test files

Two checks make a script test's pass worth something. Both apply at L2 and L3 to `command` tests, and
both are decided in the plan ([planning](planning.md#fail-first-and-test-files-fail_first-test_files)).

**The test failed before the change.** `hr verify` makes a temporary git worktree of
`state.git.base_sha`, copies in the files `test_files` names from the current tree, runs the command there
and removes the worktree. Your working tree is not touched. The run is stored in `test-results.json` under
`base_runs` with the commit, the hashes of the test files and a log. A pass counts only when a base run for
the same command and files failed, at a different code state. A base run happens again when the test files
changed since the last one (`--rerun-base` forces it).

- It failed with an assertion, or an error such as a missing module: go on. The two are shown apart.
- It hit an **environment error** (`[BASE-ENV]`): the command was not found (exit 127 on POSIX, 9009 on
  Windows), the shell or interpreter could not start, or the worktree setup failed. That says nothing about the
  test, so it is never accepted as the failing run, and the test is not locked. The log names the cause. A fresh
  worktree has no `.venv`, `node_modules` or `build/`: the owner lists them in `worktree.shared_paths` and, if
  they must be built, sets `worktree.setup_command` in `config.yaml` ([config](config.md)). The next `hr verify`
  runs the base again by itself. Do not rewrite the test to get around it.
- It **passed**: the output prints `[BASE-PASS]` and the pass is not accepted. Do not fix it yourself. Show
  the human the test and the log, and ask which it is. A regression test: re-type it in `test-plan.json`.
  That is a plan change, so the design approval is invalidated and the human sees the change. The test
  does not test the change: fix the test, commit, run `hr verify` again. Record what they decided:
  `hr base-pass TEST-004 regression|fix-test --quote "<their words>"`. The record does not make the test
  count. Only a failing base run does.
- It could not run (`[BASE] ... not run before the change`): no starting commit is recorded, or git could
  not check it out. The test stays unaccepted.

**The test files were not weakened.** The first failing base run locks the test: the runtime keeps the hash
and a copy of each file `test_files` names. A test that need not fail first (regression, static, or
`fail_first: false`) is locked at its first clean pass. A later edit to a locked file, or a new file under
a named path, does not invalidate the design approval, so an unattended agent can fix its tests and go on.
The result goes stale as for any code change, and the test is listed at final approval under "Tests
changed after they were locked", in `verification.md` and `overview.md`, with the diff of each file since
the lock. Final approval is refused until each one has an outcome:

- the file is put back to the locked content, and the change disappears;
- the human accepts the change: `hr test-change accept TEST-004 --quote "<their words>"`. The test is
  locked again at the new content. The hook denies the command without a quote.

Show the human the diff, and say what changed and why. Do not describe a weaker assertion as a cleanup.

What this does not cover: only the files `test_files` names are bound. A helper, fixture, `conftest.py`,
test data or a mocked module that the test imports can change without a trace, and a test run by an agent
or a human has no file to bind. Name the helper files that hold assertions. The locked copy proves a file is
unchanged, not that the test is good.

A test written by the oracle author (`authored_by: oracle`) is locked when it is submitted, before the design is
approved and before any code exists. The rules above then apply from the start: the first run of the test against the
starting commit is the failing run, and a later change to its files is listed at final approval. Treat a request to
change one of these files as the human's decision, not yours.

## Environments

The owner can list the environments in `.human-rights/config.yaml`, strongest first:

```
verification:
  environments: [hardware, staging, sim]
```

With a list, every test in `test-plan.json` names the one it is meant for in `environment`, and plan-check
refuses a name that is not on the list. Say where a run happened, and say it truthfully: `hr verify --env sim`,
`hr record-manual ... --env hardware`, and `"environment": "sim"` in the tester's `report.json`. Without `--env`
the runtime refuses to record a run of a test that names an environment.

When the two differ the result is `passed_in_substitute`, shown with both environments in the results table and
in the `hr:substitutes` block. It is not `passed`, and nothing is hidden by the table:

- At L0 and L1 it counts as verified.
- At L2 and L3 it counts for task and state gates, and final approval is refused until the human accepts each
  one in chat (`hr substitute accept TEST-004 --quote "<their words>"`, denied by the hook without a quote), or
  the test runs again in its planned environment. The acceptance covers that run only. The final approval
  record keeps the list of substitute passes.

Show the human what was not checked in the planned environment, and what could differ there. Do not describe a
simulator pass as a hardware pass. Without a list, `environment` stays a free-text note and nothing changes.

## Behaviour before and after

A green test says assertions passed. It does not show what changed in how the system behaves and what stayed
the same. A `command` test can set `"compare_base": true` in `test-plan.json` to show that:

- `hr verify` runs it at `state.git.base_sha`, in the temporary worktree and with the test files of the current
  tree, and again on the current code. A fail-first test already has that base run, so the same run is used
  and the test is not run at the base twice. A compared test that need not fail first gets one base run too,
  recorded in `base_runs`. It is not locked by it.
- The output (standard output and error together) and the exit code of both runs are compared. The runtime
  keeps the normalized outputs as `evidence/<TEST-ID>/before.txt` and `after.txt`, and the result on the run
  as `compare`.
- Before comparing, the parts that differ from run to run are replaced: ISO-8601 timestamps and common
  date-times (`<TIME>`), UUIDs (`<UUID>`), durations such as `0.123s` (`<DURATION>`), localhost ports
  (`localhost:<PORT>`), memory addresses such as `0x7f3a9c1d2b40` (`<ADDR>`), and the directory the test ran in
  (`<ROOT>`). The owner can add regexes in `verification.compare_normalize` (`<CUSTOM-n>`). The `hr:behaviour`
  block lists every normalizer in force and, per test, how many parts each replaced, so the human can see what
  was masked.
- The block "Changed behaviour / Preserved behaviour" in `overview.md` and `verification.md`, and a section of
  the review page at final approval, list the tests whose output or exit code changed, with a diff of the
  normalized output, and the tests whose behaviour is identical. A test that could not be compared (no run
  yet, not run again since the code changed, the starting commit could not be checked out) is listed apart.
- A test may say what it expects: `"compare_expect": "same"` or `"changed"`. A `regression` test expects
  `same`. A delta the other way is marked **unexpected**, in the block, on the review page, and in the
  `hr verify` output. The mark asks the human to look. It does not block anything.

Only command tests are compared. Agent steps and screenshots are not, and plan-check refuses `compare_base` on
them. The comparison is as good as the command's output: a test that prints nothing shows nothing, so choose
a command whose output is the behaviour (an API or CLI response, a printed report).

## Secrets in committed evidence

A failing command, a log or a tester's report can contain an API key, a Bearer token, a cookie or a database
password, and `test-results.json`, `findings.json`, `events.jsonl` and `evidence/` are committed. The runtime
redacts before it writes, and you do not need to do anything for it to apply:

- Command output (the log under `.internal/logs/`, `output_tail`, base runs), the tester's and the reviewer's
  reports (`observed`, `findings`, `what`), a manual note, the text evidence files a step names, and the text of
  every event. A match becomes `[REDACTED:<kind>]`. Kinds: `private_key`, `url_credentials`, `bearer_token`,
  `basic_auth`, `auth_header`, `cookie`, `aws_access_key`, `github_token`, `api_key`, `jwt`, `secret` (a value
  after `PASSWORD=`, `TOKEN:`, `API_KEY=` and similar names), `custom`.
- The set is conservative. A long hex string (a commit SHA, a content hash) is never redacted, and neither is a
  value that is a placeholder, a reference or too short (`token_type: bearer`, `password = os.environ[...]`).
- A run records how many it removed in `redactions` (`{count, kinds}`), and `hr verify` prints it. No key means
  none were found. The event of that run carries the count.
- A hash stored for a log or an evidence file is taken over the redacted bytes, so it matches the file on disk. A
  text evidence file is rewritten in place.
- Binary evidence (a screenshot, a recording) is not inspected. `hr record-agent` lists those files in
  `unscanned_evidence` and prints a reminder: look at them before you commit. Do not capture a screen that shows
  a secret.
- The locked copies of test files are not redacted: a lock must equal the real file.
- Redaction is a safety net, not a guarantee. A secret in a shape no pattern knows passes through. The owner adds
  patterns in `config.yaml`, as single-quoted regexes. A group named `secret` limits the replacement to that group:

```
verification:
  redact_patterns: ['ACME-[0-9]{4}', 'session=(?P<secret>[a-z0-9]+)']
```

An invalid pattern stops `hr verify` and the record commands before anything is written.

## Tester findings

A finding of `hr-tester` is a defect outside the planned steps. It does not change the step's status, so a
test can pass with findings. Final approval is refused while any finding of any source has no
disposition. There are three:

| Disposition | Who sets it | How |
|---|---|---|
| **fixed** | the agent, and the runtime checks it | `hr finding fix FND-003 --commit <sha>` |
| **accepted as a risk** | the human | `hr finding accept FND-003 --reason "<why>" --quote "<their words>"` |
| **not a defect** | the human | `hr finding dismiss FND-003 --reason "<why>" --quote "<their words>"` |

The two human decisions are guarded like an approval: the hook denies them without a quote, the runtime
checks the quote against the human's latest message, and a process with no terminal and no quote is refused.
Show the human the finding and the evidence. Do not argue a finding away in the documents.

`fix` is accepted only when all of these hold, and the runtime checks each one:

1. The commit exists and is a descendant of the commit the run that found the finding tested, so it is
   later code. It is also in the history of the current commit.
2. A later run of **the same test** was recorded on clean code at or after that commit, and its report
   re-checked this finding. `hr test-brief TEST-020` lists every open finding of the test, and the tester
   adds `"rechecked": [{"finding": "FND-003", "present": false, "observed": "...", "evidence": "..."}]` to
   its report. `hr record-agent` stores that on the run and refuses a finding that is not open for this test,
   a missing `present`, or a "gone" without an evidence file.
3. That run passed (`agent_passed`) and reported the finding as gone (`present: false`).

A re-run that passes its steps proves nothing about a defect outside the steps, which is why the tester
looks at the finding again. The agent cannot mark its own work fixed with a commit alone. If the tester sees
the defect again, the finding stays open. If a later run reports the same text again after a fix, it is a
new finding.

A re-run that reports text identical to a finding that is still open, accepted or not a defect adds no row.
The output names the existing finding.

## Handling failures

The runtime creates a `FAIL-NNN` record for each failure, holding the test, requirements, suspect tasks,
observed and expected results, evidence, and retry count. You investigate the root cause and classify it:

```bash
.human-rights/hr failures --classify FAIL-002 --cause-type interface \
  --cause "reconnect replaces the session object, so the router keeps a stale reference" \
  --suspect TASK-003 --fix-task TASK-003 --retest TEST-011,TEST-010
```

| `cause-type` | Meaning | Next |
|---|---|---|
| `implementation` | defect in one task | `rework_required`, then `executing`; fix that task |
| `interface` | interface/integration defect | fix the related tasks and contracts. If the plan files change, design approval is invalidated: re-approve |
| `design` | requirements/design defect | `clarifying`: ask, redesign, re-approve |
| `test_env` | test or environment defect | repair the test or environment and record evidence, kept separate from product defects. Changing a test definition needs re-approval |

- Right after a fix, run the affected tests (`--retest`) first.
- **Before completion, every required test must be valid for the final commit.** After a code change the
  runtime keeps a passing result only if the test declares `covers` and no changed file falls under it;
  everything else becomes `stale` and has to run again. `hr status` shows what is stale. Don't re-run what
  the runtime still shows as passing, and never edit `covers` to avoid a re-run: that is a plan change.
- When the same failure hits the consecutive limit (default 3), the feature becomes `blocked` (escalation).
  Give the human the evidence and the options (keep trying / redesign / cut scope / abort) and wait. Only a
  human can release it. When they decide in chat, record it: `hr unblock --quote "<their words>" --note "<decision>"`.
- If new defects keep appearing, the design scope widens, or the approval criteria would have to change,
  stop auto-fixing and re-plan.

## Definition of Done

- [ ] Every must requirement maps to a verification item (`plan-check` coverage)
- [ ] Every required task passed its own verification (`verified` + evidence)
- [ ] Integration, regression, and required safety tests pass **for the current commit** (run on it, or
      carried over because nothing they cover changed)
- [ ] Every script test of new behaviour failed before the change, and every change to a locked test file
      was accepted by the human or put back (L2/L3)
- [ ] Every agent test has per-step evidence, and every human test was recorded after the machine tests
- [ ] The last verification and the approved code version match (the runtime compares code tree fingerprints)
- [ ] At L2 and L3, the written code was reviewed on the current commit, and every finding was removed or
      kept by the human with a reason
- [ ] No unresolved critical defects; remaining issues are disclosed with agreed handling (`--risks`)
- [ ] Required human approvals are done and GitHub protection rules are satisfied (`hr merge-check`)
- [ ] The human-facing final report (`overview.md`) exists and `hr doc-check` passes

When all hold: `hr transition awaiting_final_approval` (with a final gate) or `ready_to_merge`.

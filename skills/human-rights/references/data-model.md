# Data model: the files you write and the files the runtime writes

Location: `<feature or group directory>/.internal/`. A feature on its own is at
`.human-rights/features/<FEAT-id>/`, a group at `.human-rights/groups/<GRP-id>/`, and a group's features
inside it at `groups/<GRP-id>/features/<FEAT-id>/` (see [Groups](#groups)). Take the path from what `hr`
prints, not from a pattern. Schemas: the plugin's `schemas/*.schema.json`.
`hr check` validates them when `pip install jsonschema` is available.
The machine-readable JSON drives execution. The human-facing Markdown is a rendering of it. Don't hand-copy
the same fact into several places.

| File | Writer | Content |
|---|---|---|
| `requirements.json` | agent | revision, scope, requirements (+acceptance), decisions, open_questions, assumptions, impact (L2/L3: other places that use what changes), constraints / invariants / forbidden (CON / INV / FOR items with `tests`; optional at L2, required at L3 or `*_none_reason`), `prototype_ref` (the hash of the UI prototype the human chose, and the same field on each bound taken from it) |
| `task-graph.json` | agent (`status` / `verified_evidence` via `hr task`) | tasks |
| `test-plan.json` | agent (in L0/L1, `hr verify --adhoc` may add tests) | tests |
| `state.json` | **runtime only** | state, mode, gates, approvals, git/GitHub links, and `hotfix` (null, or the reason in the human's words, who and how, the deferred gates, `review_hours`, `review_started_at`, `due_at`, `reviewed_at`) |
| `test-results.json` | **runtime only** | `runs`: result, commit_sha, code_tree, dirty, log hash. `base_runs`: the runs of fail-first tests against `state.git.base_sha` (status, `before` as `failure`, `error`, `exit` or `environment` (with `env_cause`: `command_not_found`, `setup_failed` or `spawn_failed`; never accepted as the failing run), `worktree_env` (what `worktree.shared_paths` and `worktree.setup_command` did), exit code, base commit and tree, test file hashes, log). `locks`: per test, the hashes of its `test_files` at the lock, how it was locked (`failed_before`, `first_pass`, or `oracle` for a test the oracle author submitted), and the changes the human accepted. `base_decisions`: what the human decided for a test that passed before the change. A run also keeps `environment` (where it ran) and, while the owner's list is set, `environments` and `target_environment`. `substitute_acceptances`: the human's acceptance of a substitute pass, per run |
| `failures.json` | **runtime only** (classify with `hr failures --classify`) | FAIL-NNN records |
| `choices.json` | **runtime only** (`hr choice`) | the technical choices behind the feature (CH-NNN), each with `stage` (`plan` or `code`), `task` (or null), `topic`, `priority` (required at the plan stage), `chose`, `over` (`option`, `why_not`), `why`, `basis` (`requirement`, `existing_pattern`, `measured`, `reasoned`, `default`), `gives_up`, optional `revisit_if`, `where` (code references), the commit at the time, and `at`; or `none` with the reason there was nothing to choose. The plan entries' hash is part of the plan half of the design approval |
| `findings.json` | **runtime only** (`hr record-review`, `hr record-agent`, `hr finding accept\|dismiss\|fix`) | reviews of the written code (REV-NNN, bound to a commit and code tree) and all findings of the feature (FND-NNN). A `code-review` finding has kind, file and lines, and for `unused` the `searched` symbol and scope, for `silent_fallback` the `fallback` (`catches`, `continues_with`), for `weakened_assertion` the `weakened` (`before`, `after`) and for `invariant_risk` the `invariant` id (`INV-001`, or `intent:INV-001` for the intent memory). A `tester` finding has the test, the run and the commit that found it, what the tester `observed` and the `evidence` file with its hash. A finding that fails the triage gate is never written here: `finding_rejected` events in `events.jsonl` count it for `hr metrics`. Each has a `disposition`: `removed`, `reported_again`, `accepted`, `fixed` (with the commit and the re-run) or `not_defect` |
| `oracle.json` | **runtime only** (`hr oracle-submit`) | what `hr-oracle-author` submitted: when, the digest of the requirements it read, per test the id and a pin of the fields that decide what it proves, and the requirements it skipped with reasons. Plan-check compares the plan against it |
| `prototypes.json` | **runtime only** (`hr clarify --ui`, `hr review-submit`) | the prototype-first step of a UI change: `options` (id, title, one-line summary, file, sha256 of the file), `chosen` (the option, its hash, who chose it and via what, the first line of the block they pasted, their notes), `rounds` (earlier sets, and choices that were replaced), `skipped`. The HTML files are in `prototypes/` beside it (git-ignored), so a fresh checkout has the record and not the files |
| `events.jsonl` | **runtime only** | hash-chained event log (tamper evidence) |
| `logs/` | runtime (git-ignored) | raw test output, and `logs/locks/<sha256>`: the content of each locked test file, for the diff at final approval |
| `../evidence/<TEST-id>/` | `hr-tester` (git-ignored; hashes are kept in `test-results.json`) | per-step evidence and `report.json` of agent tests |
| `../evidence/code-review/` | `hr-code-reviewer` (git-ignored) | `report.json` of the latest review of the written code |

The design approval is bound to the hashes of `requirements.json`, `test-plan.json`, the plan fields of
`task-graph.json` (runtime fields such as status are excluded), and `design.md`. If any of them changes,
the approval is invalidated and the state goes back to `planning`.

Final approval and test results are bound to the **code tree fingerprint**: the HEAD tree hash with
`.human-rights/` excluded. So committing `.human-rights/` documents never breaks an approval, while a one-character
code change does.

## Groups

A group (a compound request) has `kind: "group"` in `state.json` and two files you write:

- `.internal/split.json`: `children` (each `key`, `title`, `outcome`, `verify_alone`, optional `depends_on`,
  `expected_mode`, `sources`, `code_status`), `shared_decisions`, `excluded`, and optional `source`
  (`kind: request|document`, `path`, `unread`). Schema: `schemas/split.schema.json`. Example and rules:
  [splitting](splitting.md).
- `.internal/test-plan.json`: the checks of the features working together. Same shape as a feature's test
  plan, plus `children` on each test (the feature keys it exercises).

The runtime writes the rest: `children` (key to feature id), `approvals.split`, and on each created feature
`parent` and `group_key`. A feature records its size decision in `size`.

Where a group lives, and what it is called:

```text
.human-rights/
├── features/FEAT-012-fix-typo/          a feature on its own
└── groups/GRP-001-login/                a group: overview.md, split.json, the group checks
    ├── features/FEAT-002-signup/        its features, each with the usual files
    ├── features/FEAT-003-login/
    └── groups/GRP-004-reset/            a feature of the group that was split again
        └── features/FEAT-005-reset-by-email/
```

- `hr transition splitting` renames the feature from `FEAT-NNN-slug` to `GRP-NNN-slug` and moves its
  directory under `groups/`. Going back from `splitting` to `clarifying` or `investigating` reverses both.
  The number is kept, and numbers are never shared between a `FEAT-` and a `GRP-`, so `-f FEAT-001` still
  finds `GRP-001-login`.
- Events written before the rename keep the old id. A `renamed` event records the change, and a `moved`
  event records a directory move without a rename.
- A workspace created before this layout keeps working. `hr list` says so, and `hr migrate` moves it
  (`--dry-run` shows the moves first).

## Minimal examples

`requirements.json`

```json
{"revision": 1,
 "scope": {"in": ["..."], "out": ["..."]},
 "requirements": [{"id": "REQ-001", "text": "...", "priority": "must", "source": "user",
                   "acceptance": [{"id": "AC-001", "text": "a verifiable sentence"}]}],
 "decisions": [{"id": "DEC-001", "question": "...", "answer": "...", "decided_by": "user", "safety": true}],
 "open_questions": [{"id": "Q-001", "text": "...", "blocking": true, "safety": false, "status": "open"}],
 "assumptions": [{"id": "ASM-001", "text": "...", "risk": "low"}]}
```

`task-graph.json`

```json
{"tasks": [{"id": "TASK-001", "title": "...", "purpose": "...", "status": "planned",
            "depends_on": [], "requirement_ids": ["REQ-001"],
            "scope": {"modules": ["..."], "paths": ["src/..."]},
            "contracts": {"provides": ["VehicleRegistry"], "consumes": []},
            "acceptance_criteria": [{"id": "AC-T1-1", "text": "..."}],
            "verification": ["TEST-001"], "risk": "medium", "human_review": "optional"}]}
```

`test-plan.json`

```json
{"regression": {"scope": "targeted", "rationale": "only src/x changes; its callers are covered by TEST-012"},
 "tests": [{"id": "TEST-001", "title": "...", "type": "unit", "level": "task",
            "task_ids": ["TASK-001"], "requirement_ids": ["REQ-001"],
            "command": "pytest tests/unit/test_x.py", "test_files": ["tests/unit/test_x.py"],
            "environment": "local",
            "pass_criteria": "the 6 boundary cases in test_x.py pass", "covers": ["src/x"], "required": true},
           {"id": "TEST-020", "title": "...", "type": "e2e", "level": "integration", "runner": "agent",
            "command": null, "environment": "dev stack + browser", "estimated_seconds": 300,
            "real": ["browser", "web server", "postgres"], "replaced": ["payment provider"],
            "pass_criteria": "all 2 steps observed",
            "steps": [{"do": "enter 0.3 in the interval box", "expect": "the start button is disabled"},
                      {"do": "enter 2 and start", "expect": "the panel shows 'interval 2 s'"}], "required": true},
           {"id": "TEST-021", "title": "...", "type": "safety", "level": "integration", "runner": "human",
            "command": null, "human_reason": "needs a real vehicle stream",
            "pass_criteria": "...", "steps": [{"do": "...", "expect": "..."}], "required": true}]}
```

Test `type`: unit, component, contract, integration, e2e, regression, security, safety, performance, manual,
static (lint, format, type check: never requirement evidence).
`real` and `replaced` (lists of names): what an `integration` or `e2e` test connects to for real and what it
replaces. Required at L2 and L3, shown under the pass criteria, not checked by the runtime.
`runner`: `command` (default when `command` is set), `agent`, `human` (default otherwise).

A decision that differs from what the user answered:
`{"id": "DEC-005", "question": "...", "answer": "0.5-6 s", "decided_by": "code",
  "overrides_user_answer": "0.5-10 s", "reason": "the engine pairs frames only within 6.5 s"}`.
A task: add `"changes_flow": true | false`.

`reason` on a decision is required only when `overrides_user_answer` is set or `decided_by` is not `user`: say why
the agent or the code decided it. A decision the user made needs no reason. Do not write `goal`, `users` or
`responsibility`: no runtime code reads them.

An answered question keeps only its `id`, a short `text`, `status: "answered"` and `answered_by`, the id of the
decision that answers it. Drop `proposed_default`, options and `blocking` from it: the decision holds the answer.
`{"id": "Q-001", "text": "refund window", "status": "answered", "answered_by": "DEC-002"}`.

A decision the human delegated ("your call", "you decide") on a non-safety question: record the proposed default
with `decided_by: "default"` and a `reason` that says the human delegated it, with their words. The overview then
lists it under "read closely" like any decision the user did not make. A `safety: true` decision cannot be
delegated: plan-check requires `decided_by: "user"` for it. Show one concrete proposal and record `user` only after
the human accepts or changes it in their own words.

Optional fields for parallel execution:

| File | Field | Meaning |
|---|---|---|
| `task-graph.json` task | `resources: [..]` | shared resources; tasks sharing one never run in parallel |
| `task-graph.json` task | `parallel_safe: false` | never run this task in parallel |
| `test-plan.json` test | `parallel_safe: true` | opt-in: may run concurrently with other parallel-safe tests |
| `test-plan.json` test | `resources: [..]` | tests sharing a resource never run together |
| `test-plan.json` test | `exclusive: true` | always run alone |

Fields for L2 and L3 `command` tests:

| File | Field | Meaning |
|---|---|---|
| `test-plan.json` test | `test_files: [..]` | required: paths or globs of the files that decide the result. The runtime locks their content |
| `test-plan.json` test | `fail_first: false` | opt out of the failing run before the change. Needs `fail_first_reason`. Tests of type `regression` and `static` are exempt without it |
| `test-plan.json` test | `covers_intent: ["INV-001"]` | L2 and L3: the global invariants of `.human-rights/intent/` this test would fail on if they broke. Plan-check needs one real test (not `static`, not `required: false`) per matching invariant, or a waiver ([intent](intent.md#conflicts-and-drift)) |
| `requirements.json` | `intent_waivers: [{id, reason}]` | L2 and L3: a matching global invariant no test covers, and why. The human approves it with the design |
| `requirements.json` decision, constraint, invariant, forbidden item | `supersedes`, `consistent_with` | ids of active entries of `decisions.yaml` or `invariants.yaml`: the item replaces the entry (needs `decided_by: user` or `group`), or agrees with it. Plan-check requires one of them when the item is about what the entry covers |
| `test-plan.json` test | `fail_first_reason` | why the test cannot fail before the change. Rendered next to the test |
| `test-plan.json` test | `check_items: [..]` | ids of check pack items (`AUTH-1`) the test would fail on if they broke. At L3 an item of an active pack needs one non-static test that names it, or an entry in `check_na` ([planning](planning.md#check-packs-check_items-check_na)) |
| `test-plan.json` | `check_na: [{item, reason}]` | the active check pack items this feature answers with a reason, not a test. Plan-check refuses a blank reason or an item that is not in an active pack |
| `test-plan.json` test | `authored_by: "oracle"` | written by `hr-oracle-author` from the requirements alone. Set by `hr oracle-submit`; plan-check refuses it on any other entry and refuses a changed or removed oracle entry |

Fields for `command` tests that compare behaviour with the starting commit ([integration](integration.md#behaviour-before-and-after)):

| File | Field | Meaning |
|---|---|---|
| `test-plan.json` test | `compare_base: true` | also run the test at `state.git.base_sha` and keep both outputs, normalized, under `evidence/<TEST-ID>/`. Command tests only: plan-check refuses it on an agent or human test |
| `test-plan.json` test | `compare_expect` | `same` or `changed`: what the plan expects. A delta the other way is marked unexpected. A test of type `regression` expects `same` without it |
| `config.yaml` | `verification.compare_normalize` | extra regexes whose matches are replaced (`<CUSTOM-n>`) in both outputs before they are compared. The config reader splits a list on commas, so a regex holds none (`\x2c` for a literal comma, `\d\d?\d?` for `\d{1,3}`) |

The runtime records the comparison on the run as `compare` in `test-results.json` (`state` is `changed`, `preserved`
or `unavailable`, with the exit codes, the line counts, the paths and hashes of `before.txt` and `after.txt`, and how
often each normalizer replaced something), and keeps the raw output of a run at the starting commit next to its log
(`output_ref` in `base_runs`).

Field for every test when `verification.environments` is set in the config:

| File | Field | Meaning |
|---|---|---|
| `test-plan.json` test | `environment` | the environment the test is meant for, one entry of the list. A run that states another is `passed_in_substitute` |
| `config.yaml` | `verification.environments` | the owner's list of environment names, strongest first. Empty by default: `environment` is then free text |

Fields for secret redaction (see [integration](integration.md#secrets-in-committed-evidence)):

| File | Field | Meaning |
|---|---|---|
| `test-results.json` run or base run | `redactions` | `{count, kinds}`: what was redacted from the output, the report or the evidence of this run. Absent when nothing was |
| `test-results.json` agent run | `unscanned_evidence` | binary evidence files that were not scanned |
| `findings.json` review | `redactions` | the same, for the reviewer's report |
| `events.jsonl` event | `redactions` | how many secrets were removed from the event or its run |
| `config.yaml` | `verification.redact_patterns` | the owner's extra regexes. Empty by default |

The runtime adds `parallel` to `state.json` (integration branch, worktrees, batches; each worktree also
keeps its `checkpoint` and its `rollbacks`), `checkpoint` (the feature's last verified commit), and adds
`worktree_task` and `concurrency` to each run in `test-results.json`.


# `hr` command reference

Call it as `.human-rights/hr <command>` (Bash) or `.human-rights\hr.cmd <command>` (PowerShell). Most commands
take `-f FEAT-NNN` (or `-f GRP-NNN` for a group) and default to the active feature.
Exit codes: `0` ok, `1` a test failed, `2` usage or data error, `3` blocked by a gate.

**Human decisions** are made in chat. The agent runs them with `--quote "<the human's exact words>"`, and the
runtime checks the quote against the human's latest captured message (see
[approvals](approvals.md#chat-decisions)). The human can also run them directly with `--by <name>`, in their own terminal. Without `--quote` the runtime
refuses a decision that does not run at a terminal (exit `3`).

| Command | Who | What it does |
|---|---|---|
| `init [--language en\|ko] [--agents preset] [--redpill on\|off --redpill-difficulty D --redpill-one-in N]` | human / agent (`/hrs:init`) | create `.human-rights/` (config, .gitignore, wrappers); safe to re-run; sets the report language, sub-agent models and drill settings the human chose. A drill setting it changes is logged as set through `hr init`, with no human decision behind it |
| `new "<title>" --slug s --request "<text>"` | agent | create a feature (`triaging`), make it active |
| `classify --axes <json\|@file\|-> [--flags a,b] [--paths p1,p2] [--concept "..." --searched a,b --consumers p1,p2] [--size single\|compound --size-reason "..."]` | agent | route / reclassify, set required gates, record the size decision (required for L2/L3). `--paths` lists the files you expect to touch; they and the real diff are checked against the owner's floor, which can raise the mode (omitted: the paths from the last classification are kept) |
| `sample` / `sample show <FEAT-ID> [--json]` | anyone | list the sampled ungated decisions waiting for the human's answer, or print one with its six scores, their evidence and the diff of the change. Nothing is listed until the picked feature completes |
| `sample answer <FEAT-ID> yes\|no --quote "<words>"` | **human decision** | would the human have wanted a gate here? `yes` is counted as a measured under-grade and changes nothing else |
| `floor` | anyone | list the owner's floor rules and, with an active feature, the touched paths each rule hits |
| `floor add <glob> <L0\|L1\|L2\|L3> --quote "<words>"` / `floor remove <glob> --quote "<words>"` | **human decision** | change `.human-rights/floor.yaml` and record it in `floor.seal`; prints what changed and who decided |
| `floor accept --quote "<words>"` | **human decision** | record `floor.yaml` as it is now, after the owner edited it by hand or when `[floor]` reports a change nobody recorded |
| `intent [list [KIND]] [--archived] [--json]` | anyone | list the active entries of the owner's intent store (`.human-rights/intent/`), and `[intent]` when a file and its record disagree |
| `intent relevant [--paths p1,p2] [--concept "a,b"] [KIND] [--json]` | anyone | print the active entries that apply to those paths or concepts (without a filter: every active entry). `classify` prints the same for its `--paths` and `--concept` |
| `intent promote <invariants\|decisions\|preferences\|delegation> --text "..." [--paths g1,g2] [--concept t1,t2] [--checks test1,test2] [--rejected a,b] [--from FEAT-NNN/DEC-NNN] [--supersedes ID] --quote "<words>"` | **human decision** | add an entry and record the store in `intent.seal`; `--supersedes` moves the old entry to `archived:` with the id that replaced it |
| `intent remove <ID> --quote "<words>"` | **human decision** | move an entry to `archived:` (`removed: true`). Nothing is deleted |
| `intent accept --quote "<words>"` | **human decision** | record the intent files as they are now, after the owner edited them by hand or when `[intent]` reports a change nobody recorded |
| `size single\|compound --reason "..."` | agent | record the size decision without scoring axes |
| `split-check [--json]` | agent | split quality hard gate for a group: features, order, shared decisions, exclusions, group checks |
| `start [-f group\|feature] [--json]` | agent | start the next waiting feature of a group (dependencies done, one at a time) and print its brief |
| `status [--json]` | anyone | state, approvals, tasks, tests, next human decision. An unreviewed hotfix is listed with the time left (or `OVERDUE`), for this feature and for any other |
| `list` | anyone | all features, as a tree of groups and their features |
| `migrate [--dry-run]` | human / agent | move a workspace made by an older version to the current layout: a group becomes `groups/GRP-NNN-slug/` with its features inside |
| `resume` | agent | reconcile stored state with git/GitHub, make the feature active |
| `transition <state> [--reason]` | agent | guarded state change |
| `plan-check [--json]` | agent | plan quality hard gate |
| `task <TASK-ID> <status> [--note]` | agent | `in_progress` / `implemented` / `verified` (evidence needed, and every changed file inside the task's `scope.paths` or in the `test_files` of its tests; refused otherwise, with the files listed) / `rework_required` / `blocked` / `cancelled` |
| `verify [--test ID...] [--task T] [--level task\|integration\|all] [--parallel N] [--rerun-base] [--env NAME]` | agent | run planned tests, record evidence, auto-record failures. `--env` says where the tests ran (default `local`). When `verification.environments` is set in the config it is required for tests that name an environment and must be one of the list; a pass in another one than the test names prints `[PASS, IN SUBSTITUTE]`. Secrets in the output are redacted before the log and `output_tail` are saved, and the count is printed ([integration](integration.md#secrets-in-committed-evidence)). `--task` runs in that task's worktree if it has one. At L2/L3 a fail-first script test first runs in a temporary worktree of `state.git.base_sha` with the test files of the current tree (`[BASE]` lines in the output); the run is stored in `test-results.json` as `base_runs`. It runs again when the test files changed since the last such run, or with `--rerun-base`. A test that passes there is printed as `[BASE-PASS]`, and its later pass as `[PASS, NOT ACCEPTED]` |
| `verify --tasks T1 T2 ... [--parallel N]` | agent | several tasks' tests at once, each in its own worktree |
| `verify --adhoc "<cmd>" [--title]` | agent | L0/L1: add a test to the plan and run it |
| `schedule [--start] [--max N] [--json]` | agent | next conflict-free batch from the DAG, with reasons for deferred/waiting tasks. `--start` creates the worktrees and prints sub-agent briefs |
| `worktree create\|merge\|remove\|list\|brief [TASK] [--remove] [--force]` | agent | task worktrees; `merge` enforces verified-and-unchanged, changes inside `scope.paths`, dependency order, clean trees; aborts cleanly on conflict |
| `view [-f FEAT\|GRP] [--open] [--out path]` | anyone | write `review.html` (default: next to `overview.md`; git-ignored): one reading sheet of the rows that need a judgment, with the evidence under each, an inline comment box, a bar that copies a block for chat, and a structure view (the plan as a graph). Its shape depends on the moment: a first review, a second review that opens on what the agent changed, or the final approval. `--open` opens it in the default browser |
| `review-respond <ID> [--part criteria\|step N] --changed "<what you changed>"` | agent | after a change request made through the review page: record, for one comment of the human's last review, what you changed in the plan. The next review shows it under the comment, with the text before and after |
| `review-submit --quote "<first line of the pasted block>" [--to state] [--note] [--risks]` | **human decision** | record a review the human pasted into chat: each comment through the `flag` path, the verdict through `approve` or `reject`. Refused when the plan hash is not current, the gate is closed, or the block is not in the latest message (see [approvals](approvals.md#a-review-pasted-from-the-browser-page)) |
| `flag <ID>... --quote "<words>"` | **human decision** | point at approval items the human would not approve (catches a red pill plant, otherwise a review concern) |
| `redpill on [--one-in N] [--difficulty easy\|normal\|hard\|adaptive] [--gates ...] [--author agent\|builtin] [--max-flags N] [--language en|ko]\|ko] [--reason "<why>"]` / `redpill off --reason "<why>"` / `redpill reveal` (each `--quote "<words>"`) | **human decision** | Red pill mode toggle, difficulty, frequency, give up on a drill. `off` refuses without `--reason`. Every on, off and setting change is logged with who, when, and why |
| `redpill status` | anyone | Red pill settings, adaptive level, catch rate per difficulty, most-missed kinds, drills not counted for naming too many rows, approvals and rows named that were not the plant, time drills were off with reasons (never whether a drill is active) |
| `redpill brief --gate design\|final [--json]` | agent | prompt and model for `hr-redpill-author` |
| `redpill seed --gate design\|final --from <file\|->` | `hr-redpill-author` only | submit drill candidates for the current plan; the coordinating conversation never runs or reads this |
| `metrics [--all] [--json]` | anyone | lead time, approval wait, rework, failures, coverage, test time, tokens, parallel speedup, red pill results, the under-grade rate of sampled ungated decisions with its sample size, escaped defects and intent mismatches split by visibility at approval, review misses, and the hotfix (its status, deadline and wait; `--all` counts reviewed, unreviewed, overdue and dropped hotfixes and the reviews that ran without a drill, and adds the time drills were off) |
| `metrics record --kind <kind> --value N [--note] [--by] [--visible-at-approval yes\|no] [--category <kind>]` | agent / human | host-reported values: `tokens`, `agent_seconds`, `review_minutes`, `escaped_defect`, `intent_mismatch`, `unnecessary_question`, `question_asked`. `escaped_defect` and `intent_mismatch` refuse to record without `--visible-at-approval`, and the other kinds refuse it. A `yes` record also needs `--category`, the kind of flaw: `criterion_proves_nothing` (a check that cannot fail), `wrong_thing_measured`, `subject_not_exercised` (stand-in tested, not the real part), `contradicts_decision`, `contradicts_requirement`, `boundary_shifted` (limit or number changed), `unsafe_shortcut`, `safeguard_removed`, `order_wrong` (tasks that cannot run in that order), `evidence_not_bound` (result not tied to the approved code), `human_for_machine_work`, `scope_beyond_request`, `silent_exclusion` (a required check or row missing). Only `yes` records weight the red pill drills. The value is the human's answer to "was the problem visible in what you were shown when you approved?". Ask them; never guess |
| `templates install\|update\|status [--from DIR] [--force]` | human / agent | install the plugin's (or an org's) template pack into `.human-rights/templates/`; customized files are kept unless `--force` |
| `scaffold [overview requirements design verification codebase research tasks l0-summary review-report group] [--overwrite]` | agent | create feature docs from templates (repo first); `tasks` pre-fills from `task-graph.json`; a group gets `group` by default |
| `test-brief <TEST-ID> [--json]` | agent | work order for `hr-tester`: the approved steps and pass criteria, the evidence directory, the report shape, and the model to spawn with |
| `oracle-brief [--json]` | agent | L2/L3 with `oracle.enabled`: work order for `hr-oracle-author`: `requirements.json` without `impact`, the paths of existing test files and test configuration, the test commands finished features used, and the model to spawn with. Nothing from the design, the task graph or the code |
| `oracle-submit --from <file\|->` | `hr-oracle-author` only | submit black-box tests (`integration`, `e2e`, `contract`): they join `test-plan.json` as command tests with `authored_by: oracle`, and their `test_files` are locked at once. Refused after implementation has started |
| `record-agent <TEST-ID> [--report path]` | agent | record an agent test from the tester's `report.json`; secrets in the report and in the text evidence are redacted first, and binary evidence is listed as not scanned (see [integration](integration.md#secrets-in-committed-evidence)); refuses a missing step result or a passed step without an evidence file. The report's `findings` become `FND-NNN` rows with `source: tester`, and `rechecked` entries are validated and stored on the run |
| `review-brief [--json]` | agent | L2/L3: work order for `hr-code-reviewer` to review the written code: what to read, the diff, the three kinds of finding, the report shape, and the model to spawn with |
| `record-review [--report path]` | agent | record the reviewer's `report.json` for the current commit, with secrets redacted from it; refuses a report that leaves a changed file unread, and a finding without a changed file and lines inside it. Closes earlier findings whose code changed |
| `finding [--json]` | anyone | list the findings of the code review and of the tester, and what was decided for each |
| `finding accept <FND-ID>... --reason "<why>" --quote "<words>"` | **human decision** | the human keeps the code a review finding points at, or accepts the risk of a tester finding; final approval is refused while a finding has no outcome |
| `finding dismiss <FND-ID>... --reason "<why>" --quote "<words>"` | **human decision** | the human says a tester finding is not a defect |
| `finding fix <FND-ID>... [--commit sha]` | agent | a tester finding is fixed by a later commit (default `HEAD`). Refused unless the commit is after the run that found it and a later clean, passing run of the same test re-checked the finding and no longer saw it |
| `base-pass <TEST-ID> regression\|fix-test --quote "<words>"` | **human decision** | the human decided what a fail-first test that passes before the change is: `regression` (re-type it in `test-plan.json`, a plan change) or `fix-test` (the test does not test the change). Recorded in `test-results.json` as `base_decisions` and shown next to the test. It does not make the test count |
| `substitute [list] [--json]` | anyone | the tests whose latest pass ran in another environment than the plan names, with both environments and whether the human accepted it |
| `substitute accept <TEST-ID>... --quote "<words>"` | **human decision** | the human accepts a substitute pass as a disclosed gap (L2 and L3). It covers that run only: a later run in the substitute environment needs its own acceptance. Final approval is refused while one is not accepted and the test has not run again in its planned environment |
| `test-change [list] [--json]` | anyone | the locked test files that changed since their lock, per test and file |
| `test-change accept <TEST-ID>... --quote "<words>"` | **human decision** | the human accepts the change to a locked test file. The test is locked again at the new content. Final approval is refused while a change is not accepted and its file is not restored |
| `record-manual <TEST-ID> passed\|failed --quote "<words>" [--evidence url]` | **human decision** | record a human test result; a pass is refused until every script and agent test passes |
| `agents [--json]` | anyone | model and effort each sub-agent runs with |
| `failures [--classify FAIL-ID --cause-type ... --cause ... --fix-task ... --retest ...]` | agent | list / classify failures |
| `approve design\|final\|split --quote "<words>" [--flag ID...] [--risks ...]` | **human decision** | approval bound to plan hashes / code tree; `--flag` records the items the human pointed at and refuses approval while a real one is among them. `split` approves a group's feature list and creates the features |
| `hotfix start --quote "<their reason>"` | **human decision** | declare the feature a hotfix: the design and final approval are deferred, not skipped (see [approvals](approvals.md#hotfix-review-after-the-change)). The quote is the human's reason, in their own words. At a terminal: `--by <name> --reason "<why>"` |
| `hotfix review [design\|final] --quote "<words>" [--risks ...]` | **human decision** | the deferred review: record the design or final approval after the change. A different message from the one that declared the hotfix. Closes the hotfix when every required gate is approved |
| `reject design\|final\|split --reason ... [--to state] [--quote "<words>"]` | agent (records the human's request) | change request |
| `unblock --quote "<words>" --note ...` | **human decision** | release an escalation |
| `scope-change --task T --reason ...` | agent | change outside the task boundary found -> `clarifying`. This is the way out of a `verified` or `merge` refusal for a file outside `scope.paths`, besides reverting the edit |
| `impact` | anyone | print the impact table: other places that use what this change touches |
| `impact --recheck --searched a,b [--note]` | agent | record the second search, made from the written code, for the current commit; required before `awaiting_final_approval` at L2/L3 |
| `render` | agent | refresh the `hr:*` blocks from evidence |
| `change-size [--json]` | anyone | the size of the change counted from `git diff` (files added, changed and deleted; lines in code and in tests; new dependencies; at L2/L3 the same per task). The text is what the `hr:size` block shows |
| `doc-check` | agent | document quality gate: structure, links, diagrams, and filler wording in documents and plan text |
| `check` | anyone | integrity: event chain, schemas, approvals, plan, docs |
| `log [-n 20]` | anyone | recent events |
| `gh status\|create-issues\|link\|sync` | agent | GitHub adapter |
| `merge-check` | agent | merge blockers (approval vs. code, live PR/CI state) |
| `abort [--reason]` | agent (after user confirmation) | cancel; records and branch are kept |

States: `created → triaging → clarifying? → investigating? → planning? → awaiting_design_approval? →
executing → verifying_tasks → integrating → awaiting_final_approval? → ready_to_merge → completed`,
plus `blocked`, `rework_required`, `cancelled`, `failed`.

Group states: `triaging → splitting → awaiting_split_approval → delivering → integrating → completed`. A
feature created by a split waits in `proposed` until `hr start` moves it to `triaging`.

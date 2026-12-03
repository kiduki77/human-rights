# `.human-rights/config.yaml`: repository policy

Humans edit this file. The agent never loosens it: it never removes gates, raises retry limits, turns
on auto-merge, widens parallelism, or turns red pill mode off. To change policy, ask the human.

| Key | Default | Meaning |
|---|---|---|
| `autonomy.profile` | `plan-reviewed` | How much the human reviews: `plan-reviewed`, `risk-autonomous` or `intent-driven`. A named preset over the `routing.*` and `oracle.*` keys below, not a separate mechanism (see [Autonomy profiles](#autonomy-profiles)). A hand edit can only make it stricter: a more permissive value is ignored until the owner decides it with `hr autonomy set --quote` |
| `routing.design_gate_modes` | `[L2, L3]` | Modes that always require design approval, on top of the gates the router forces |
| `routing.risk_only_l1` | `true` | A change whose only axis at 2 is `risk` (no flag, no history raise) stays L1 and needs a plan approval in chat (`hr approve plan`) instead of L2's documents, reviews and design approval. `false` sends it to L2 |
| `routing.intent_only_modes` | `[]` | Modes whose design approval covers intent only: `requirements.json` and `test-plan.json`. Editing `design.md` or the plan fields of `task-graph.json` then keeps the approval. A safety or approval flag keeps both parts required. Empty: L2 and L3 require both (see [approvals](approvals.md#design-approval-intent-and-plan)) |
| `routing.final_gate_modes` | `[L3]` | Modes that always require final approval |
| `routing.l2_design_gate_min_arch` | `2` | L2 requires design approval when the architecture impact is at least this score |
| `github.enabled` | `auto` | `auto`: use GitHub when `gh auth status` succeeds. `false`: never. `true`: required |
| `github.issue_modes` | `[L2, L3]` | Modes that get a feature Issue and task Issues |
| `github.draft_pr_modes` | `[L2, L3]` | Modes that get draft PRs |
| `github.auto_merge` | `false` | Even when `true`, merging needs `hr merge-check` to pass |
| `verification.max_same_failure_retries` | `3` | The same test failing this many times in a row (on committed code) blocks the feature until a human decides |
| `verification.default_timeout_seconds` | `900` | Per-test timeout |
| `verification.compare_normalize` | `[]` | Regexes for parts of a test's output that change from run to run, beyond the built-in ones (timestamps, UUIDs, durations, localhost ports, memory addresses, the working directory). Used by tests with `compare_base: true`. Each match is replaced by `<CUSTOM-n>` in both outputs before they are compared, and the regex is listed in the rendered block. The config reader splits a list on commas, so a regex holds none: write `\x2c` for a literal comma and `\d\d?\d?` for `\d{1,3}` |
| `verification.max_parallel_tests` | `4` | Max tests at once. Only `parallel_safe: true` tests run concurrently, never two that share a `resources` entry; `exclusive: true` tests always run alone |
| `scheduler.max_parallel_tasks` | `3` | Max tasks implemented at once in separate worktrees (`1` = sequential) |
| `scheduler.worktree_root` | `""` | Where task worktrees live. Empty: a sibling `<repo>.hr-worktrees/` directory, so test runners and linters in the main checkout never pick up the copies |
| `worktree.setup_command` | `""` | A shell command that runs inside every fresh worktree, after `worktree.shared_paths` are in place: the temporary worktree of a `fail_first` base run and each task worktree. For example `npm ci`, or `python -m venv .venv && .venv/bin/pip install -r requirements.txt`. A failing setup (any non-zero exit, or a timeout) is an environment error: the base run is not accepted as a failing run, and a task worktree is kept but marked `[SETUP FAILED]` in `hr worktree create` and in the worker's brief. Runs with the per-test timeout (`verification.default_timeout_seconds`) |
| `worktree.shared_paths` | `[]` | Paths of the main checkout that a fresh worktree needs and git does not carry (`.venv`, `node_modules`, `build`). Relative to the repository root. Each is a symlink to the original. On Windows without the right to make symlinks, a directory becomes a junction and a file is copied; a directory that cannot be junctioned is copied. A path that does not exist, is already in the worktree, or is not inside the repository is skipped and the skip is recorded. The links are removed before the worktree is, so the original is never touched. Because `.venv/` in a `.gitignore` does not match a link, a task worktree adds the links git does not already ignore to `.git/info/exclude` (local, never committed) so they do not count as uncommitted changes |
| `rollback.enabled` | `false` | Opt-in. When a test fails as many times in a row as `verification.max_same_failure_retries` allows, or `hr task <id> verified` is refused by the change boundary (`policy.yaml`), and the task is in a task worktree, the runtime saves the failed state on the branch `hr/failed/<FEAT-id>/<TASK-id>/<attempt>`, writes the diff and a report under `.internal/logs/`, resets the worktree to its last verified checkpoint (the commit it started from when it has none), sets the task to `rework_required` and blocks the feature. The feature branch is never reset automatically. See [parallel](parallel.md#checkpoints-and-rollback) |
| `groups.max_active_children` | `1` | How many features of one group may be in progress at once. The human's review is the bottleneck, so the default is one |
| `redpill.enabled` | `false` | Red pill mode: occasionally plant a plausible but unacceptable item in the approval tables and refuse rubber-stamp approvals (see [approvals](approvals.md#red-pill-mode-review-vigilance-drills)). Turn it off with `hr redpill off --reason`, which logs who, when, and why. A hand edit of this key is not detected |
| `redpill.one_in` | `10` | Drill frequency: about 1 in N approval requests |
| `redpill.gates` | `[design, final]` | Which approval gates can be drilled |
| `redpill.difficulty` | `adaptive` | `easy`, `normal`, `hard`, or `adaptive` (starts easy; up after 2 clean catches in a row, down after 2 misses in a row) |
| `redpill.author` | `agent` | `agent`: `hr-redpill-author` writes candidates for each plan, and an approval request waits for them. `builtin`: the runtime's own lists and row alterations, for hosts without sub-agents |
| `redpill.max_flags` | `3` | A catch made by naming more than this many rows in one approval is recorded as a separate outcome. It is left out of the catch rate and does not move the adaptive level. Naming more rows is still allowed |
| `redpill.language` | `""` | Language of the scolding (`en`, `ko`); empty follows `docs.language` |
| `check_packs.ui_paths` | `[]` | Path globs that switch on the `ui` check pack when a declared or changed path matches. Any `check_packs.<name>_paths` list does the same for the pack `<name>`, a shipped one or `.human-rights/check-packs/<name>.md`. The packs of the routing flags need no setting (see [routing](routing.md#check-packs-what-to-verify-for-a-flag)) |
| `oracle.enabled` | `false` | The oracle author: at L2 and L3 an independent agent writes the black-box tests from `requirements.json` before the design is used, and the runtime locks their files. Plan-check refuses a plan without them while this is on (see [planning](planning.md#tests-written-by-the-oracle-author)). Making it the default for L3 is a later step |
| `oracle.modes` | `[L2, L3]` | Which modes the oracle author applies to, when enabled. Only `L2` and `L3` are accepted, because the fail-first and lock rules only bind there |
| `code_review.extra_kind_modes` | `[L3]` | Modes at which `hr-code-reviewer` also reports `silent_fallback`, `weakened_assertion` and `invariant_risk`, on top of `unexplained`, `duplicate` and `unused`. Only `L2` and `L3` are accepted. `[L2, L3]` extends them to L2; `[]` turns them off. A report that uses a kind outside these modes is refused (see [integration](integration.md)) |
| `hotfix.review_within_hours` | `24` | How long the human has to review a hotfix, counted from the moment its change is ready to merge. After that, `hr new` and `hr start` refuse until it is reviewed, and `hr status` marks it `OVERDUE` (see [approvals](approvals.md#hotfix-review-after-the-change)) |
| `grading_sample.one_in` | `20` | About 1 in N ungated (L0, L1) decisions is picked at random, in code, for the human to check later (see [routing](routing.md#sampling-ungated-decisions)). `0` turns it off. A hand edit of this key is not detected |
| `routing_history.min_features` | `5` | Completed features that touched a module before its history can raise `risk` at `hr classify` (see [routing](routing.md#history-modules-that-went-wrong-before)) |
| `routing_history.window_days` | `90` | Only escaped defects, intent mismatches and rework rounds from the last N days count |
| `routing_history.incidents` | `1` | Escaped defects plus intent mismatches in the window that raise `risk` by 1 |
| `routing_history.rework_rounds` | `3` | Rework rounds in the window that raise `risk` by 1 |
| `routing_history.clean_streak` | `10` | Completed features in a row with no incident and no rework before `hr metrics --by-path` suggests the owner consider relaxing the gate policy. It never relaxes anything |
| `routing_history.clean_coverage` | `0.8` | Verification coverage each of those features needs. A value that is not a number at least 1 (0 for the coverage) falls back to the default |
| `impact_probe.lookback_commits` | `200` | How many of the latest non-merge commits the pre-probe (`hr classify --probe`, `hr impact --scan`) reads for files changed together (see [routing](routing.md#the-pre-probe-what-the-runtime-finds-without-a-model)) |
| `impact_probe.min_cochanges` | `3` | Commits that must touch a candidate and the target paths together |
| `impact_probe.min_rate` | `0.3` | Share of the commits that touched the target paths in which the candidate changed too. A number from just above 0 up to 1 |
| `impact_probe.max_files_per_commit` | `50` | A commit that touches more files than this (bulk formatting, mass renames) is skipped |
| `impact_probe.ignore` | `[]` | More globs left out of the scan, besides the built-in lockfiles and generated files (`*.lock`, `package-lock.json`, `*.min.js`, `dist/**`, ...). A glob with no `/` matches a file name anywhere |
| `impact_probe.sensitive` | `[]` | More globs the pre-probe reports as sensitive paths, besides its built-in patterns (authentication, secrets, payment, migrations, cryptography) |
| `docs.language` | `en` | Language of everything humans read under `.human-rights/`: templates (`templates/<lang>/`), rendered tables, red pill plants. `en` or `ko`. The structural checks are language-agnostic |
| `docs.l0_summary_max_lines` | `15` | Length budget for an L0 `overview.md` |
| `docs.overview_max_lines` | `120` | Length budget for an L2/L3 `overview.md` |
| `docs.focus_max` | `7` | Most lines in the `hr:focus` "read closely" list of `overview.md`. The rest are counted, not listed |
| `docs.prose_check` | `error` | Filler-wording scan in `hr doc-check` (see [writing](writing.md)). `error`: a hit fails the check and blocks approval requests. `warn`: reported only. `off`: no scan |
| `docs.banned_phrases` | `[]` | Extra words or phrases this team does not want in its documents |
| `docs.allowed_phrases` | `[]` | Hits to accept because they are real terms here (a product name, a field label) |

| `agents.preset` | `balanced` | Which preset the values below came from (`hr init --agents <preset>`): `balanced`, `quality`, `economy`, `inherit` |
| `agents.<role>_model` | see below | `sonnet`, `opus`, `haiku`, `fable`, a full model ID, or `inherit` (the session's model). Roles: `investigator`, `plan_reviewer`, `code_reviewer`, `task_worker`, `tester`, `redpill_author`, `oracle_author` |
| `agents.<role>_effort` | see below | `low`, `medium`, `high`, `xhigh`, `max`, or empty for the model's default |

| Preset | `hr-investigator` | `hr-plan-reviewer` | `hr-code-reviewer` | `hr-task-worker` | `hr-tester` | `hr-redpill-author` | `hr-oracle-author` |
|---|---|---|---|---|---|---|---|
| `balanced` (default) | sonnet / medium | opus / high | opus / high | sonnet / high | sonnet / high | sonnet / high | sonnet / high |
| `quality` | opus / medium | opus / high | opus / high | opus / high | opus / high | opus / high | opus / high |
| `economy` | haiku / default | sonnet / high | sonnet / high | sonnet / medium | sonnet / medium | sonnet / medium | sonnet / medium |
| `inherit` | session model | session model | session model | session model | session model | session model | session model |

A `config.yaml` written before `code_reviewer` existed has no value for it and gets `opus` / `high`. Run
`hr init --agents <preset>` again, or add `code_reviewer_model` and `code_reviewer_effort`, to change it.

The main conversation (the planner and coordinator) always runs on the session's own model; pick it with
`/model`. `hr agents` shows what each sub-agent will run with.

## Autonomy profiles

`autonomy.profile` names a preset over settings that already exist. The profile in force is written into the
loaded config, so the router, the design gate and the oracle read it without knowing profiles exist. `hr autonomy`
shows the profile in force and what each one gives up.

| Profile | What it sets | What the human gives up |
|---|---|---|
| `plan-reviewed` (default) | nothing: the `routing.*` keys apply as written, as before | nothing |
| `risk-autonomous` | `routing.intent_only_modes` gains `L2` and `L3` (intent approval only, the agent changes `design.md` and the plan fields of `task-graph.json` on its own); `routing.final_gate_modes` gains `L2` and `L3` | reading the plan. Still decides at final acceptance (L2, L3), on findings, and when a `policy.yaml` limit is crossed |
| `intent-driven` | as `risk-autonomous`, but `routing.final_gate_modes` is `[]`, `oracle.enabled` is `true` and `oracle.modes` holds `L2` and `L3` | the final look at each change. Still called for a safety flag, a floor or policy path, a crossed limit, a finding, or a risk to accept |

- **Always on, in every profile.** `physical_safety` and `vehicle_command` and the approval flags keep both gates
  and both design parts. A path the owner marked `L2` or `L3` in `floor.yaml`, or in `policy.yaml` `paths` or
  `triggers`, adds a design and a final gate for that feature in `risk-autonomous` and `intent-driven`, because
  without it that rule would no longer put a human in front of the change. `policy.yaml` limits and `deny_paths`
  are checked as before.
- **Needs a boundary.** The two permissive profiles act on their own only inside `policy.yaml` `limits`. They are in
  force only while the owner's sealed `policy.yaml` sets at least one limit. Without it the strictest profile applies
  and `hr autonomy` and `hr classify` say why.
- **Only the owner loosens it.** `hr autonomy set risk-autonomous|intent-driven` is a quoted human decision, like
  `hr redpill off`. It writes `config.yaml`, the record `autonomy.seal` (who, when, how, the quote) and a line in
  `autonomy-log.jsonl`, and emits `autonomy_changed` on the active feature. A hook denies the agent's writes to the
  seal and the log. The profile in force is never more permissive than the seal: editing `autonomy.profile` in
  `config.yaml`, or deleting the seal, gives the strictest profile (no record means `plan-reviewed`). Moving to a
  stricter profile needs no quote and is recorded the same way.
- **A feature in flight.** The final gate is set when a feature is classified, so a feature classified earlier keeps
  its gates until `hr classify` runs again. The intent-only setting is read when the approval is checked, so it
  applies at once.
- **Overlap with the keys.** While a permissive profile is in force it owns the keys it names above. To set
  `routing.final_gate_modes` by hand, use `plan-reviewed`.

## Size of the change (`size`)

`hr render` fills the `hr:size` block, and `hr change-size` prints it. The runtime counts from `git diff`
between `state.git.base_sha` (the commit the feature started from) and the commit under approval. At L0 and L1
the work may be uncommitted, so the count then runs to the working tree and includes untracked files, and the
block says so. A rename counts as one file deleted and one added. Files under `.human-rights/` are never
counted. Lines of binary files count as zero.

| Key | Default | Meaning |
|---|---|---|
| `size.test_patterns` | see below | Files counted as tests. Their lines go on their own row. A pattern with no `/` matches the file name (`*_test.go`); a pattern with a `/` matches the whole path from the repository root, where `**/` means any directories (`**/tests/**`) |
| `size.manifests` | see below | Files read for new dependencies. A manifest the runtime has no reader for is listed as changed and not read |
| `size.lockfiles` | see below | Lock files. Their lines go on a third row so one generated file does not bury the code, and their new packages are counted |

Defaults, by ecosystem:

| Ecosystem | `test_patterns` | `manifests` | `lockfiles` |
|---|---|---|---|
| Any | `**/tests/**`, `**/test/**`, `**/__tests__/**`, `**/spec/**` | | |
| Python | `test_*.py`, `*_test.py`, `conftest.py` | `pyproject.toml`, `requirements*.txt`, `Pipfile` | `poetry.lock`, `uv.lock`, `Pipfile.lock` |
| JavaScript, TypeScript | `*.test.*`, `*.spec.*` | `package.json` | `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml` |
| Go | `*_test.go` | `go.mod` | `go.sum` |
| Rust | `**/tests/**` | `Cargo.toml` | `Cargo.lock` |
| Java, Kotlin | `*Test.java`, `*Tests.java`, `*Test.kt`, `*Tests.kt` | `pom.xml`, `build.gradle`, `build.gradle.kts` | `gradle.lockfile` |
| .NET | `*Test.cs`, `*Tests.cs`, `**/*.Tests/**`, `**/*.Test/**` | `*.csproj`, `Directory.Packages.props`, `packages.config` | `packages.lock.json` |
| PHP, Ruby | | `composer.json`, `Gemfile` | `composer.lock`, `Gemfile.lock` |

A key you set replaces its whole list. Quote patterns that start with `*` in YAML. `pnpm-lock.yaml` and
`gradle.lockfile` are counted as lock files but not read for packages. Tests written inside the source file
(Rust `#[cfg(test)]`) count as code.

A dependency is new when its name is in a changed manifest at the commit under approval and not at the starting
commit. A changed version is not a new dependency. Reading `pyproject.toml` and `Cargo.toml` needs Python 3.11
or newer (`tomllib`); on older Pythons those two are listed as changed and not read.

Per task (L2 and L3), the numbers come from the task's commits when the runtime has them, and from the task's
`scope.paths` when it does not. The row says which in its last column:

- **The task's commits.** A task verified in a worktree is counted from the commit its worktree branch started at
  to the commit that was verified. A task verified on the integration branch is counted from the nearest earlier
  recorded commit (the feature's starting commit, another task's verified commit, or the merge of a worktree
  task) to its own verified commit.
- **Files under the task's paths.** Used when the task is not verified, its commit is not in the history of the
  current code, or the range cannot be diffed. The runtime takes the files of the whole diff that match
  `scope.paths`. It cannot see stray changes outside the paths, or the lines of an earlier task in the same file.
- **No paths recorded.** The row is empty.

A file that two tasks changed is counted in both rows, so the rows can add up to more than the total. The row
"Not in any task" lists what the whole diff changed outside every task's files.

## Floor

Paths that always need at least a given level are not in `config.yaml`. They are in
`.human-rights/floor.yaml`, a glob-to-level map (`"src/auth/**": L3`). `config.yaml` is the agent's to edit
freely, so a floor kept there could be deleted by the model it binds. The `floor.yaml` file is changed only by
the owner with `hr floor add|remove --quote`, and a hook denies the agent's edits to it. Each change records a
hash of the rules in `.human-rights/floor.seal`, and the runtime refuses to classify or to move a feature on
while the file and the record disagree. After an edit by hand the owner runs `hr floor accept`. Commit both
files. How it
applies: [routing](routing.md#floor-paths-the-owner-always-gates).

The file supports YAML comments if your team wants to annotate its own policy. The runtime ignores them.

## Policy

`.human-rights/policy.yaml` extends the floor into a change boundary: `paths` (the floor's rules), `triggers`,
`deny_paths` and `limits` (`max_files`, `max_code_lines`, `max_deleted_test_files`, `allow_new_dependencies`).
It is optional, and `floor.yaml` keeps working next to it (stricter level wins). It is owner-only for the same
reason as the floor: it is changed with `hr policy set|unset|add|remove --quote`, recorded in
`.human-rights/policy.seal`, and the hook denies the agent's edits. After an edit by hand the owner runs
`hr policy accept`. An unknown section or limit name is an error, not a rule that silently does not apply.
Commit both files. How it applies: [routing](routing.md#boundary-policy-limits-forbidden-paths-triggers).

## Intent memory

What the owner decided and wants kept across features is not in `config.yaml` either. It is in
`.human-rights/intent/`, sealed like the floor: [intent](intent.md).

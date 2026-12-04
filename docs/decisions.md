# Design decisions

Six questions shaped the design early on. This is how v0.1 settles them. Every one can be revisited.

| # | Question | v0.1 decision | Why |
|---|---|---|---|
| 1 | First host | **Claude Code.** The skill, templates, schemas and runtime are host-independent; see `skills/human-rights/references/host-adapters.md` for other hosts | It has plugins, skills, sub-agents, and PreToolUse hooks, and the hooks are what let us deny agent self-approval |
| 2 | GitHub policy | **Optional for L0/L1**; Issues and draft PRs by default for L2/L3 (`github.issue_modes`, `draft_pr_modes`); `enabled: auto` | Small changes shouldn't need GitHub ceremony; larger ones benefit from a reviewable trail. Unavailable GitHub is reported as "manual action needed", never as success |
| 3 | Trusted approval event | **The human's own chat message**, captured by a `UserPromptSubmit` hook and quoted to `hr ... --quote`, plus GitHub branch protection for merges (v0.4; v0.1-0.3 required `! .human-rights/hr approve ...`) | Typing `!` commands made review feel like paperwork. The hook only ever sees text the human typed, so a quote that matches their latest message, sent after the gate opened, is tied to a real human act. A direct `--by` CLI path stays for hosts without hooks |
| 4 | What `.internal/` commits | **Commit** state, requirements, task graph, test plan, test results, failures, events. **Ignore** `logs/`, `cache/`, locks, and the machine-local `hr` wrappers | Results and approvals must survive sessions and machines. Raw logs are bulky, so each result keeps a log hash and reference |
| 5 | Test environment | Each test declares `environment` and `automation`. Anything with `command: null` is human-only and recorded with `record-manual` | Hardware and SITL checks can't always be automated. Making them explicit stops them from being silently skipped |
| 6 | Mode calibration | **Start from heuristics** (`references/routing.md`), and record every classification as an event for later tuning against review time and defects | Good thresholds can only come from real usage data. The events already carry axes, effective scores, and flags |

## Other choices made during implementation

- **Approvals bind to a code tree fingerprint**: the hash of the HEAD tree with `.human-rights/` removed. A raw
  tree SHA would change every time a report is committed. The fingerprint changes exactly when code does.
- **Design approval excludes runtime task fields** (`status`, `verified_evidence`, `notes`), so progress
  updates don't invalidate it. Plan edits do.
- **Uncommitted results count only for L0/L1.** L2/L3 task verification and final approval need clean,
  committed code. Uncommitted runs bind to a worktree hash, so even L0 evidence matches the exact code
  tested.
- **Escalation is a human-only release.** The retry limit (default 3) counts only clean runs, so
  iterating locally on uncommitted code never triggers it.
- **The workspace is `.human-rights/` (v0.4; `.workflow/` before).** The old name was too generic to tell
  apart from other tools. `hr init` moves an old `.workflow/` only when its `config.yaml` is recognisably
  ours, and code fingerprints exclude both names so the move never invalidates an approval.
- **Sub-agent models are repository policy (v0.4).** `/hrs:init` asks for a preset and writes it to the
  `agents:` section of `config.yaml`. The agent files say `model: inherit`, and the coordinator passes
  each role's model and effort on every Agent call. The per-call value is what the host honours first,
  so a repository can pin or loosen models without editing the plugin.
- **Human-facing text follows `docs.language` (v0.4).** Templates come from `templates/<lang>/`, and
  rendered tables and red pill plants use the same language. A plant in a different language from the
  table around it would give the drill away.
- **Machines test first; humans test what machines cannot (v0.4).** Each test names its runner: a script,
  an agent (`hr-tester`, with a browser), or a human with a stated reason. Earlier versions sent every test
  without a command to a human, which spent human time on checks a browser agent does better.
- **An agent's "pass" needs per-step evidence (v0.4).** The steps and each step's expected result are fixed
  in the approved plan. The tester is a separate agent from the implementer, and the runtime refuses a
  passed step without an evidence file. "The agent looked and it was fine" stays what it always was here:
  not evidence.
- **Results survive unrelated commits (v0.4).** A test may declare `covers` paths. A passing result is kept
  while no later commit touches them, and becomes stale otherwise. Before this, every code change
  re-ran every required test, which made a one-line fix cost the whole suite. The regression scope and
  its rationale are part of the approved plan.
- **L2 gets a design gate by default (v0.4).** Reclassifying after clarification moves many features from
  L3 to L2, and those are exactly the ones where a human reviewing the design still finds problems.
- **Diagrams are required where a change crosses a boundary (v0.4).** The earlier rule ("only when
  genuinely complex") produced none. Tasks declare `changes_flow`, and `hr doc-check` enforces a diagram
  for the design and for each such task, and nowhere else.
- **The size of a request is judged before its grade (v0.5).** A compound request used to become one L3
  feature with one approval covering everything, which no human can review. Now a request with several
  separately verifiable results becomes a group, and the human approves the list of features first. The
  judgment lives in the normal start of work, not in a separate command, because a one-line request and a
  120-page document need the same question asked.
- **Depth comes from repeating the rule, not from fixed levels (v0.5).** A feature created by a split is
  judged for size again when it starts, so a group nests only where the work is actually compound. A part
  that cannot be verified alone stays a task.
- **The plan lists the other places that use what a change touches.** The probe used to look only for where
  to edit, so a change to one of several places that show the same thing was graded as a one-file change and
  the others were never looked at. Now the search for other users is part of the probe at every grade and is
  recorded with the classification. At L2 and L3 it becomes the `impact` section of `requirements.json`: each
  place is changed (and has a task), checked without being changed (and has a test), or left alone (with a
  reason), and the plan check refuses a row with nothing behind it. It lives in `requirements.json` so the
  design approval covers it. The search is repeated on the written code and bound to the commit, because the
  plan's names are a guess. The runtime cannot do the search or tell whether it was thorough. It makes the
  result visible and makes each row answerable. A graph of feature dependencies kept across features was
  rejected: relations without evidence would pile up.
- **The written code is reviewed for what nothing asked for.** The independent review used to happen once,
  on the plan. A task's `scope.paths` limits where code changes and not how much is built there, so extra
  classes, layers and helpers passed every gate with their own tests. At L2 and L3 an agent that did not
  write the code now reads the diff against the requirements and the approved design before final approval.
  It reports three things only: a change nothing explains, repeated code, and unused code. A wider review
  would produce opinions the human has to referee. The runtime cannot tell who wrote the report or whether
  the reviewer was given the implementer's story. It builds the work order, so the coordinator has nothing
  to add, and it checks what it can: every changed file is listed as read, and every finding names a changed
  file and lines inside it. A review is bound to the code tree, like a test result. Each finding ends in one
  of two ways. The code is removed, which the next review confirms by not finding it again, so the agent
  never declares its own code removed. Or the human keeps it with a reason, through the same quote check as
  an approval. The reviewer does not edit code, and no agent simplifies code on its own: that would produce
  changes nobody approved. Findings live in `findings.json` with a `source` field, so the tester's findings
  can use the same outcomes later.
- **Tester findings use the same file, the same list and the same gate as code review findings.** The
  tester's `findings` used to be printed once by `hr record-agent`, so the agent that built the change decided
  whether the human heard about a defect in it. Now each one becomes an `FND-NNN` row with `source: tester`
  and the test, run and commit that found it. `verification.md` shows it under its test, and the `hr:review`
  block lists it with the code review findings. That block is the one list of all findings of the feature,
  and `review-report.md` stays as it was, because the approval request pastes the table from
  `verification.md`. Final approval is refused while any finding has no disposition. The code review rows
  keep their own refusal text. The disposition is `fixed`, accepted as a risk or not a defect. Accepting
  a risk (`hr finding accept`) and calling it not a defect (`hr finding dismiss`) are human decisions with
  the same quote check as an approval. "Fixed" is the agent's, with three checks by the runtime: the commit
  exists and descends from the commit the finding was found on, and a later clean run of the same test that
  passed re-checked the finding and no longer saw it. A test that passes its steps proves nothing about a
  defect outside them, so the tester gets the open findings in its brief and reports `present` for each,
  with an evidence file when the answer is no. The runtime cannot tell who wrote that report, as with every
  agent test. A finding reported again after a fix is a new row. A finding identical to one that is open,
  accepted or not a defect adds no row. Not done: a disposition for tester findings before `completed` at L0
  and L1, which have no final approval.
- **The floor carries a record of the owner's last decision.** The hook that keeps the agent away from
  `floor.yaml` reads the text of a command, and text cannot cover every way a shell changes a file. So the
  runtime checks the result instead of the command: `hr floor add|remove|accept` write a hash of the rules to
  `floor.seal`, and `hr classify` and the guard refuse while the file and the record disagree. Removing both
  files is caught in two ways. A feature remembers at classification that a floor was recorded, and
  `hr classify` looks for `floor.seal` in the git history. The hash covers the parsed rules, so line endings
  and comments are free. A mismatch stops every feature, because a changed file cannot say which paths it used
  to cover. A workspace that already has a `floor.yaml` needs one `hr floor accept`. Like the approvals, this
  is not a security boundary: an agent that rewrites the file and a matching record on purpose gets through.
- **`--by` works only at a terminal.** A human-only command without `--quote` used to be stopped by the
  PreToolUse hook alone, which reads the text of the command. A call the pattern did not recognise reached the
  runtime, and the runtime took `--by` on trust. Now the runtime refuses such a decision unless stdin and stdout
  are a terminal. A tool call has neither, however the command is written. The cost is that `!` with `--by`
  no longer works, because `!` runs without a terminal too. The human decides in chat, or in their own
  terminal. A change request (`hr reject`) stays open, since it only sends work back. This is still not a
  security boundary: an agent that sets out to fake a terminal or to write the state files can do it.
- **A group needs a check that crosses its features (v0.5).** Features that pass on their own can fail
  when joined. Without a required cross-feature check the split is rejected.
- **A drill has to look like a real miss.** In use, the planted items came out alike, and many were a
  number that differed from the requirement. A reviewer learns to scan tables for numbers and catches
  every plant without reviewing better. The misses that happen for real are an assumed requirement, a
  change outside the request, and a check that went missing. So a plant can now be an assumption nobody
  made, a decision credited to the wrong party, a check moved to another requirement, or a row left out.
  The runtime holds a candidate to its difficulty label instead of trusting the author: hard means a real
  row changed or removed, with the IDs to compare it against, and never an added row. A change of number
  only is accepted once per set, never as hard, and used last. The way a plant is wrong is recorded and
  not repeated in the next drills.
- **A group has its own id and holds its features.** A group used to be stored as `FEAT-NNN` beside
  its features, so eleven folders in a row gave no sign that one was the parent of ten. A human reads these
  documents by clicking through folders, so the folder tree now says it: `groups/GRP-NNN-slug/` holds the
  group overview and, under `features/`, the features it was split into. Ids are found by scanning rather
  than by a fixed path, and a number is never used by both a `FEAT-` and a `GRP-`, so the old id of a
  renamed group still resolves. The event log is not rewritten on a rename, because rewriting it would
  break the hash chain. A `renamed` event carries the old and new id.
- **Turning a group back into one feature is refused while it has features.** Before this, the
  features it had created were left without a parent group.
- **A source document is traced both ways (v0.5).** Features cite pages, non-requirements are listed as
  excluded, unread parts are listed for the human, and what the code already does is not planned again.
  Otherwise the reader cannot tell what was dropped.
- **Filler wording is a gate, not a style note (v0.5).** A word list cannot define good writing, and it
  covers only English and Korean. It is still enforced as an error because advice alone was ignored, and
  the rule and the reviewer carry the part a list cannot. Teams can extend, relax, or turn it off.
- **Red pill plants are written per feature, by an agent the coordinator cannot see (v0.5).** A fixed list
  of flawed rows becomes recognisable after a few drills, and then the human is matching phrases, not
  reviewing. A separate agent reads the feature and writes candidates that are wrong for that feature. It
  submits them to the runtime directly, they are stored unreadable at a glance, and a hook denies reading
  them, so the conversation that asks for approval cannot give a drill away. Candidates are required
  before every approval request while the mode is on, so asking for them reveals nothing.
- **The hardest drills change a real row (v0.5).** An added row is found by counting. A real row whose
  criterion, number, or dependency was changed is found only by comparing it with the requirements and
  decisions, which is the review skill the mode exists to train.
- **Every drill ends with the reason (v0.5).** Catching or giving up shows why the item was unacceptable
  and what the real value is. Difficulty adapts to the human's record. The aim is a better reviewer, not a
  score.
- **A catch made by naming many rows does not count (v0.5).** `hr approve --flag` takes any number of IDs,
  and the plant counts as caught if one of them matches, so naming every row gave a perfect catch rate
  without a better review. A catch that names more than `redpill.max_flags` rows (default 3) is recorded as
  `scattershot`: the plant is removed and the explanation is shown, but the drill is left out of the catch
  rate and the adaptive level, as a catch after a refusal is. Repeating one ID counts once. The limit changes
  what is counted, not what is allowed, because naming several rows for real reasons is a good review.
- **The record shows how much the human named, never whether they were right (v0.5).** The runtime counts
  every row named that was not the plant, on plans with a drill and without one, and counts approvals and
  the approvals that named at least one row. An approval here is an `hr approve` call at the design or final
  gate that ended in a decision: approved, or sent back because rows were named. A blind approval refused
  during a drill is not one. The output says "rows named that were not the plant", because some of them are
  real concerns. The split between drilled and clean plans is not printed: a count that rose on one plan would
  tell the agent a drill is active.
- **Turning drills off needs a reason and leaves a record (v0.5).** `hr redpill off` refuses without
  `--reason`, and the reason has to be the human's words, which the command skill asks for. Each `on`, `off`
  and change of a setting goes to `.human-rights/redpill-log.jsonl` and, when a feature is active, to its
  event log as `drill_settings_changed`, like a floor change. The workspace log is separate because the
  settings belong to the workspace and no feature has to be active, and the hook denies the agent's writes to
  it. Status and metrics show how long drills were off with each reason, and how many approvals were decided
  while drills could not run (drills off, or a gate outside `redpill.gates`).
- **A weaker setting is recorded like turning drills off (v0.5).** A lower frequency, an easier difficulty, a
  narrower list of gates, and a higher `max_flags` weaken the drill the same way, so every change of a
  setting is logged with what it changed from and to. Only `off` needs a reason. `hr init --redpill` is logged
  as set through `hr init`, because it has no human decision behind it.
- **A hand edit of `redpill.enabled` is not detected (v0.5).** `floor.yaml` has a seal because the floor is
  one file the owner changes through one command. `config.yaml` holds every setting and is edited by hand by
  design, so a seal would flag every edit. The log therefore records the decisions made through `hr`, and
  an edit of the file goes unseen. The agent is told not to edit `config.yaml`, and nothing in the hook
  stops it.
- **Stdlib-only runtime, Python 3.8+.** There is nothing to install for gates to work; `jsonschema` is an
  optional extra.

## Phase 3 choices

- **Conservative conflict detection.** A task runs in parallel only with a declared footprint. Unknown
  paths, overlapping paths (directory or glob prefixes count), a provide/consume or provide/provide
  contract pair, or a shared resource all serialize it. A wrongly serialized task costs minutes; a
  wrongly parallelized one costs a broken integration.
- **Worktrees outside the repo** (`<repo>.hr-worktrees/` by default). Nested worktrees would be picked
  up by test runners, linters, and file watchers in the main checkout.
- **Dependencies must be merged, not just verified.** A dependent task's worktree starts from the
  integration branch, so its dependencies have to be there first. That also makes dependent merges
  sequential by construction.
- **Worktree evidence never counts for integration.** It is bound to the worktree's code version. The
  merged tree is a new version, and the full plan re-runs on it, so final verification always runs on the exact integrated code.
- **Test concurrency is opt-in** (`parallel_safe: true`). Most suites assume they own ports, temp dirs,
  and databases. A run whose code changed mid-execution is recorded as `error`.
- **Workers never touch state.** `hr-task-worker` only edits and commits inside its worktree. The
  coordinator verifies, records, and merges, so `state.json` keeps a single writer.
- **Lock heartbeat.** The state lock is refreshed every 5 s and treated as stale after 30 s without a
  heartbeat. Before this, a test run longer than 120 s could have its lock taken over.
- **Metrics the runtime can't observe are recorded explicitly** (`hr metrics record`): tokens, review
  minutes, escaped defects, intent mismatches, unnecessary questions. Everything else comes from the event log.
- **An escaped defect or intent mismatch records whether it was visible at approval.** A bug that appears
  only after a later feature is built on the approved one, or a need that changed after approval, could not
  have been caught by looking at what the human was shown, so no drill can lower that count. With counts
  this small, two or three such records can hide the effect of the drills. `metrics record` requires
  `--visible-at-approval yes|no` for those two kinds and refuses it for the others. The answer is required
  because an optional flag would be left off and every record would stay unknown. It comes from the human,
  asked every time: the agent could only guess, and neither the code nor the documents show what the human
  saw at approval. `hr metrics` reports yes, no and unknown separately, and only yes counts as a review miss.
  Records entered before this change have no answer and show as unknown. They are not counted as yes or no,
  because there is no way to tell which they were. The answer is stored on the `metric_recorded` event as
  `visible_at_approval`, so later work can select the records that count.
- **Template packs are hash-tracked.** Locally customized templates are never overwritten without `--force`.

## Rows to read closely (`hr:focus`)

- **The list is built from the rendered tables, not from the plan files.** A red pill plant changes, adds
  or removes rows in the rendered tables only. A list built from `requirements.json` and `task-graph.json`
  would disagree with the planted table and point at the plant, or hide a planted high-risk row that a
  careful reader should see. So `render()` fills the focus block last: it reads the task and decision
  blocks as they stand in the file after `redpill.inject`, and maps the localized labels back through the
  same value tables that wrote them. The list reads no drill data. A test removes the plant's metadata and
  checks that the file does not change.
- **It lists, it does not judge.** Each line gives the ID and why the row is listed. No line says a row is
  wrong. Routing flags are listed with the question "what does approving this let happen?", because the
  runtime knows a flag is set but not what the approval permits.
- **Capped at 7, highest risk first** (`docs.focus_max`): flags, answers that differ from the user's,
  high-risk tasks, high-risk assumptions, decisions made by someone else, medium-risk assumptions. A longer
  list is read like the tables it came from, so the rest is counted, not listed.
- **Optional in templates.** `check_docs` does not require the block, so a workspace that still has the old
  `overview.md` template keeps rendering.
- **Left out for now:** extra final-gate items (a result that passed in a weaker environment, an accepted
  review finding), and the exact effect of an `irreversible_external` flag (recipient, amount, record).
  Both need data the plan does not record yet.

## Size of the change (`hr:size`)

- **The runtime counts, the agent never types.** `hr render` fills the block from `git diff` between
  `state.git.base_sha` and the commit under approval, and `hr change-size` prints the same text. A number the agent
  typed could be rounded down. The block is optional in templates, so `check_docs` does not require it.
- **Where it shows.** The `hr:size` block is in `overview.md` (the first thing the approver reads at final) and
  in the L0 and L1 completion summary. `verification.md` renders it too if its template has the block, but the
  shipped template does not, so the numbers appear once. The block is not one of the blocks a red pill plant
  touches, and it is not read by `focus_block`.
- **Test files and lock files get their own rows.** Test lines are shown beside code lines, as the issue asks.
  A lock file can change thousands of lines for one new dependency, so it is a third row instead of code.
- **New dependencies are names, not versions.** A name in a changed manifest at the approved commit and not at
  the starting commit is new. Readers exist for the manifests of Python, JavaScript, Go, Rust, Java and Kotlin,
  .NET, PHP and Ruby. A matching file with no reader is reported as changed and not read, never as no
  dependency. Lock files add a count of newly locked packages.
- **Patterns are config keys with defaults.** `size.test_patterns`, `size.manifests` and `size.lockfiles` hold the
  defaults for those ecosystems. A key you set replaces its list, so a team that does not want Rust's `tests/`
  directory counted as tests can say so. The matcher is a small glob (`**/` for any directories; a pattern with
  no `/` matches the file name) so one list works on every platform.
- **Per task, commits first, paths second.** Each task is recorded by `verified_evidence.commit_sha`, and a
  worktree task also has the commit its branch started from. A worktree task is counted from that start to its
  verified commit. A task on the integration branch is counted from the nearest earlier recorded commit (the
  feature's start, another task's verified commit, or a worktree merge) to its own. If the task is not verified,
  its commit is not in the current history, or the diff fails, the row uses the files of the whole diff that match
  `scope.paths`, and the last column says which. The path fallback cannot see changes outside the paths, and
  two tasks in one file are counted twice. The row "Not in any task" shows what the diff changed outside every task's files.
- **Uncommitted work counts at L0 and L1.** The small-change flow may not commit, and a size of zero would be
  wrong. The count then runs to the working tree and says so. At L2 and L3 the gates already require committed code.
- **The plan states no expected size.** The issue asks whether a result several times larger than planned should be
  marked. Left out for now: an estimate in the plan would be a number the agent types, and the one it would be
  compared against. The count shows what was built, and the reviewer decides whether it is too much. It can be
  revisited once a few features show how far the counts differ from what people expect.
- **Left out:** renames (a rename is one file deleted and one added), the size of generated code that is
  not a lock file (add it to `size.lockfiles`), and a size in `hr metrics`.

## Red pill mode (review-vigilance drills)

- **The plant lives only in rendered review tables** (`overview.md`, `verification.md`). Plan JSON and
  `design.md` never contain it, so it can't be executed or merged, and approval hashes ignore it.
  Generated `hr:*` blocks are now excluded from the `design.md` hash. Before this, re-rendering task
  statuses after approval would have invalidated the design approval.
- **The runtime rolls, not the agent.** The roll uses `random.SystemRandom` once per entry into an
  approval state. A change request ends the drill, and resubmitting rolls again.
- **Catching it is a human action** (`hr flag`, hook-guarded, like approve). Flagging a real item gets
  the same neutral reply and is recorded as a review concern, so the drill can't be probed by guessing.
- **Plants come from a built-in catalog parameterized with the feature's own IDs, requirements, and
  modules.** They are not LLM-generated, so they stay plausible, deterministic in kind, and impossible for
  the agent to tone down.
- **Pointing at the plant is the review (v0.4).** A chat message that names or describes the planted row
  catches it and approves in the same step. Pointing at a real row is also a review: it is recorded as a
  concern and blocks that approval until the agent addresses it. So engaging with the material is never
  scolded, and only a blind "approved" is.
- **Toggle and frequency are human decisions.** `redpill on/off/reveal` are hook-guarded and the agent may not
  edit `config.yaml` to loosen it. `redpill status` never reveals whether a drill is active.
- **The event log records a drill only when it ends.** Planting writes no event, because `hr log` and
  `events.jsonl` are readable and an event at that moment would announce the drill. The closing event
  (`redpill_ended`, `redpill_caught`, `redpill_revealed`) carries `planted_at`, so the log still shows
  when the drill started. `hr-redpill-author` runs before every approval request while the mode is on, so
  seeing it run says nothing about whether a drill fired.
- **The floor is its own file, and the hook protects it.** The router lets the model score the axes, so a risky
  change scored low goes through ungated. The owner lists paths with a minimum level, applied in code after
  scoring. The list is not in `config.yaml` because the agent edits that file freely and could delete a rule
  that binds it. `.human-rights/` is excluded from every diff, so `floor.yaml` never counts as a change to
  gate, and the PreToolUse hook denies the agent's writes to it. Changes go through `hr floor add|remove`,
  which needs the human's quote. Declared paths decide the grade at classification, before any file exists.
  The real diff is checked at every later transition, because a declaration is an estimate too.

## Checking that each new part is needed

- **The check runs on the plan, before any code exists.** The code review after the work is the counterpart.
  The planning guide already says the default is the smallest safe change to the existing structure, and
  nothing enforced it. A plan that adds a layer nobody asked for costs the human a review of the layer, and
  the tasks and tests built on it.
- **`design.md` lists what the design introduces.** Each new module, layer or dependency has the
  requirement behind it, the existing thing in the repository that was considered, and why it was not
  used. "Nothing new" is a valid answer, because most changes should introduce nothing.
- **`hr doc-check` requires the section at L2 and L3, and finds it by a marker line.** The section is found
  by the line `<!-- hr:introduces -->`, not by its heading, so it works in any language and with a
  translated or renamed heading. It is not a generated `hr:*` block: those are left out of the approval
  hash, and this text is what the approver is approving. It must be non-empty, and the placeholder check
  rejects an unfilled template. The runtime does not judge whether the reasons are good. The reviewer does.
- **Old workspaces fail with a fix hint.** A `design.md` without the marker gets one error that says what
  to add and where the template is. Nothing is rewritten for the user. L0, L1 and groups are not checked.
- **`hr-plan-reviewer` has a twelfth axis, Need.** The report has no fixed list of axes that the runtime
  validates, so the change is the agent prompt and the docs. A task or new part that nothing requires, with
  no reason the existing code falls short, is a hard fail in the reviewer's verdict.
- **A task with no requirement is refused at L2 and L3.** `plan-check` turns the warning into a hard fail
  there, because those levels have a design gate and a human reads each task. At L0 and L1 it stays a
  warning: small changes often have one task and one sentence of intent.

## The review page (`hr view`)

- **The review goes back through chat, not through a server.** The page builds a block of text. The human pastes
  it into chat, and `hr review-submit` reads it from their latest captured message. A local server (`hr serve`)
  would receive comments without the paste, but then something else has to show that a human sent them, and a
  button that approves lets anything that can reach the button approve. The paste costs one action and keeps the
  one trust path the runtime already has: words in the human's latest message, sent after the gate opened.
- **The block has a language-neutral frame.** The first line (`[hrs review FEAT-001 plan:3fa9c21b]`), the IDs and the
  hash never change. The verdict line and the part names follow `docs.language`, and `hr review-submit` reads
  every language, so a page opened before the language was changed still works. A line that does not parse is an
  error, so no comment is dropped without the human hearing of it.
- **Comments go through the functions chat already uses.** Each distinct ID is recorded by `redpill.flag`, the
  function behind `hr flag` and `hr approve --flag`. So naming the planted row is a catch, `redpill.max_flags`
  counts the IDs of one review, and any other ID is a review concern. The verdict then goes through `hr approve`
  or `hr reject`. The only change to shared code is that a flag can carry its own note.
- **The plan hash covers the plan files and, at final approval, the code tree.** It never reads the plant. A
  review for another plan is refused with the current hash, and nothing is recorded.
- **The graph and the outline are built from one view that already holds the plant.** Every table block is produced
  by the function `hr render` uses and passed through `redpill.inject`. The page parses those tables back into
  rows. A planted row is therefore a node like any other, in the graph and in the outline, and a row that was left
  out is in neither. No page field, ID pattern, class, ordering or coordinate comes from drill data.
- **A row with no links in the plan files gets no links the others lack.** A planted task has no `requirement_ids`,
  and a planted test has no `task_ids`. So tests hang under the requirements named in the rendered table, and not
  under tasks. A task takes the requirements from the plan files, or, when the row exists only in the table, the
  requirements of the tasks it depends on. Where the page shows what a test covers or what a task waits for, it
  says so from the table cells.
- **Gaps are counted from the plan files, and the rows to read closely from the rendered tables.** A must
  requirement no test covers comes from `plan_check`'s coverage, and a task with no requirement from the task
  graph. A plant cannot create one or hide one. Decisions not made by the user and assumptions at medium or high
  risk come from the rendered decision table, as in the `hr:focus` block, so a planted row is marked like a real
  one. The top of the page parses the output of `focus_block`.
- **An added row carries the fields a task or test has, and the page shows them for every row.** A task shows the
  change boundary, the acceptance criteria, the human review setting, the risk and what it waits for. A test
  has its type, its command or procedure, its pass criterion, what it covers and, for agent and human tests,
  its steps. The node data of the page holds all of them, and the sheet shows the ones a reader judges. They come from the plan files for a real row and from the plant for an added one, so the page
  has one rule and no row is the exception. The runtime refuses an added task without `scope`, `acceptance` and
  `human_review`, and an added test without `type` and `command`. The builtin lists supply them, and the
  author's instructions require them. A changed row keeps the real row's fields, and the card shows the
  changed one. A row that was left out has no card.
- **An added test is a script test.** The steps of an agent or human test live in the steps table, and the plant
  injects one row into one table. An added agent test would need steps in the card that the rendered steps
  table does not have, and the page would then disagree with the table. A candidate that adds an agent or
  human test is refused for that reason.
- **Tester findings sit on their test, and only on a test the table shows.** They come from `findings.json`, which
  no plant touches, and appear as a field of the test's card and as rows of the findings table. A finding with
  no disposition marks its test as a gap. The findings of a test that was left out of the table are left out of
  the page too, so they cannot name the row the table lacks.
- **No "changed since the last review" diff.** A diff built from the real plan or from the rendered view would
  show an added or altered row as different from its neighbours. That is the one thing a red pill drill hides.
  It is deferred for that reason. The looked-at marks, the filters and the progress count treat every node
  alike, so a planted row has the same defaults, counts and node type as a real one.
- **The graph is drawn as SVG by the runtime, not by React Flow or Mermaid.** There is no build step, no vendored
  bundle, the plugin stays stdlib-only, and the file works offline from `file://`. The layout is computed in Python
  (columns for feature, requirement, task and test, a barycenter pass to order each column) and the page only pans,
  zooms and highlights. Mermaid blocks in `design.md` and task documents are shown as source.
- **The page is one reading sheet, and the graph is its second view.** The reader leaves an agent running and comes
  back with a few minutes. A tree with a window per node asks them to hunt, and a modal hides the rest of the plan
  while they read one row. The sheet is ordered by the questions they ask (what is built, what was decided for them,
  how we know it is done, where it is risky, what is new), shows only the rows that need a judgment, and puts the
  evidence under each row. The graph stays for structure, one link away, and a click on a node returns to its row.
  There is no modal and no outline.
- **Which rows open and which fold is a rule on the rendered rows.** A decision is open unless the user made it. A
  requirement is open when no test covers it, or when a task in the rows to read closely serves it. A task is open
  when its rendered risk is high. Everything else folds into one line with its IDs. The counts are the open rows
  and the folded requirements, as in the design. The rules read nothing but the rows that were rendered, so a planted
  row is open or folded exactly as a real one would be.
- **A second review shows what changed in the plan files, plus three rows drawn at random.** Carrying the first
  review's "looks fine" marks over would leave a planted row as the only unmarked row. So the rows to look at again
  are the rows whose record in the plan files changed since the previous request, and `RECHECK` (3) others drawn with
  a seed from the plan hash. A planted row takes one of the three places when a drill is on, so the number of rows
  never depends on the drill. A plant is in no plan file, so it is never in the changed rows, and it never appears in
  the before and after of a comment either. The text before is recorded when the review is submitted, from the plan
  files, and the text after is read from them now.
- **What the agent changed is recorded by the agent, shown by the runtime.** `hr review-submit` writes a round with
  each comment and the text of its row at that moment. The agent answers a comment with `hr review-respond <ID>
  --changed "..."`. The file is protected from direct writes by the guard hook, so a comment shown as the human's is
  one the human made. A comment on the planted row is a catch and is not kept in the round.
- **Finding decisions go to chat, in the human's words.** The actions on a finding (keep, remove, accept as a risk,
  not a defect, fix) are marks on the page. They are listed under the verdict line of the copied text, after the block
  the parser reads, so the agent sees them in the human's message and records them with `hr finding ...` and a quote.
- **A group gets one lane per feature.** The lanes close, and only the feature at a gate starts open, so a group of ten
  features stays quick. The features of a group are read-only on the group's page. Their comments belong to the
  feature's own page, because a pasted block names one feature and one gate.
- **The page is git-ignored.** `hr init` writes `**/review.html` into `.human-rights/.gitignore`, and every `hr`
  run adds the rule to an older workspace, as it does for the other ignored paths.

## Fail first, and test files bound to the test (issues 9 and 8)

The premise: once a human approves a plan, the implementation must do what was approved. The weakest link was the
test code. A command test passed on exit code 0, with nothing to show the test could fail, and the code the
command ran was bound to nothing, so an assertion could be weakened after it passed.

- **At L2 and L3 a command test of new behaviour fails before the change, by default.** The issue left open
  whether `fail_first` is the default or opt-in. The owner chose the default. Tests of type `regression` and `static` are exempt, since they are expected to pass before the
  change. Any other test opts out with `fail_first: false` and a stated `fail_first_reason`, and the reason is
  rendered next to the test so the human reads it at the design gate. An explicit `fail_first: true` is honoured
  on any type.
- **The run before the change uses the current test files on the starting commit.** `hr verify` makes a
  temporary git worktree of `state.git.base_sha`, copies in the files `test_files` names from the current tree,
  runs the command and removes the worktree. The working tree is never touched. The result is stored beside the
  other runs, as `base_runs` in `test-results.json`, and not among `runs`, so no existing reader of `runs`
  treats a run of old code as a result for the current code. A pass counts only when a failing base run exists
  for the same command and the same test files, at a different code state.
- **An error before the change counts as failing, and is shown as one.** A test of code that does not exist yet
  usually fails by importing it. The owner accepted that, and wanted the two told apart: "failed before: error"
  and "failed before: assertion/failure". Only pytest is told apart by exit code (1 is a failed test, 2, 3, 4
  and 5 are usage, collection or no tests). For any other runner the exit code is recorded and shown as it is,
  because a guess would be wrong for some of them.
- **A test that passes before the change is not evidence, and the human decides what it is.** It is a regression
  test (re-typed, which is a plan change that invalidates the design approval as usual), or it does not test the
  change (the test is fixed). `hr base-pass` records that decision with the human's quote, like the other chat
  decisions. The record does not make the test count. Only a failing base run does.
- **The base run is not a clean environment.** The temporary worktree has the committed files of the starting
  commit and the test files. A dependency that lives only in the working tree (an installed virtualenv,
  `node_modules`) is missing, and the run then fails as an error. That is recorded, and the log shows why, but it
  is weak evidence. It is left for the reader of the log, and noted in the planning guide.
- **A test names the files that decide its result (`test_files`).** Plan-check requires it for every command
  test at L2 and L3, including regression and static ones. Paths and globs are allowed, a directory means every
  file under it, and a path outside the repository is refused.
- **The lock is taken at the failing base run, not at the first pass.** The plan was to record the hashes when a
  test first passes, and for a fail-first test after its failing base run. The runtime locks a fail-first test at
  the failing base run itself. The common way around the check is to fail first, then edit the test until it
  passes, and a lock taken at the pass would record the edited test. A test that need not fail first is locked
  at its first clean pass. Each lock keeps the hash and a copy of every file, under `logs/locks/`, so the diff can
  be shown.
- **The design approval is not re-opened when a test file changes.** The owner leaves agents running without
  watching, and a design re-approval after every test fix would stop them at each one. The change is surfaced at final
  approval instead: the result goes stale as for any change, the test is listed under "Tests changed after they
  were locked" with the diff of each file since the lock, and the approval is refused until the human accepts
  each change in chat (`hr test-change accept`, quote required, denied by the hook without one) or the file is
  put back. Accepting locks the test again at the new content. A file that was absent at the lock and appears
  under a named path counts as a change.
- **The lock does not keep a changed test from running.** A weakened test still runs, and its result still goes
  stale as usual. The lock only makes sure a human sees the change before the final approval.
- **Only the named files are bound.** A helper, fixture, `conftest.py` or test data that the test imports can
  change without a trace, and a test run by an agent or a human has no file to bind. This is stated in the
  planning and integration guides. Binding the transitive imports would need a language-specific analysis, and a
  wrong one would give a false sense of cover.
- **Where it shows.** The results table has one more column at L2 and L3, "Fail first, test files": whether the
  test must fail first and what happened, or why it is exempt, and the files. The new block `hr:test-changes`
  in `verification.md` and `overview.md` holds the diffs. Both blocks are optional in templates, as the other
  generated blocks are, and the block is not one a red pill plant touches. A planted test row gets the same extra
  cell, taken from a real row in the same state, so it is not the one row without it.
- **Left out:** running the base run in a clean checkout with the dependencies installed, a base run for agent
  and human tests, and a guess at which helper files a test depends on.

## A hotfix defers review instead of skipping it (issue 28)

The premise: an urgent fix is when an unread approval does the most damage, and when a human is most likely to turn
drills off. Skipping the gate is the wrong fix, so the review moves to after the change, with a deadline. The owner
answered the three open questions of the issue.

- **Only the approval gates are deferred.** The design approval and the final approval. The owner chose this
  over deferring more. The plan check, the open questions, the floor check, the tests at the grade's strictness,
  the second impact search, the review of the written code and its findings all stay before the change. `design.md`
  is still required before `executing`, and the documents are still rendered and checked for filler wording when the
  feature enters `executing` and `ready_to_merge`, so the later review reads the same material.
- **Red pill drills do not run on a deferred review.** The owner chose to turn drills off for it: a drill that
  blocks a late-night hotfix is what pushes people to turn drills off everywhere. It is enforced in code. A hotfix
  never enters `awaiting_design_approval` or `awaiting_final_approval`, where drills are planted, and
  `on_enter_state` plants nothing for an open hotfix as well. The deferred approvals are recorded as made without a
  drill, and `hr metrics` counts them.
- **The exemption is not a general way around drills.** `hr hotfix start` is a human decision like the others the
  guard hook protects: it needs `--quote`, and the quote is the reason, in the human's own words (at least 10
  characters). It is refused once the design is at the gate, so a drill that is already planted cannot be dodged. It
  needs a feature classified at a grade with a gate to defer, and it cannot be undone. The message that declared the
  hotfix cannot also approve it. Every hotfix and every review without a drill is in `hr metrics`, so a team that
  uses it as a habit sees the number.
- **The path is the normal one without the two waits.** `planning -> executing` skips the design approval check and
  `integrating -> ready_to_merge` skips the final approval check. Nothing else in the guards changes. The feature
  does not reach `completed` until the review is done, so it stays at `ready_to_merge`, where it can be merged, as an
  unreviewed hotfix.
- **The review reuses the approvals.** `hr hotfix review design|final` calls the same functions as `hr approve`
  with the state check and the drill check off. The records carry `deferred: true`. The design approval is bound to
  the plan files and the final approval to the code tree, and the final one still needs every test passing on the
  current code, the locked test files accepted and every finding decided. A review is possible while the change is
  being made for the design, and only at `ready_to_merge` for the final. A change after the review invalidates an
  approval as usual.
- **The deadline starts when the change is ready to merge,** not when the hotfix is declared. Work in progress is
  not unreviewed code. It is `hotfix.review_within_hours`, 24 by default, copied into the record at the
  declaration, so a later config change does not move the deadline. It is set once: rework does not restart it.
- **When it passes,** `hr new` and `hr start` refuse until the overdue hotfix is reviewed, and `hr status` marks it
  `OVERDUE` in the feature and in every other feature's status. Features already running are not stopped. The runtime
  cannot stop a merge, so this is the pressure it has.
- **A hotfix that is cancelled or failed is no longer open.** The runtime does not know whether its code was merged.
  `hr metrics` counts it as dropped. Left out: a hotfix that is abandoned after its change was merged.
- **Left out:** a way to withdraw a hotfix and take the normal path, a limit on the number of hotfixes, and a record
  of what was reviewed beyond the approvals themselves. A problem found in the review is fixed as rework in the same
  feature.

## A pass in a weaker environment than planned (issue 10)

The premise: a test meant for hardware that passed in a simulator looked the same as one that passed on the
hardware. The result says what was checked and where. This is the same idea as `stale` and `not_run`.

- **Environments are named from a short list the owner sets in the config.** The issue left open a list against
  free text with a yes/no field. The owner chose the list: `verification.environments`, ordered, strongest first,
  for example `[hardware, staging, sim]`. A name that is not on the list cannot be compared, so plan-check
  refuses it, and refuses a test with no `environment` while a list is set. Without a list nothing changes and
  `environment` stays a free-text note, which keeps every existing plan valid.
- **A test names its target, a run states where it ran.** The target is the test's `environment`. A run keeps
  its `environment` (already recorded). `hr verify --env` and `hr record-manual --env` must name an entry of the
  list when a test names an environment, so the default of `local` or `manual` cannot stand in for the target by
  accident. An agent's report names it in `environment`. The tester may name any entry, and the brief says to
  state the one actually used.
- **A different environment is a different status: `passed_in_substitute`.** It is not `passed`. The check
  compares the run with the test's current target, so a target changed in the plan after a run does not carry
  an old pass over. A run records the list in force (`environments`) and the target (`target_environment`), and
  only runs recorded under a list are compared. A run in a stronger environment than the target is also a
  substitute: the owner decided "differs", not "weaker", and the order of the list is for the reader.
- **At L0 and L1 a substitute pass counts as verified.** The issue left it open. The owner chose that it counts,
  shown with both environments. At L2 and L3 it also counts for the task and state gates, so a feature can
  reach final approval, and the refusal is at final approval only.
- **At L2 and L3 final approval waits for each one.** It is refused until the human accepts each substitute
  pass in chat as a disclosed gap (`hr substitute accept <TEST> --quote`, denied by the hook without a quote,
  like `test-change accept` and `base-pass`), or the test runs again in its target environment. An acceptance
  covers one run: a later run in the substitute environment, even of the same test, is asked about again. The
  final approval record keeps the list of substitute passes with both environments.
- **Where it shows.** No new column. The result cell of a substitute row says `pass in a substitute environment
  (planned: hardware, ran in: sim)`, and `gap accepted by <who>` once accepted, so `view._result_rows` still
  reads six or seven cells. The new block `hr:substitutes` in `verification.md` and `overview.md` lists them
  apart from the passes. A red pill plant takes no part in the block. A planted passing row copies the result
  cell of a real substitute row in about the share they have, so it is not the one plain pass among flagged ones.
- **Left out:** an environment per run of a group, a ranking that lets a stronger environment stand in for a
  weaker one, and a check that the command a script test runs really targets the environment `--env` names. The
  runtime takes the stated environment as given, as it takes `--by`.

## Measuring how often the model scores too low

The floor covers the paths the owner named. The rest of the L0 and L1 decisions were never read unless
something had already gone wrong, so nothing measured under-grading there. The sample asks the human about a
few of them. The choices below are the owner's.

- **About one in N ungated decisions is picked, N set in `config.yaml` (`grading_sample.one_in`, default 20).**
  `0` turns it off. The pick is a roll in code, `random.SystemRandom`, once per feature, the first time
  `hr classify` leaves it at L0 or L1. Classifying again does not roll again, and going up to L2 and back to
  L1 keeps the first roll. A feature graded L2 or L3 when it completes is not asked.
- **The model does not learn the pick before it scores and cannot re-roll it.** The roll is written to
  `.internal/grading-sample.json`, which the guard hook denies the agent to read or write, like the red pill
  files. No event is written, and `classify`, `status`, `log` and `metrics` print nothing about it, until the
  feature completes. A feature that was picked and one that was not look the same until then.
- **The sampled decisions are collected and asked later.** At completion the runtime keeps the six scores with
  their evidence and the diff of the change (L0 and L1 work may be uncommitted, so the text is stored then, not
  computed later), and writes `grading_sampled`. The human sees them in `hr status` and in the next-decision
  line of the next gate (`next_human_decision`), so the work is not interrupted.
- **The human answers one question: would you have wanted a gate here?** `hr sample show <id>` prints the scores
  next to the diff. `hr sample answer <id> yes|no --quote` is a human-only chat decision, denied by
  `approval_guard.py` without a quote, and the quote must come from a message sent after the decision was
  ready. The answer is final and is logged as `grading_sample_answered` with the quote.
- **A "yes" is counted as a measured under-grade and does nothing else.** It does not raise the level of
  similar changes. `hr metrics` reports it with the sample size (`2 of 9 sampled ungated decisions`, and a note
  while fewer than 20 are answered), per feature and for the workspace. The rate is computed from the event
  log, not from the hidden file.
- **Left out:** how small N can be before the rate means anything is not settled. The 20-answer note is a
  guess to keep a small sample reading as small, not a statistical threshold. A hand edit of
  `grading_sample.one_in` is not detected, as for `redpill.enabled`. Deleting `grading-sample.json` would
  allow a new roll, and the hook is the only guard. Each feature is its own decision, so an agent that opens
  many small features is sampled at the same rate per feature.

- **Red pill drills lean toward the kinds the human has missed for real (#4).** `metrics record` takes
  `--category`, one of the drill categories, for `escaped_defect` and `intent_mismatch`. It is required when the
  record is visible at approval (`yes`), because a problem that could not be seen in review cannot become a plant
  that can be caught in review, and only those records count. A record that was not visible, or has no category
  (entered before this change), is not counted. The category is the agent's reading of what the human described,
  so unlike visibility it may be asked about but is not left to the human alone. The weight only changes the
  draw among the candidates that are already allowed: the agent still writes them from the state of the feature,
  and the runtime still drops the categories and ways of being wrong used in the last drills before it draws, so
  the no-repeat rule is applied first and the tilt never overrides it. With `k` records in a category and `n` in
  all (each record counts once, whatever its value), the weight of the category is `1 + 3k / (n + 10)` and every
  other category has 1. One record gives 1.27 against 1, so it moves a choice between two candidates from 50% to
  56% and cannot decide the next ten drills. The weight is bounded below 4, so even a long run of the same miss
  leaves other kinds at one in five or more. The prior of 10 is what keeps few records small. With no records
  the draw is the old uniform one. The brief for `hr-redpill-author` lists the kinds with their counts, most
  often first, and asks for more candidates of them where the feature supports one and for the other
  categories to be kept, so the set does not show which kinds are favoured. Nothing else shows the weights:
  `hr redpill status`, `hr metrics` and the review page say nothing about them, and the brief is read only by
  the coordinator, like the lists of recent categories it already holds. **Left out:** the built-in catalog
  (`redpill.author: builtin`) and the fallback when no candidate fits are not tilted, to keep the
  change small: they have few kinds, and the agent-written pool is where the kinds of flaw vary. A recorded kind
  that no candidate in the pool has simply has no effect.


## What an integration test connects to for real (issue 12)

- **A test labelled `integration` can replace everything with mocks and still pass.** The human who approves the
  plan could not see that. An `integration` or `e2e` test now states `real` (what it connects to for real, for
  example `postgres`, `http`) and `replaced` (what it replaces, for example `payment provider`).
- **The lists are a claim by the plan's author, and the runtime does not check them.** This is the owner's choice.
  The value is that the claim is visible and approved. A check the runtime could write (look for mock libraries,
  patched modules, a fake server) would be wrong for some language or framework, and a wrong check gives false
  comfort. So the lists are shown, not verified, and the planning guide says so.
- **Plan-check refuses an integration or e2e test at L2 and L3 that states neither list.** A key that is present
  counts as stated, and an empty list is a statement ("nothing is replaced"). A value that is not a list of names
  is refused too. L0 and L1 do not require it, and show the lists when a test has them.
- **Where it shows.** The lists go under the pass criteria in the same cell of the results table, as
  "Real: ... · Replaced: ...", so the table keeps its six or seven columns and the human approves them with
  the criteria. A list the test leaves out reads "not stated". The review page shows the line on the test's
  card, next to the pass criteria, and in the reading sheet after the criterion.
- **Red pill.** A planted test row is built into the same cell. A built-in planted integration test copies the
  line of a real integration or e2e test that states one, so it is not the row without. An added test from the
  agent author must carry `real` and `replaced` at L2 and L3, and the runtime refuses the candidate without
  them. A planted change to `pass_criteria` keeps the line under the criteria, because the lists are a separate
  claim and dropping them would mark the row.
- **Left out:** any check of the claim. The lists are not compared with the test's command, its imports or the
  environment it runs in.

- **The tester covers backends and desktop apps by guidance, not by new runtime (#13).** `hr-tester` and the
  planning guide described agent tests as browser work, so a plan rarely held one for a service or a desktop
  app. A backend test calls the running service from outside and checks the state that results (the record
  exists, a failed request leaves nothing behind, a repeated request creates no second record), because a
  response alone proves none of them. A desktop test drives the app through the accessibility tree where
  there is one, and takes a screenshot where the result is visual. The evidence rule is unchanged: one file
  per step, taken when the result is visible; for a backend step, the response and the query output. The
  tester still edits no code and runs no `hr`.
- **No desktop tool is named as the required one (#13).** None has been tried on Windows yet. The guidance
  names the platform accessibility APIs as examples only (Windows UI Automation, macOS Accessibility, AT-SPI
  on Linux), and says a tool must be tried on the target OS before a plan relies on it. A plan names its tool
  and the OS in `environment`. Once one has been tried, it can be named here and in the planning guide.

## Behaviour before and after the change (issue 55)

The premise: a green suite shows that assertions passed, not what changed in how the system behaves and what stayed
identical. For a chosen command test, the human reads the output and exit code at the starting commit next to
those of the current code, without reading the code.

- **Default chosen for now (open question in the issue): nondeterministic parts are replaced by fixed
  normalizers, and the repo may add regexes.** Before comparing, these become placeholders: ISO-8601 and common
  date-times (`<TIME>`), UUIDs (`<UUID>`), durations like `0.123s` (`<DURATION>`), localhost ports
  (`localhost:<PORT>`), and memory addresses like `0x7f3a9c1d2b40` (`<ADDR>`). One more is added because
  without it almost every traceback differs: the directory the test ran in, the temporary base worktree or the
  repository, becomes `<ROOT>`. A repo adds regexes under `verification.compare_normalize` in `config.yaml`, each
  replaced by `<CUSTOM-n>`; an invalid one stops `hr verify` before anything runs. The rendered block lists
  every normalizer in force and, per test, how many parts each replaced. Normalizing can hide a real change (a
  timestamp format that changed is also `<TIME>`), so what was masked is shown, not applied silently.
- **Default chosen for now (open question in the issue): the base worktree of `fidelity.py` is reused.** A test
  that is fail-first and `compare_base` has one base run, and its output is the "before". Nothing runs at the base
  twice. A test that is `compare_base` and need not fail first gets that same base run, recorded in `base_runs`,
  but is not locked by it: the lock at a failing base run belongs to fail-first tests only (the lock keeps its
  meaning, "first pass" for the others). `fidelity.py` gains two small functions, `keep_output` (the raw output
  of a base run is written next to its log) and `base_output` (what a test printed at the base, or why there is
  none); the comparison lives in `runtime/verification/behaviour.py`.
- **Scope: command tests only.** The comparison covers the merged standard output and error of the command (the
  runner merges them) and the exit code. Agent steps and screenshots are left out, and plan-check refuses
  `compare_base` on an agent or human test, so a plan never promises a comparison nobody makes.
- **A delta is expected or not, and the plan says which.** "Highlighting unexpected deltas" needs a definition
  of expected. A test may set `compare_expect` to `same` or `changed`, and a `regression` test expects `same`
  without it. A delta the other way (a regression test whose output changed, a test planned to change whose
  output is identical) is marked **unexpected** in the block, on the review page and in `hr verify`. Other tests
  state no expectation and are not marked. The mark asks the human to look. It blocks nothing: the comparison
  is evidence next to the passes, not a gate, because the commands whose output is stable enough to compare are
  chosen by the plan's author. (This field is an addition to the issue; listed as an open question.)
- **A run records the comparison, the block reads the latest run.** The run gets `compare` (state `changed`,
  `preserved` or `unavailable`, exit codes, line counts, hashes, replacement counts) and the normalized outputs go
  to `evidence/<TEST-ID>/before.txt` and `after.txt`. The block shows the diff from those files, and shows no
  diff when their hashes do not match the record. A test with no run on the current code is listed under "Not
  compared", as is one whose base run could not be made, with the reason.
- **Where it shows.** A new block `hr:behaviour` ("Changed behaviour / Preserved behaviour") in `verification.md`
  and `overview.md` (a heading and markers in the templates in English and Korean; a document made before this
  change has no markers and is left alone), and a section of the review page at final approval, a table with a
  row per compared test and a total. Nothing else changes, so the results table keeps its six or seven columns
  and `view._result_rows` still reads it.
- **Red pill.** The block takes no plants, like `hr:test-changes` and `hr:substitutes`. It is not in
  `redpill.BLOCK_FILES`, so `redpill.inject` leaves it alone, and it is not a table of every test, so a planted
  row in the results table is not the one row missing from or odd in it. A test checks that an active plant does
  not change the block.
- **Left out:** agent steps and screenshots (the issue's UI bounding-box and screenshot captures), latency
  measurements (a duration is normalized away, not compared), a threshold for how much change is acceptable, a
  gate that refuses final approval for an unexpected delta, and per-test normalizers (the list is the repo's).

## Constraints, invariants and forbidden changes in requirements.json (issue 48)

- **What was missing.** `requirements.json` had no place for a measurable bound, a behaviour that must stay true
  across components, or a prohibited change. `elicitation.md` asked for forbidden behaviour in prose, so plan
  check could not ask whether a test stands behind it. There are now three lists: `constraints` (`CON-NNN`, with
  a `target` value or range), `invariants` (`INV-NNN`) and `forbidden` (`FOR-NNN`). An item has `id`, `text`,
  `tests` and an optional `clarified_from`: how a vague request was read into this item.
- **Default chosen for now (open question in the issue): when the lists are required.** They are optional at L2
  and required at L3. At L3 a list that is missing or empty needs `<list>_none_reason` (`constraints_none_reason`,
  `invariants_none_reason`, `forbidden_none_reason`), so "none" is a statement the human reads, not an omission.
  L0 and L1 are not checked.
- **Plan check.** At L2 and L3 every item that is present needs at least one test in its `tests` that exists and
  is not `static`, the same rule as a `check` row of `impact`. An unknown test id is refused, and so is a constraint
  without a `target`. The link is written on the item, not on the test, so a test does not have to be edited to
  join an item, and an item cannot be satisfied by a test that never heard of it. A test attached to an item is not
  thereby required to name a requirement.
- **Default chosen for now (open question in the issue): where it shows.** `hr render` fills a
  `<!-- hr:bounds -->` block in `overview.md`, in a section right after "What changes and why": one table of kind,
  what must hold, target, and the tests that check it, then one line per empty list with its reason. The review
  page lists the items in the first section, with the scope ("what is built and what is not"), one row each, with
  the tests as sub-rows like a requirement, and a gap line when none is a real test. They also take part in the
  comments of a second review round. The block is not in the required blocks of `hr doc-check`, so a feature
  whose `overview.md` predates it still passes.
- **Red pill does not plant into the bounds block (changed by issue 59: it may change or drop a row).** A planted row there would have to read like a real
  constraint, and the agent that writes plants does not know what the code must keep, so it would be the row
  that stands out, or a false claim the human might approve. The table is not in `GATE_BLOCKS`, so nothing is
  planted into it. The other direction holds too: no planted row in the results, tasks, steps or decisions tables
  names a `CON`, `INV` or `FOR` id, and those tables do not show them either, so a real row never carries a
  reference a plant lacks. The review page reads the items from `requirements.json`, like the scope, and a
  planted test is never listed under one. A removal drill is the one case that goes the other way: the items name
  real tests, so the block and the page leave out the test the drill removed from the results table (`removed_id`),
  as nothing shown may name a row the table lacks. An item left with no shown test reads "-", and the page does not
  call it a gap, because the gap is judged from the plan files.
- **Left out.** Nothing checks that the test really exercises the item, only that one is named and is not a
  static check, as for requirements. `hr task` does not link tasks to items. The design gate is not touched; the
  new check is in `check_plan`, which the gate already runs.
## Findings that rest on a guess are rejected before the human sees them (issue 45)

- **Every finding in `findings.json` blocks final approval, so a weak one costs the human time.** A reviewer or
  tester that reports "might fail if ..." or "appears unused" with nothing behind it makes the human dismiss
  noise. `hr record-review` and `hr record-agent` now run a triage gate before anything is recorded.
- **The gate is deterministic and checks three things.** (1) The `what` of a finding may not say what could
  happen: a short word list in `runtime/triage.py`, English and Korean, checked in both whatever
  `docs.language` is ("might", "may fail", "could theoretically", "possibly", "probably", "I think",
  "appears unused"; "수도 있", "것 같", "아마", "이론적으로", "추정"). Text inside quotation marks or backticks is
  skipped, because a reviewer who copies an error message that says "might" is giving evidence, and
  `observed`, `evidence` and `searched` are not scanned at all. The list is short on purpose: a word that is
  also plain observation ("could not connect", "보입니다") is not on it. (2) An `unused` finding of the code
  review carries `searched` with the `symbol` and the `scope` it searched. (3) A tester finding is an object
  with `what`, `observed` and an `evidence` file, a non-empty file under the test's evidence directory, the
  rule steps already follow. A bare sentence is refused.
- **A refused report records nothing.** The runtime prints each reason, and the sub-agent drops the weak lead or
  supplies what it lacks and writes the report again. This is how `record-review` already treated a
  finding without lines, and how `record-agent` treats a step without evidence. A report where only some
  findings are weak is refused whole, so a good finding is never recorded beside one that rests on a guess
  without the agent having seen the reasons.
- **The checks cannot tell a true guess from a true finding.** A reviewer can still write "nothing imports this
  module" and be wrong, and a `searched` field is the reviewer's claim, as the integration lists are the
  plan author's. The gate removes the findings that say they are guesses and the ones with no trace of a
  search or an observation, not the ones that are wrong. Whether the search was honest is left to the human who
  sees the finding, and now sees the `searched` scope and the tester's `observed` and evidence next to it.
- **Rejections are counted.** Each rejected finding writes a `finding_rejected` event (reviewer kind,
  position in the report, reason codes, the first 200 characters of `what`). `hr metrics` shows, per
  code review and per tester, rejected, recorded and the share rejected, for one feature and for `--all`. The
  rate is a noise measure. A report refused and written again counts its rejected findings each time it is
  refused, because each time the sub-agent produced them. The events are never shown to the human on the
  review page.
- **Default chosen for now (open question in the issue): rejected findings are counted.** `hr metrics`
  reports the rejection rate per reviewer kind. The owner can drop the counting without touching the gate.
- **Default chosen for now (open question in the issue): no `needs_investigation` state.** The gate stays
  binary. A finding is recorded and blocks final approval until it is disposed of, or it is rejected with
  reasons. A third state would let a weak lead stay on the page with no owner and no deadline.
- **Left out:** rejections are not shown in `verification.md` or on the review page, and the word lists are not
  configurable in `config.yaml`. `docs.allowed_phrases` is about filler wording and is not reused here.
## History feeds routing risk (issue 58)

The routing thresholds started as heuristics, and the metrics said where things went wrong but never changed a
grade. A module that keeps failing should not be scored from scratch each time.

- **The runtime adds 1 to `risk`; the agent has no say.** `hr classify` reads the event logs of the other
  features, finds the modules the touched paths fall in, and adds 1 to the effective `risk` when one of them
  triggers. There is no flag to skip it, and the axes the agent sends are stored unchanged beside the effective
  score. The bump is once, however many modules trigger, and never above 3. It stacks with the +1 for an
  unconfirmed low-confidence axis only up to 3. Nothing lowers a score from history. The numbers go in
  `routing.reasons` (the classify output, `state.json`, the `classified` event), so the human sees why a change
  that looked small got a design gate.
- **A module is the top-level path prefix, or the first two segments under `src/`, `lib/`, `app/` or
  `packages/`.** Plain and predictable, and it needs no configuration for the common layouts. A file at the top of
  the repository, and `.human-rights/`, have no module. A feature counts toward every module it touches, so a wide
  feature spreads its incidents across modules. A finished feature keeps its touched paths in a
  `touched_recorded` event, so a later rebase or squash cannot lose them. Older features use their declared paths
  and the diff to the last head seen.
- **Count all escaped defects and intent mismatches, whatever their visibility at approval.** The review-miss
  numbers measure the reviewer's attention and keep counting only what was visible. This measures where things go
  wrong, so a defect nobody could have seen in review still says the module is risky.
- **Triggers: one escaped defect or intent mismatch, or three rework rounds, in the last 90 days.** Rework is entries
  to `rework_required`. Failures are reported in `hr metrics --by-path` and do not trigger, because a retried test
  is the process working. Older records stop counting at the window edge, so a module that has been quiet is not
  penalized forever. The thresholds are in `config.yaml` (`routing_history`).
- **A module needs at least 5 completed features before its history counts.** With fewer, one bad feature would
  decide the grade. The classify output still prints a line when the history would have applied, so the human sees
  what is being ignored. Only completed features count toward the sample. Incidents and rework count from any
  feature but the one being classified, which does not count itself.
- **The bump is checked again from `executing` onward.** An agent that does not declare `--paths` has no touched
  paths at the first classification. A transition from `executing` onward is refused with `[history]` when the
  touched paths now fall in a module whose history applies and the last classification did not, as the floor
  guard does for the floor. The check compares modules, not scores, so a history that eased since is not a reason
  to block.
- **A clean streak is a suggestion in `hr metrics --by-path`, as text only.** Ten completed features in a row, each
  with no incident, no rework and verification coverage of 0.8 or more, in a module that does not trigger. The text
  says the owner may consider relaxing its gate policy. Nothing reads it back: there is no code path that lowers a
  score or removes a gate from history, so only the owner changes a policy.

**Default chosen for now (open question in the issue):** minimum sample of 5 completed features per module,
configurable (`routing_history.min_features`).
**Default chosen for now (open question in the issue):** decay window of 90 days for incidents and rework,
configurable (`routing_history.window_days`).
**Default chosen for now (open question in the issue):** the bump is +1 to `risk`, at most, recorded in
`routing.reasons` with the numbers; the clean-streak suggestion is text in `hr metrics` only.
**Default chosen for now (open question in the issue):** a module is the top-level prefix, or two segments under a
common source root; every escaped defect and intent mismatch counts.

- **Left out:** protection of the thresholds. They live in `config.yaml`, which the agent can edit, as
  `grading_sample.one_in` does, and a hand edit that raises them is not detected. Also left out: failures as a
  trigger, and a per-module gate policy for the suggestion to point at (the only per-path policy today is the
  floor).
## Secrets are redacted before the runtime writes committed evidence (#44)

- **The runtime writes a failing command's output to disk, and most of it is committed.** `test-results.json`
  (`output_tail`), `findings.json`, `events.jsonl` and `evidence/` hold what a test printed or an agent
  reported. A key, a Bearer token or a database password in that output would reach git. A pass over the text
  before it is written is the smallest fix that covers every path, so redaction lives in one module,
  `runtime/redact.py`, and each writer calls it.
- **Redaction comes before hashing, everywhere a hash is stored.** The log hash, the evidence hash and the
  base-run log hash are taken over the redacted bytes, so a hash always matches the file on disk. A text
  evidence file is rewritten in place first, then hashed. `output_tail` is cut from the redacted output, so a
  secret split by the cut cannot leak.
- **The set is conservative, and a false positive costs more than it looks.** A redacted line hides what the
  human or the next agent needs to read. A pattern needs a shape (a known key prefix, an `Authorization`
  header, a URL with a password, a key block) or a secret-looking name before the value. A bare hex string is
  never redacted, so a commit SHA or a content hash survives, and a test pins this. A value that is a
  placeholder, a reference (`os.environ[...]`, `get_token()`) or shorter than six characters is left alone. The
  name must end in the keyword: `max_tokens=4096` and `token_type: bearer` are not secrets.
- **The owner adds patterns, and a bad one stops the run.** `verification.redact_patterns` takes regexes. A
  group named `secret` limits the replacement to that group. An invalid regex is refused before anything is
  written, because skipping it would write the secret the owner meant to catch. The one exception is `emit`,
  which falls back to the built-in set so that an event is never lost. The fallback config reader now splits a
  flow list on commas outside quotes, so a regex like `'[0-9]{2,4}'` survives without PyYAML.
- **The locked copies of test files are not redacted.** A lock must equal the real file, or `hr verify` would
  report a change that did not happen. They sit under the git-ignored logs directory.
- **Events are redacted for every string field except `quote`.** The human's words are the proof of an
  approval, so they are stored as said. Everything else in an event (a task note, a reason, an artifact
  reference) is agent-written text and goes through the pass. The count is added to the event as `redactions`
  and the hash chain is taken over the redacted record.
- **A count per run, only when something was removed.** `redactions: {count, kinds}` is on the run (and the
  base run, and the review). No key means none were found. The CLI prints it. The count is of distinct matches
  in what was stored: a report file that is redacted in place is not counted a second time for its fields.
- **Default chosen for now (open question in the issue): binary evidence is not inspected.** A screenshot or a
  recording is not scanned, and `hr record-agent` prints one line saying so and lists the files as
  `unscanned_evidence`. A file is binary by suffix (images, video, audio, PDF, archives), by a NUL byte, or by
  not decoding as UTF-8. Reading pixels needs OCR, which is a dependency and still unreliable.
- **Default chosen for now (open question in the issue): the full logs under `.internal/logs/` are redacted
  too.** They are git-ignored, but they are the file people paste when they ask for help. The cost is that the
  raw output is gone: a developer who needs it runs the command again.
- **Default chosen for now (open question in the issue): counts are recorded per run.** One total per run and a
  split by kind, not one per field.
- **Left out:** state files the human writes (`requirements.json`, `task-graph.json`, `test-plan.json`) and
  the Markdown documents. They are not captured output. A command in the plan that contains a secret is stored
  as written in the plan, and only the log header copy of it is redacted. Detection of a secret by entropy is
  not done: it fires on hashes and IDs, which is the false positive this change avoids.
## Repository-wide intent memory (issue 50)

- **A decision, preference or invariant outlives its feature in `.human-rights/intent/`.** Four files
  (`invariants`, `decisions`, `preferences`, `delegation`) and `intent.seal`, git-tracked. The agent reads them
  and never writes them. The pattern is the floor's: the files hold the owner's words, a hash of the parsed
  content is the record, and the hook denies the agent's writes. Like the floor, it is not a security boundary.
- **The seal is the floor's, over four files.** `hr intent promote|remove|accept` write `intent.seal` (a hash
  per file and one over all of them). `hr classify` and every transition from `executing` on are refused with
  `[intent]` while a file and the seal disagree, naming the file. Both missing where a store existed is caught
  from the state of the feature and the git history, as for the floor. A hand edit needs one `hr intent accept`.
  `promote` and `remove` are refused until then, so a new entry never records a change nobody decided.
- **The files are read by the parser that reads `floor.yaml` and `config.yaml`, so there is no new dependency.**
  That reader has no block lists, so an entry is a mapping and a list is inline (`["a", "b"]`). The runtime
  writes the files, quotes every value, and replaces `"` with `'` and `\` with `/` in text. List items cannot
  hold commas. An unknown field is refused, so a typo does not drop a constraint. A test checks that PyYAML and
  the small reader see the same entries.
- **`invariants.yaml` has a small schema for later readers (issues 51 and 53).** `id` (the key), `text`, `paths`
  (globs), `concepts` (tags), `checks` (test refs), `provenance`. The same fields serve the other three files;
  `checks` is for invariants and `rejected` for preferences. It is documented in `references/intent.md`, and
  `hr intent relevant --json` prints parsed entries so a reader does not parse YAML.
- **Entries are found by path glob or concept tag.** A directory covers what is under it. A concept matches as a
  whole word in the phrase given, so `ui` does not match `build`. An entry with neither applies everywhere.
  `hr classify` prints the entries that match its `--paths` and `--concept`, so the agent loads them at
  `triaging` and `clarifying` without a step it could skip; the skill also tells it to run
  `hr intent relevant` before it asks.
- **Default chosen for now (open question in the issue): keeping it small.** Entries are never deleted
  silently. A superseded entry gets `superseded_by` and the quote and moves to `archived:` in the same file; a
  removed one moves there with `removed: true`. `hr intent relevant` and `list` print active entries only
  (`list --archived` shows the rest). Ids are never reused. Pruning by age or count was not built: it would
  drop a decision the owner never chose to drop. If the files grow too long to read, that is the next question.
- **Default chosen for now (open question in the issue): promotion.** The runtime never writes to the store by
  itself. At `completed` it prints the decisions the human made in the feature (`decided_by` user or group)
  that no entry cites yet, with their `FEAT-NNN / DEC-NNN` reference, and nothing else. The agent asks the human;
  `hr intent promote ... --quote` is the only way in. Decisions the agent made by default or from the code are
  not suggested. Left out: suggesting preferences that were never a recorded decision.
- **Left out: a link to `requirements.json` invariants and any check that a named test exists.** `checks` is
  the owner's claim, shown and not run. Running them, and blocking a plan that touches an invariant's paths
  without its check, belong to the issues that read this store.
## Test authoring apart from implementation (#43)

- **An independent agent writes the black-box tests from the requirements (#43).** `test-plan.json` entries were
  written by the conversation that designs and implements the feature, so a strong implementer's main failure is a
  weak test that fits the code. With `oracle.enabled`, `hr oracle-brief` gives `hr-oracle-author` the requirements and
  the repository's test conventions, and it submits tests with `hr oracle-submit`. The runtime adds them to
  `test-plan.json` as command tests (`level: integration`, `authored_by: oracle`), so every existing rule (fail
  first, locks, results table, final approval) applies unchanged. A new gate was not needed.
- **Default chosen for now (open question in the issue): what the author sees.** The brief holds `requirements.json`
  without `impact` (it names code locations and task IDs), the paths of existing test files and test configuration
  found by glob, the `scripts.test` of `package.json`, and the test commands in `test-plan.json` of completed
  features. It never holds `design.md`, `task-graph.json` or the implementation. The agent is told not to read
  them, and it has no brief that points at them. The runtime cannot stop a tool call, so this is a rule for the
  agent and a property of the brief, not an enforced wall. Repository invariants have a place in the brief
  (`oracle.repository_invariants`, empty now). The store is built in #50 and nothing here depends on it.
- **Default chosen for now (open question in the issue): which tests it writes.** Only `integration`, `e2e` and
  `contract`, written from requirements and acceptance criteria. Unit tests that need symbols the design chooses
  stay with the implementer. A requirement with no interface callable from outside goes in `skipped` with a
  reason, and plan-check warns about it, so the human sees which requirements have no oracle test.
- **Default chosen for now (open question in the issue): marking.** `authored_by: oracle` on the entry, shown as a
  line in the existing "Fail first, test files" cell of the results table. No new column or block, so `hr view`
  and red pill plants (which copy that cell from a real row) are unaffected.
- **Default chosen for now (open question in the issue): locking.** The files are locked at submit, with the same
  `ensure_lock` as fail-first and first-pass locks (`via: oracle`), before any code exists. The base run then
  fails as usual. A later change shows as a diff at final approval and needs `hr test-change accept`. The lock is
  taken at submit, not at the first run, because the point is that nothing the implementer does can come before it.
- **The planner cannot rewrite what the oracle wrote.** `oracle.json` keeps a pin of each entry's title, type,
  level, runner, requirements, command, test files, pass criteria, `real`, `replaced`, `environment` and
  `fail_first`. Plan-check refuses a changed or removed oracle entry, and `authored_by: oracle` on any other entry.
  `task_ids`, `resources`, `covers` and the other fields stay open, because linking tests to tasks is the
  planner's work. `fail_first: false` is allowed to the author, with a reason, and is shown to the human.
- **Resubmission is allowed until the feature first enters `executing`.** After that the files are locked and a
  new submission would replace the lock, so it is refused.
- **Default chosen for now (open question in the issue): rollout.** Opt-in, `oracle.enabled: false` by default,
  `oracle.modes: [L2, L3]`. Making it the default for L3 is a later step. With it on, plan-check refuses a plan
  with no submission, at `awaiting_design_approval` and `executing`, and in `hr plan-check`.
- **Left out:** any check that the author did not read the design, and any check that a test is good. The lock
  shows that a test was not weakened. It does not show that it was right. A changed requirement after the
  submission is a warning, not a refusal, because the author cannot be asked again once implementation has begun.
## The design approval has an intent part and a plan part (issue 47)

The premise: as agents get better, the human needs to approve what is wanted and how it is checked, not every change
to the internal design or to how the work is cut into tasks. One hash over all four files sent the feature back to
`planning` for an edit of `design.md` that changed neither. The files are now grouped into two parts. The approval
is still one record and one command.

- **The parts.** Intent is all of `requirements.json` and `test-plan.json`. Plan is `design.md` and the plan fields
  of `task-graph.json`. The intent hash covers the whole of `requirements.json`, so a field added to it later
  (invariants, constraints) is part of intent without a change here.
- **`hr approve design` approves both.** The record keeps the hash of every artifact, plus `intent_hash`,
  `plan_hash` and `parts` (the parts that were required when it was approved). There is no separate command for one
  part, so no new human-only command and no new way to approve half a design by accident.
- **Default is as before.** `routing.intent_only_modes` is empty, so L2 and L3 require both parts. Whether the plan
  part is required is read when the approval is checked, not stored, so changing the setting applies to approvals
  that already exist. The hashes of all artifacts are always kept, so tightening it again loses nothing.
- **A flag keeps both.** A feature with a safety or approval flag (a sticky gate reason) requires both parts in every
  mode. Intent-only is for work the owner has already said is lower risk.
- **Old approvals keep working.** An approval with one `bundle_hash` is read by its per-artifact hashes, which it
  already holds: each part is valid while its files match. A valid old approval counts as both parts. Nothing in
  `state.json` is rewritten.
- **What invalidates what.** A change to a required part invalidates the whole design approval, cascades to the final
  approval, and moves the state back to `planning`, as before. A change to the plan part when it is not required
  does nothing: the approval stays, and the final approval is still bound to the code tree.
- **Shown.** `hr status` and `overview.md` say "intent approved, plan approved", or "intent approved (plan not
  required here)". The review page puts the same words after the approval date in its final-review lead. Nothing
  else on the page changed.
- **Hotfix and drills are untouched.** A deferred review calls the same function and records the same parts. Red
  pill drills still fire at `hr approve design` through the same hook, and a drill never changes an approval hash.
- **Default chosen for now (open question in the issue):** any change to `test-plan.json` still invalidates the
  intent approval, including adding a test. The verification contract is part of what the human approved. Letting
  a tighter test through without a new approval is a separate decision for the owner.
- **Default chosen for now (open question in the issue):** `overview.md` and the review page show which parts are
  approved, in the words above. The review page change is one clause in an existing line.
- **Left out:** selecting intent-only by path. `routing.intent_only_modes` selects by mode only; the issue says "modes
  or paths", and a path rule needs a decision on what to do when a change touches both kinds of path. Also left
  out: approving one part alone, and a separate record per part.

## Worktrees get their untracked dependencies, and environment errors are not failing tests (issue 42)

- **A fresh worktree has none of the untracked directories a repository needs to run its tests.** `fail_first`
  base runs (`fidelity.ensure_base`) and task worktrees (`scheduler.worktrees.create`) both start from tracked
  files only. Two keys in `config.yaml` say how to get the rest: `worktree.shared_paths` (paths of the main
  checkout that appear in the worktree) and `worktree.setup_command` (a shell command run in the worktree after
  them). Both default to empty, and with neither set nothing changes. One small module,
  `runtime/verification/worktree_env.py`, does `prepare` and `release` for both callers, so `fidelity.py` only
  gains a call before the run and a call before the worktree is removed.
- **Default chosen for now (open question in the issue): Windows links.** A symlink where the OS allows it. On
  Windows without the right to make symlinks, a directory becomes a junction (`_winapi.CreateJunction`, then
  `mklink /J`), and a file is copied. A directory that cannot be junctioned is copied too, as the last resort.
  The method used (`symlink`, `junction` or `copy`) is recorded per path in the base run (`worktree_env`) and
  in the worktree record (`env`), and shown in the log header and by `hr worktree create`.
- **Default chosen for now (open question in the issue): error classification.** Only four things count as an
  environment error: exit 127 (POSIX command not found), exit 9009 (Windows command not found), the setup
  command failing (any non-zero exit or timeout), and the command not starting at all (an `OSError` on spawn).
  No test framework is named and no output is matched, so a tool that is found but broken is still an ordinary
  failure. The pytest split is unchanged: exit 1 is a failed test, 2 to 5 are errors that still count as
  failing before the change, and 124 is a timeout error as before.
- **An environment error is never the failing run.** It is stored as a base run with `before: environment` and
  an `env_cause` (`command_not_found`, `setup_failed`, `spawn_failed`). `proof_state` returns `environment`
  for it, so a later pass is shown as "not accepted: no failing run before the change", the test is not locked,
  and the results table says "the run before the change hit an environment error (cause)". `hr verify` prints
  `[BASE-ENV]` with the cause and points to `worktree.setup_command` and `worktree.shared_paths`. Because the
  fix lives outside the test files, the next `hr verify` runs the base again by itself, without `--rerun-base`.
  A failed setup does not run the test at all.
- **The links are removed before the worktree is.** Git and `shutil.rmtree` must never walk into a link that
  leads back to the main checkout, so `release` removes each link (never what it points to) or copy first.
  Task worktrees record what was shared, so `hr worktree remove` can do the same.
- **A link counts as an untracked change unless git is told otherwise.** `.venv/` in a `.gitignore` matches
  a directory and not a symlink, so a task worktree would be dirty and could not merge. For task worktrees only,
  the links git does not already ignore are added to `.git/info/exclude`, which is local and never committed.
  This is the one change to the user's repository outside the worktree. It is idempotent and only hides what
  the runtime itself put there.
- **A failing setup in a task worktree does not stop the worktree from being created.** The worktree and its
  branch already exist and the task is `in_progress`, so undoing it half-way is messier than reporting. The
  failure is recorded in the worktree record and the `worktree_setup_failed` event, printed as `[SETUP FAILED]`,
  and written into the worker's brief so the worker reports it and does not try to fix the environment.
- **Setup runs once per base run and once per worktree.** No cache between runs. A slow setup is the owner's to
  speed up (a shared path is the cheap way). It runs with `verification.default_timeout_seconds`.
- **Left out:** the setup does not see the main checkout's path in an environment variable, a shared path
  that is missing in the main checkout is skipped and reported (not an error), and `hr doctor`-style
  checking of the keys is not added. Reusing the base worktree across tests or for before/after diffs is
  issue 55.
## Enforce a task's `scope.paths` against its diff (issue 41)

- **The boundary was a request, not a check.** The worker prompt and `hr schedule` rely on `scope.paths`, but
  nothing compared them with the files a task changed, so a task could edit anything, pass its tests and be
  verified or merged. `hr task <id> verified` and `hr worktree merge <id>` now list the changed files
  (`runtime/scope.py`) and refuse when any is outside the paths. The message names the files and the two ways
  on: revert the edit, or record the boundary change with `hr scope-change` and re-plan. Nothing new is
  recorded by the refusal itself.
- **What is the task's diff.** In a worktree: from `git merge-base <integration branch> HEAD` to the working
  tree, so a task that was rebased is not charged with the lines it pulled in, and uncommitted lines at L0 and
  L1 are seen. Without a worktree: since the deepest of the feature's `base_sha`, the commit of an already
  verified task and the merge of a worktree task, the same attribution `runtime/size.py` uses. `.human-rights/`
  is excluded. A rename is a delete plus an add, so both paths must be inside. Where git cannot say (no repo, no
  base commit) the check is skipped, which only happens at L0 and L1 because `verified` already needs git at
  L2 and L3.
- **Paths.** An entry without a wildcard covers the file and what is under it. An entry with `*`, `?`, `[` or
  `**` is a glob over the whole path (`*` does not cross `/`, `**` does), and a match on a parent directory covers
  the files in it. This is stricter than the overlap test in `scheduler/dag.py`, which only needs a prefix.
- **No `scope.paths`.** Unchanged at L0 and L1. Refused at L2 and L3, also when the task changed nothing,
  because plan-check and the scheduler already expect a declared footprint there and the refusal is simpler to
  explain than a special case for an empty diff.
- **Default chosen for now (open question in the issue): the test files a task's tests name in `test_files`
  count as inside that task's scope without being listed in `scope.paths`.** They are in the approved plan
  and the fail-first rules lock them, so a second declaration would only repeat it. "A task's tests" are those
  in its `verification` list and the task-level tests that name it in `task_ids`, required or not. Another
  task's test files do not count. The brief for the worker lists them.
- **Default chosen for now (open question in the issue): a shared lockfile has no exception.** It must be in
  `scope.paths` or go through `hr scope-change`, like any file. A rule that said "lockfiles are fine" would be
  a hole for the dependency changes this check is for. The cost is a plan that lists `package-lock.json` for
  every task that adds a dependency.
- **Left out:** a path that is only in `scope.modules` is not a boundary here, because modules are names and
  not files. The sequential attribution can charge a task with a stray commit made between two tasks outside
  the workflow. The refusal is not logged as an event, so `hr metrics` does not count it.
## A change boundary beyond the floor (issue 52)

- **The floor lists paths. The boundary also limits how much an agent may change.** `.human-rights/policy.yaml`
  holds four sections: `paths` (the floor's rules, same meaning), `triggers` (paths that raise the mode, named as
  boundaries such as migrations or public API files), `deny_paths` (globs no agent edits without a human
  override) and `limits` (`max_files`, `max_code_lines`, `max_deleted_test_files`, `allow_new_dependencies`).
  An agent at L0 or L1 could touch dozens of files, add dependencies or delete tests with nothing stopping it,
  because the floor only reads paths.
- **Default chosen for now (open question in the issue): both files stay supported.** `floor.yaml` is not
  migrated and not deprecated. When both exist the rules are combined, and for one glob the stricter level
  wins. To move over, the owner runs `hr policy add paths <glob> <level> --quote` for each rule and then
  `hr floor remove`. Nothing forces it.
- **Default chosen for now (open question in the issue): the numbers stop the agent as early as possible.**
  They are checked on `hr task <id> verified`, and again on every transition from `verifying_tasks` on
  (`integrating`, final approval, merge), because the numbers only grow and a later step can cross a limit. A
  breach refuses the step and lists the numbers, like the floor. The hotfix path defers approvals, not this.
- **Default chosen for now (open question in the issue): only the owner loosens it.** The policy has its own
  seal (`policy.seal`, a hash of the parsed policy) and the same protection as the floor: every change
  (`hr policy set|unset|add|remove|accept`) is a quoted human command, the hook denies the agent's writes to
  both files, and `hr classify` and every transition from `executing` refuse while the file and the record
  disagree. Tightening needs the owner too, as for the floor, so the rule has no exceptions to remember.
- **Default chosen for now (open question in the issue): a `deny_paths` override is one quoted command for one
  feature.** `hr policy override <glob> --quote` records `{pattern, by, quote}` in that feature's state and in a
  `policy_override` event. It covers only the paths the glob names, only that feature, and does not touch the
  policy file. Declared paths count as well as the diff, as for the floor, so a forbidden path is found before
  the edit when the agent declares it.
- **Default chosen for now (open question in the issue): a trigger raises the mode.** It does what the floor does:
  `hr classify` raises an L0 or L1 feature to the trigger's level, and L2 and L3 bring the design gate, so the
  human approves. The reason names a "boundary trigger". Triggers and `paths` run the same code and differ in
  intent only.
- **How the numbers are counted.** From `size.py`: files are changed, added and deleted files of kind code and
  tests (lock files are not counted: dependencies have their own rule). `max_code_lines` is added plus removed
  lines in code files, not tests. `max_deleted_test_files` is test files with status deleted.
  `allow_new_dependencies: false` refuses a new name in any manifest. A changed manifest that `size.py` cannot
  read counts as a possible new dependency, which is the safe reading. Limits set on a change that cannot be
  measured (no git, no start commit) refuse, because an unmeasurable change is not inside a limit.
- **The check is one function and one call per path.** `policy.boundary_problems` does the whole check;
  `policy.enforce` wraps it for `hr task ... verified` (one line in `cmd_task`), and the transition guard calls
  it once. It reads `size.totals`, the whole-change numbers without the per-task rows. In `cmd_task` it runs
  before the task's own scope check (issue 41), as a separate call, so the two gates stay independent: the
  boundary is the owner's limit on the whole change, the scope check is the plan's limit on one task.
- **Left out:** no edit-time block. `deny_paths` is checked at `verified` and later, not on each Write, so an
  agent can still write a forbidden file and is stopped at the next gate. A PreToolUse check would need the
  hook to read the policy and the active feature's overrides. A new dependency is judged by name in manifests,
  so a vendored copy is not a dependency here. The limits are per feature, not per task, and do not see
  `.human-rights/` (excluded from every diff).

## Prototype-first intent discovery for UI changes (issue 49)

- **Text questions cannot settle layout.** "A clean mission panel on the right" leaves width, density and hierarchy
  open, and the human cannot answer until they see options. Inside `clarifying`, the agent writes 2 to 3 offline
  HTML prototypes, `hr view --prototypes` puts them on one picker page, and the human's choice comes back through
  `hr review-submit`, the same quote-guarded path a design review takes. New code is `runtime/prototypes.py`
  (the step, the record, the checks) and `runtime/view_prototypes.py` (the page). Nothing else was rebuilt.
- **Default chosen for now (open question in the issue): the trigger is a command.** `hr clarify --ui` starts the
  step. The agent runs it when the request is about UI or the human asks. The runtime never starts it: no flag on
  `hr classify`, no rule on touched paths. A step that was started is not optional afterwards: `hr transition
  planning` is refused while it is open, and plan-check hard-fails (so the design gate is too). Only the human can
  end it without a choice, with `hr clarify --ui skip --quote`, a new human-only command, so an agent cannot start
  a step and quietly drop it.
- **Default chosen for now (open question in the issue): the HTML is git-ignored, the record is committed.** The
  files are in `.internal/prototypes/` (`**/.internal/prototypes/` and the picker page `**/prototypes.html` are
  added to the workspace `.gitignore`, also for workspaces made before). `.internal/prototypes.json` is committed
  and written only by the runtime (it is in the hook's protected list): each option's id, title, one-line
  summary and sha256 (line endings normalised), and the choice with who made it, how, the first line of the block
  they pasted, and their notes. A fresh checkout has the record and not the files; the hash still identifies what
  the human chose, and a missing file is a warning, not a failure. A file that is there and differs from the
  chosen hash is a hard fail ("changed after the human chose it").
- **The choice is part of the intent that is approved, with no change to the gate.** `requirements.json` holds
  `prototype_ref` (the chosen hash; the full value or a prefix of at least 8 characters) and the layout and style
  bounds taken from the prototype as ordinary `constraints`, `invariants` and `forbidden` items (#76) that carry
  the same `prototype_ref`: a width range and density as constraints with a `target`, placement and preserved
  regions as forbidden or invariant items. Both are in `requirements.json`, so they are in the intent hash of the
  split design gate (#47): changing the choice or a bound after approval invalidates the approval and cascades as
  before. A hard fail in plan-check: `prototype_ref` that is not the hash the human chose (a hand-written one
  included, since the choice is recorded only by the runtime), a bound whose `prototype_ref` is another hash, and
  a chosen prototype with no bound that carries it. The existing rule that a test stands behind each bound
  applies to them.
- **Where the human sees it.** `overview.md` has a generated `hr:prototype` block in the "What must stay true"
  section: the options with hashes, the chosen one, their notes, and the ids of the bounds taken from it. The block
  is empty without a prototype step, so other features show nothing. `hr doc-check` refuses an `overview.md` that
  lacks the block when a step ran. The review page leads its first section with a row for the chosen prototype
  (summary, hash, the notes, what was considered instead), and each bound taken from it says so. A comment on the
  row works like any other, including in a second round. `hr status` names the step and, while it waits, the next
  human decision.
- **How the choice is recorded.** The picker page copies `[hrs prototypes FEAT-001 set:<hash>]`, `choice: PROTO-002`
  (or `none`) and one `- PROTO-002: note` line per note. `hr review-submit` takes it while the feature is
  `clarifying` with a step open; otherwise it behaves as before. It refuses a page for another set of options (the
  `set:` hash covers each option's hash, so a changed file makes the page stale), an unknown option, and `none`
  without a note. `none` keeps the notes, drops the set, and the next options get new ids. A later choice replaces
  the earlier one, which is kept in `rounds`.
- **The tester gets the prototype as a reference, not as a criterion.** `hr test-brief` adds the prototype file,
  summary, the human's notes and the bounds of that prototype that the test checks (the test is named in the
  bound's `tests`); a test no such bound names gets nothing. The pass criteria stay the judge. `hr-tester` is told
  to report a departure the steps do not cover as a finding with evidence, like any other.
- **Repository intent memory is only suggested.** The step never writes `.human-rights/intent/`. At the start it
  prints the matching `preferences` and `decisions` (read-only), and after the choice it prints the
  `hr intent promote preferences ... --rejected "<the other options>"` line for the owner to decide in chat. A test
  checks that nothing under `intent/` is created and no `intent_changed` event is emitted.
- **Red pill does not plant into the block**, for the reason given for the bounds block (issue 48): a plant would
  have to read like the human's own choice. It is not in `GATE_BLOCKS`. The results, tasks, steps and decisions
  tables do not name a prototype id, and the review page row is built from the record, not from a table.
- **Left out.** The prototypes are not checked for quality or for using the repository's tokens: that is the
  agent's work and the human's eye. The sandboxed frame stops scripts, so an interactive prototype shows its
  initial state only. The picker has no responsive-width toggle. The offline check is a pattern check on
  `src`, `href`, `url()` and `@import` and does not parse the HTML. `hr clarify` has no non-UI mode yet.
  Constraints are written by the agent from the choice and notes; the runtime does not extract them.
## The code review also reports swallowed errors, weakened checks and broken invariants (issue 56)

- **The review asked "is this code needed?" and missed the shortcuts that make a test pass.** An agent can catch
  and swallow an error, loosen a check in a helper that `test_files` does not list, or go around a rule the
  human approved, and every gate stays green. `hr-code-reviewer` now has three more kinds, next to
  `unexplained`, `duplicate` and `unused`. They use the same record, the same changed-file-and-lines rule,
  and the same disposition before final approval (the code is removed, or the human keeps it with `hr finding
  accept`). Nothing in the finding flow changed; only the kinds and the evidence each needs.
- **`silent_fallback`:** a handler in changed code that catches a broad error (bare `except`, `except
  Exception`, a `catch` of everything) and carries on with a default or empty value, with no log, no re-raise
  and no message to the caller. Retry loops that raise after the last attempt, and cleanup in `finally` or
  `__exit__`, are named in the prompt as not this. Evidence: `fallback` with `catches` and `continues_with`.
- **`weakened_assertion`:** a changed test, helper, fixture or mock that checks less than the starting commit did
  (removed or loosened assertion, wider tolerance, a mock that returns what the test expects). Evidence:
  `weakened` with `before` and `after`. A file the change adds is refused as a target: it has no earlier check,
  and a lenient new helper is not a weakening. The reviewer reads the file's diff, so a helper outside
  `test_files` is covered.
- **`invariant_risk`:** a change that bypasses or contradicts an invariant, constraint or forbidden item. Evidence:
  `invariant`, an id the work order lists. `hr review-brief` now prints the declared items (`INV-`, `CON-`,
  `FOR-` ids and text from `requirements.json`, and the active invariants of the intent memory as
  `intent:INV-001`, because the two use the same id numbers). The triage gate refuses an id that is not
  declared, so the reviewer cannot invent a rule to point at. With nothing declared the work order says so and
  the kind cannot be reported.
- **They pass the triage gate (issue 45).** The `what` goes through the same guess filter, and a finding without
  its evidence field is refused with the reason and counted in `hr metrics` (reason codes `fallback`, `weakened`,
  `invariant`), as `unused` without `searched` is. The report is refused whole, as before.
- **Default chosen for now (open question in the issue): `silent_fallback` is narrow.** It is the handler
  above and nothing wider: a `catch` that logs, re-raises or returns the error is not it, and neither are retry
  and cleanup. A legitimate best-effort handler that matches anyway is kept by the human with the existing
  `hr finding accept` and a reason; accepted findings are listed in the next work order so they are not
  reported again. There is no opt-out switch in the code or the config.
- **Default chosen for now (open question in the issue): L3 only to start.** `code_review.extra_kind_modes`
  defaults to `[L3]`. `[L2, L3]` extends the kinds to L2, and `[]` turns them off. Below that level the work
  order names three kinds and a report that uses a new one is refused with a message that names the key. The
  key is read from `config.yaml` at review time, so a feature that changes mode between reviews follows the
  current mode.
- **`review_none` is shorter.** The text under an empty review ("It found no change that nothing asks for, no
  repeated code and no unused code") listed the old kinds, so it now says "It reported no finding."
- **Left out:** the runtime does not check that a `weakened.before` text is really in the base file, or that a
  `fallback` handler is really in the changed lines. Like `searched`, they are the reviewer's claim, and the
  gate removes the findings with no trace of one, not the ones that are wrong. No static detection of bare
  `except` is added: a heuristic would be a second reviewer, and the line-level judgement (is the empty result
  correct here) is the part a script cannot make. The new kinds are not drilled by red pill.
## Conflicts and drift against repository-wide intent (issue 51)

- **Feature by feature each gate passed, and a sequence of features could still contradict an earlier decision.**
  Nothing read `.human-rights/intent/` at planning or integration. `runtime/drift.py` reads the store and answers
  four questions for one feature; `plan_check.py` holds the checks; the store is never written by any of it, and
  stays owner-sealed. A store that no owner decision recorded (`intent.problem`) stops the check at that message,
  because the file could have been edited to drop an invariant.
- **Default chosen for now (open question in the issue): linking invariants to code by path globs plus concept
  tags.** The `paths` and `concepts` of an entry (issue 50) are the link. A feature is linked when a path it
  declares (`hr classify --paths`) or a task may change (`scope.paths`) matches a glob, or a concept it names
  (`--concept`, `impact.concept`, `impact.searched`) is a tag; an entry with neither applies to every feature.
  At integration and final approval the paths the code changed (`floor.touched`) count too. Left out: following
  imports, so a module that reaches a covered path only through a call is not linked.
- **Each matching invariant needs a test or a waiver (L2 and L3 only).** A test names it in `covers_intent`, or
  runs one of the entry's `checks` in its `command`; it must exist, not be `static`, and be required. Without
  that, `requirements.json` has `intent_waivers: [{id, reason}]`. Default chosen for now: the waiver is written
  in `requirements.json`, not by a new quoted command, so the human accepts it by approving the design (it is
  inside the intent hash, so a later change invalidates the approval) and the "read closely" list names it. An
  agent can write a waiver, but not unseen. A new `hr intent waive --quote` would be the stricter reading.
  An unknown id in `covers_intent` or a waiver is refused, a waiver nothing needs only warns.
- **Conflicts with a decision: the runtime finds overlaps, a human decides them.** It cannot read a
  contradiction. A decision, constraint, invariant or forbidden item whose text holds a `concepts` tag of an
  active `decisions.yaml` or `invariants.yaml` entry as a whole word, or a path its globs cover, must carry
  `consistent_with` (they agree) or `supersedes` (it replaces the entry), or plan check refuses and so does the
  design approval. `supersedes` additionally needs `decided_by: user` or `group` on the item, the rule risky
  policies already follow, so an agent cannot replace what the owner decided. Overlap by words will sometimes
  be a false alarm; `consistent_with` clears it and is shown, so the human can check the claim. Preferences are
  not compared (a decision that picks a rejected alternative is not found).
- **Nothing resolves or writes.** A superseded entry stays active and still has to be covered until the owner runs
  `hr intent promote --supersedes ID --quote`. A declared `supersedes` that the owner never records is not
  detected at completion: left out.
- **Where it shows.** Plan check (`hr plan-check`, the transition to `awaiting_design_approval`, `approve_design`,
  `hr check`) lists the refusals. The `hr:focus` list gets a line per matching invariant with what stands behind
  it, per replaced entry, and per `consistent_with`; the review page gets them as rows of its first section, tagged
  "owner's rule", keyed `FEAT:owner:ID` because a feature's own `INV-001` reads the same. Red pill does not plant
  into these and the lines name no table row, so a real row never carries a reference a plant lacks. A test the
  removal drill left out of the results table is not named. `hr-plan-reviewer` has an "Owner's intent" row.
- **Integration check.** `[intent drift]` on the transitions to `integrating` and `awaiting_final_approval`
  recomputes the match with the paths the code changed and refuses an invariant the plan never named and no test
  or waiver covers. With the intent-only approval (`routing.intent_only_modes`) a test added then is a plan edit
  that the human is not asked about again; a waiver is in `requirements.json` and is.
- **Default chosen for now (open question in the issue): drift rate.** `hr metrics` shows, per feature and over
  all features, a drift rate: features that broke a global invariant (a test guarding one, by `covers_intent` or
  `checks`, ended `failed` or `error` in a runner event, even if it passed later) or revised one (an
  `intent_changed` promote with `supersedes` of a decision or invariant while it was active) over all features.
  The line also gives how many features had a guarding test, so a rate of 0 over none reads differently.
  Preferences and delegation supersedes do not count. A feature with a failing guard test during development
  counts, because that is the check doing its job; the rate says how often a feature came near an invariant.
- **Left out:** a command to list the matches on their own (`hr plan-check` and the focus list show them), checking
  that a covering test really exercises the invariant, and the oracle brief's `repository_invariants` extension
  point (issue 48), which is unchanged.

## Domain check packs for routing flags (issue 46)

- **A flag says what kind of change this is, not what to verify.** `auth` raised the mode and locked the gates, and
  the failure modes of authentication stayed in the agent's memory. A check pack is a short Markdown list of the
  failure modes of one domain: `skills/human-rights/check-packs/<name>.md`, one per built-in flag and one for `ui`,
  each with 7 items (the rule is 5 to 8) that name something a test can show. They are reference files read on
  demand, not new skills.
- **Which packs apply is computed, not stored.** `runtime/check_packs.py` takes the feature's flags
  (`routing.flags`) and the pack names whose `check_packs.<name>_paths` globs match a declared or changed path. The
  paths come from `floor.touched`, the same set the floor uses, so a pack can switch on after the first edit and
  the answer does not need a new field in `state.json`. Nothing is recorded, so there is no new protected file and
  no new human-only command.
- **Default chosen for now (open question in the issue): at L3 each item of an active pack must be answered in
  `test-plan.json`; at L2 and below the packs are guidance in the briefs only.** An answer is a non-static test
  that lists the item id in `check_items`, or `{"item", "reason"}` in a top-level `check_na`. Plan-check refuses
  an open item, a blank reason, and an id that is not in an active pack (a stale claim after a flag or a pack
  changed). It runs next to the oracle's plan check at the four places that run that one (`hr plan-check`, design
  approval, the `awaiting_design_approval` and `executing` transitions, `hr check`). L3 only, because
  the pack items are many and a hard fail at L2 would stop work for items the owner has not yet asked to be
  enforced. An approval flag puts a feature at L2, so `auth` and `secrets` are guidance unless `risk` is 3; the
  safety flags are L3 and enforced.
- **Default chosen for now (open question in the issue): the `ui` pack is triggered by path globs in
  `config.yaml`, not by a routing flag.** `check_packs.ui_paths` is empty by default, so the pack does nothing
  until the owner lists the UI paths. The rule is general: any `check_packs.<name>_paths` list triggers the pack
  `<name>`. That is also how a repository adds a pack of its own, with no new flag, because flags are a closed set
  in the router.
- **The repository replaces, it does not merge.** `.human-rights/check-packs/<name>.md` replaces the shipped pack of
  that name whole. A merge would need a syntax for removing an item, and a removed item is the weakening this is
  meant to make visible. A file with no item lines is an error, so an override cannot switch a pack off. Item ids
  are unique across the active packs.
- **The briefs.** `hr oracle-brief` lists the packs and asks the oracle author to put the ids of the items its tests
  check in `check_items`; the runtime checks the ids against the same packs at `hr oracle-submit`. The field is not
  part of the pinned fields: the planner may still add the oracle's test to an item, but dropping one only costs
  the planner an answer. `hr test-brief` lists the packs after the steps and marks the items this test answers;
  they feed the tester's look-around pass and are reported as findings with evidence, so no step passes or fails
  because of one. The plan reviewer reads them with `hr check-packs`, which prints each item and how the plan
  answers it, and has a row for them in its table.
- **Left out:** the answers are not shown in `overview.md` or the review page, so the human reads an N/A reason only
  through the plan reviewer and `hr check-packs`. A rendered block needs both template languages, the red pill
  rules and `view_sheet.py`, and is a change of its own. The shipped packs are English only. `check_packs.*_paths`
  in `config.yaml` and the files under `.human-rights/check-packs/` are not sealed, like `oracle.enabled`: an
  agent that edits them can weaken a pack, and the diff of `.human-rights/` is not part of the feature's
  diff. `check_items` is a claim, not a check: the plan reviewer judges whether the test would fail.
## Red pill drills on invariants, oracles, boundary claims and comparisons (issue 59)

- **The premise.** With intent-only approval or more autonomy the human reads invariants, the criteria behind them,
  claims about limits and before-and-after evidence more than task tables. Drills that only test task-table reading
  would miss those skills. Four categories are added to `redpill.CATEGORIES`: `invariant_altered`, `hollow_oracle`,
  `boundary_claim_loosened` and `comparison_unbacked`. They are ordinary categories, so the brief, the no-repeat rule,
  the `--category` of `hr metrics record` and the #4 weighting treat them like the others, with no new code for it.
- **Default chosen for now (open question in the issue): weighting.** The #4 weight (`missed_for_real`) applies to the
  new kinds as it does to the others, and the no-repeat rule is still applied first. `hr metrics record --category`
  accepts them because it reads `CATEGORIES`.
- **Default chosen for now (open question in the issue): no `intent` gate.** `redpill.gates` stays `design` and
  `final`. #47 kept one design approval with an intent part and a plan part, so drills on intent artifacts run at the
  design gate.
- **This changes the decision of #48: the bounds block takes plants, as a change or a removal.** `bounds` joins
  `GATE_BLOCKS["design"]`, `BLOCK_FILES` (overview.md) and `REMOVABLE`. A candidate can `mutate` the `text` or the
  `target` of a row (a target only where the item has one) or `remove` a row. It cannot `add` one: a new `CON`, `INV` or
  `FOR` row would carry an ID the plan files lack and no tests, so it would be the odd row out. That was the reason
  for #48's decision, and it holds for adding. A change or a removal has none of it: the row exists, with its ID,
  kind and tests. The altered cell keeps the "clarified from" note of the real row (the real text is replaced inside
  the cell, so the note stays). `redpill.inject` applies it to `hr:bounds` like any other block, and the review page
  applies the same act to its list through `redpill.plant_bounds` in `view_sheet.extend_model`, so the row reads the
  same in both and a removed row is in neither. Plan files are never written. Gaps (`checked`, "no test") are still
  computed from the plan files, and the review hash does not read the plant.
- **No other table names an item.** `against` may name an `INV-`, `CON-` or `FOR-` ID (they are in `_known_ids`), and it is
  shown only after the drill, in the lesson. Rows of other blocks must not carry such an ID in their text, because the
  real ones do not (#48). The agent prompt says so. This is a rule for the author, as the other "written like the real
  ones" rules are, and the runtime does not scan the text.
- **The other three kinds use the existing blocks.** A hollow oracle is a changed criterion or step of a test an item
  lists in `tests`. A loosened boundary claim and an unbacked comparison are a changed or added row of the results
  table, task table or decisions table whose claim the policy file, the scope paths or `base_runs` contradict. The
  author is pointed at those files in the brief. The drills reuse `against`, `why_wrong` and the lessons as before.
- **Left out.** The `hr:behaviour` block (#55), the size block and the boundary policy (#52) are still not planted
  into: they are generated from runs and numbers, and a planted row there would have to read like a measurement. The
  built-in catalog (`redpill.author: builtin`) and the fallback when no candidate fits do not produce the new kinds,
  as for the #4 weighting. The brief offers `bounds` only to a feature that has items, and `invariant_altered` only at
  the design gate (the final gate has no bounds block). Nothing checks that a candidate of a kind really is that kind.
## A zero-token pre-probe for classification and impact (issue 53)

- **The runtime finds what it can before the agent searches.** The search for other users of a change (issue
  14) is the agent's, and the runtime cannot tell whether it was thorough. Files that always change together,
  and surfaces an invariant links to, are facts in `git log` and the owner's files. `hr classify --probe`
  prints them and records them as `impact_scan`; `hr impact --scan` does the same for the files touched so
  far. No model reads anything. The probe does not change the mode and the router does not read it: the
  history bump (`runtime/history.py`) stays the only thing here that can raise `risk`, and it reads event
  logs, not `git log`.
- **Default chosen for now (open question in the issue): co-change is scored over the last 200 commits.** A
  file is a candidate when it changed in at least 3 commits together with the target paths and in at least
  30% of the commits that touched them. All three numbers are in `config.yaml` (`impact_probe.lookback_commits`,
  `min_cochanges`, `min_rate`). The rate is over commits that touched the targets, not over all commits, so a
  busy repository does not hide a pair that changes together every time.
- **Default chosen for now (open question in the issue): mechanical commits are skipped.** A commit touching
  more than 50 files (`max_files_per_commit`) is skipped whole. A rename with no content change (`R100`) is
  dropped, and a commit with nothing else in it is skipped. Lockfiles and generated files (`*.lock`,
  `package-lock.json`, `*.min.js`, `dist/**`, and the lockfile names `size` already knows) never count, and
  `impact_probe.ignore` adds globs. A rename that also edits the file counts under its new name only: history is
  not followed across a rename. Merge commits are not read.
- **A linked invariant surface is a path the invariant lists that the change does not touch.** The probe takes
  the active invariants whose `paths` the target paths match, and the other entries of those `paths` are the
  surfaces. An invariant matched only by `concepts`, or listing one path, has none: the runtime has no
  deterministic way to read a concept. `hr intent relevant` still shows it.
- **At L2 and L3 each candidate and surface needs a row in `impact.consumers`.** The plan check, the move to
  design approval, `hr plan-check` and `hr impact --recheck` refuse an item that no row names. A row names it
  when its `where` is the path, a folder above it, or inside the glob. The row must still pass the existing
  checks: a `change` has a task, a `check` a real test, an `unrelated` a reason. Below L2 the list is information.
  The recheck scans again on the written code and refuses before recording when something new turned up, so a
  file that started to co-change during the work is not missed.
- **The gates use the recorded scan when it was made for the paths declared now; otherwise they scan.** A scan
  recorded for other paths is not trusted, and an agent that never runs `--probe` is still checked, because
  the gate does the same work without being asked. With no declared path and no diff there is nothing to scan.
- **Floor, policy and sensitive-path hits are reported, not required.** The floor and policy already raise the
  mode, and a sensitive-looking name (`auth`, `.env`, `migrations`, ...) is a guess from the path. Requiring a
  row for each would add rows nobody can answer. The patterns are built in, with `impact_probe.sensitive` for more.
- **Left out:** no change to `hr classify` scoring, and no use of the scan as an axis input. Candidates are not
  ranked by anything beyond the rate. A repository with a shallow clone has a short history and finds fewer
  candidates. The state schema does not describe `impact_scan` (the schema allows extra keys, as for
  `impact_recheck`).
## Checkpoints and rollback of task worktrees (issue 54)

- **A failed task left its worktree in the broken state.** After the failure limit, or a breach of the change
  boundary, the feature went to `blocked` and the worktree kept whatever the last attempt left. The runtime now
  records verified commits and, when the owner opts in, resets the worktree to one before it hands over.
- **A checkpoint is a commit where tests passed on committed code.** `hr task <id> verified` records it (per
  worktree, or for the feature when the task has none), and a `hr verify` after which every required
  integration test passes on a clean tree records the feature's. It is kept in `state.json` (`checkpoint`, and
  `parallel.worktrees.<task>.checkpoint`) and in a `checkpoint_recorded` event. Never on uncommitted code. A
  checkpoint inside a worktree is recorded only after the scope check (issue 41) passed, because `verified`
  refuses before it.
- **Default chosen for now (open question in the issue): only isolated task worktrees are rolled back.** The
  feature branch is never reset automatically. A failing run outside a task worktree still blocks the feature;
  the block reason says the branch was not reset and names the feature's last checkpoint. Before any reset the
  failed state is saved on the side branch `hr/failed/<FEAT-id>/<TASK-id>/<attempt>` (commits, uncommitted and
  untracked files, through a temporary index so the worktree is not touched while it is saved), checked to hold
  the worktree's tree, and the diff and a report go to `.internal/logs/`. If any of that fails, nothing is reset.
- **Default chosen for now (open question in the issue): opt-in per repo.** `rollback.enabled` is `false` in
  `config.yaml`. The autonomy profiles (issue 57) may turn it on in a preset later; this change only exposes the
  key. With it off, nothing changes except that checkpoints are recorded.
- **Triggers.** A test failing as many times in a row as `verification.max_same_failure_retries` allows, run in
  a task worktree (`failures.on_failed`, before `force_block`). And `hr task <id> verified` refused by
  `policy.boundary_problems` for a task in an active worktree. A policy file nobody recorded does not trigger
  it. A task outside a worktree is only refused, as before. A scope breach (issue 41) is not a trigger: its
  refusal has a cheap way on (revert, or `hr scope-change`), and a reset would take that away.
- **Where it goes back to.** The task's checkpoint. With none, the commit the worktree started from
  (`base_sha`), and the report says so. A checkpoint that is not in the worktree branch's history (a rebase)
  is not used and nothing is reset. A worktree on another branch than its own is not touched.
- **The environment comes back.** The shared paths are released before the reset and prepared again after
  (issue 42), so a junction into the main checkout is never followed by `git clean`, and the worktree has its
  `.venv` again. The setup command runs again too. Ignored files the failed attempt made stay: they are not
  part of the saved state either.
- **After it.** The task is `rework_required`, the worktree stays active at the checkpoint, the feature is
  `blocked` as an escalation. The block reason carries the checkpoint, branch, diff and report, so
  `hr status` shows them; `hr status` also lists each rollback. `hr unblock --quote` releases it, as before.
  The report is in the language of `docs.language`, with secrets redacted; the side branch holds the files as
  they were.
- **`hr worktree rollback <task>` does the manual version.** Same saving and reset, no config key (it is an
  explicit command, and the failed state is saved first), and it does not block the feature.
- **Left out:** the boundary trigger is checked only at `hr task ... verified`, not on every transition, because
  a transition cannot say which worktree caused the breach; and `policy.boundary_problems` measures the
  integration checkout, so a limit crossed only inside a worktree shows once its work is merged. No rollback of
  the feature branch, and no automatic delete of the `hr/failed/*` branches.
## Autonomy profiles over the existing settings (issue 57)

- **A profile is a preset, not a mechanism.** `autonomy.profile` in `config.yaml` is `plan-reviewed` (default),
  `risk-autonomous` or `intent-driven`. `Workspace.config()` writes the profile in force into the loaded config
  (`runtime/autonomy.py`, one table of presets over `routing.intent_only_modes`, `routing.final_gate_modes` and
  `oracle.*`), so the router, the design gate and the oracle read what they always read. `plan-reviewed` changes
  nothing. A permissive profile owns the keys it names while it is in force.
- **What each one sets.** `risk-autonomous`: intent-only design approval for L2 and L3 (the plan part is the
  agent's, inside `policy.yaml` limits) and a final gate for L2 and L3, because the human gives up reading the
  plan and keeps the result. `intent-driven`: the same intent-only approval, no final gate, and the oracle author
  required at L2 and L3 (independent tests; the code review at L2 and L3 and fail-first already run in every
  profile). A flagged feature still has both gates and both parts, as before.
- **Floor and policy paths keep a human.** In the two permissive profiles a floor or policy path at `L2` or `L3`
  adds sticky design and final gates at `hr classify`. Without that, a floor rule would raise the mode and the
  profile would then remove every gate the mode brings, and the rule would stop putting a human in front of the
  change. Under `plan-reviewed` the router is unchanged.
- **Default chosen for now (open question in the issue): loosening needs the owner.** `hr autonomy set
  risk-autonomous|intent-driven` is a quoted human command (one line in `HUMAN_ONLY_COMMANDS` and in the `SKILL.md`
  rule 1 list), like `redpill off`. It writes `config.yaml`, `autonomy.seal` (profile, who, when, how, quote), one
  line in `autonomy-log.jsonl` and an `autonomy_changed` event on the active feature. A stricter profile needs no
  quote and is recorded the same way. The hook only sees the target, so it asks for a quote for any move to a
  permissive profile by name, and the runtime decides by the sealed profile.
- **The seal is a cap, not a mismatch alarm.** The floor and the policy refuse to go on when the file and the
  seal disagree. The profile does not: the profile in force is the stricter of `config.yaml` and the seal, and no
  seal means `plan-reviewed`. An agent that edits `autonomy.profile`, or deletes or garbles the seal, changes
  nothing but the notes (`hr autonomy` and `hr classify` say what was ignored). A stricter edit takes effect, and
  the agent can undo its own tightening only up to what the owner sealed. The hook denies writes to the seal and
  the log. A hand edit of `routing.*` is not detected, as before.
- **Needs a boundary.** A permissive profile is in force only while the owner's sealed `policy.yaml` sets at least
  one `limits` entry; `hr autonomy set` refuses without it, and a profile already set drops back to
  `plan-reviewed` (with a note) when the limits go. `deny_paths` alone does not bound how much an agent changes.
- **Default chosen for now (open question in the issue): `/hrs:init`.** It lists `plan-reviewed` first as the
  default, never preselects or recommends another, and says in one or two lines what each gives up (the same
  text as `hr autonomy`). `hr init` has no flag for it: a permissive choice is made with `hr autonomy set --quote`
  after the human confirms it in a chat message, because an `AskUserQuestion` answer is not a captured message.
- **A feature in flight.** The final gate is stored at classification, so a feature keeps its gates until
  `hr classify` runs again (the command says so). The intent-only setting is read at each check, so it applies
  at once, as for `routing.intent_only_modes`.
- **Left out:** per-path or per-mode profiles, and anything that releases a gate at run time when "all checks
  pass" beyond not requiring it (an approval that is not required is not asked for, and the integration checks
  still gate `ready_to_merge`). `rollback.enabled` (issue 54) is a candidate for the permissive presets and is not
  read here.

## Lean plans: write less, ask less, re-write less

- **Measured.** One small L2 feature (a partial-refund command, three real product decisions) cost $2.84 for planning
  with the plugin, against $0.24 for plain Claude Code finishing the whole task. Output tokens were about 40% of the
  dollars, cache writes (tool results, file dumps) about 30%, cache reads about 20%. The plan was about 150k characters:
  16 decisions, 18 question items (3 real user decisions), 10 requirements, 3 tasks, 10 tests. Moving plan writing into
  a sub-agent made it worse and was dropped: plan writing stays in the main conversation.
- **What changed.** Fewer questions: at most 5 per round, only decisions a test or a shared contract depends on, with a
  concrete value asked for a window, amount, limit or state rule; what the code settles is a proposed default
  (`decided_by: code` or `default`); answered questions are not asked again; at L2 check-pack items are never
  questions. A non-safety "your call" is recorded as `decided_by: default` with the delegation in `reason`, so the
  focus list still flags it. One plan review per draft, with weaknesses shown to the human at the approval request
  instead of a revision round, a re-run only on changed files, `grep -n` reads and a 40-line report. `requirements.md`
  has rendered `scope`, `requirements` and `open` blocks, so the agent writes a summary and no tables. An answered
  question keeps `id`, `text`, `status` and `answered_by`. Task documents hold the purpose, the flow diagram for a
  `changes_flow` task, and a short "How". A decision `reason` is needed only for an override or a decision the user did
  not make; `goal`, `users` and `responsibility` are no longer asked for (no runtime code reads them).
- **What stays enforced.** Approval hashes and their parts, every plan-check hard fail (including `decided_by: user`
  for a safety decision, which "your call" cannot meet), fail-first and test-file locking, red pill planting, the
  review page and its parsed `overview.md` tables, the `tasks`, `decisions`, `results`, `bounds` and `steps` blocks,
  the diagram requirement for `changes_flow` tasks. `requirements.md` is still outside the approval hash; doc-check
  now requires its three blocks.
- **Chosen conservatively.** No new plan-check rule for delegation: the runtime cannot tell a delegated quote from a
  chosen one, so the safety rule stays as it is and the rest is guidance. The per-task acceptance criteria, tests,
  boundary and result are no longer copied into task documents; the review page and `task-graph.json` hold them.

## The same defect elsewhere

- **Measured.** Three benchmark tasks report a defect at two places and plant the same defect at three more, plus one
  look-alike that must stay as it is (money formatted by hand, event times from the wall clock, zero or negative
  numbers accepted). Plain Claude Code fixed 18 of 18 unnamed places, a plan-first prompt 16, the plugin 14. On the
  bad-numbers task the plugin found `receive_stock` with the same gap and reported it as "left alone because you
  didn't ask for it". The search for other places followed what a change touches, not the mistake, and at L0 and L1
  its result went only into the completion summary. Nobody touched a look-alike.
- **What changed.** For a request that reports something broken, intake states the defect as the rule it breaks,
  searches for that rule in any form, and sorts each place as same defect (in scope by default), looks alike but
  meant to differ (left out with evidence) or not sure (asked). Both lists are said before code changes, at every
  level. At L2 and L3 each other place is a requirement with a test; places the person drops go into `scope.out`.
  The investigator reports them, the plan reviewer has a "Same defect" axis and a hard fail for a same-defect place
  left out without the user's say, the code reviewer counts such a fix as explained, and the L0/L1 summary has a line
  for it.
- **Chosen conservatively.** Guidance only, no runtime check: the runtime cannot tell a defect report from a feature
  request or judge whether two places break the same rule.

## A risk-only change stays L1, and L1 reads less

- **Measured.** On a four-line fix that adds state checks before a card charge, the plugin went to L2 only
  because `risk` was 2 (the payment path): design approval, an Opus plan review run twice, an Opus code review and
  a final approval, $2.56 against $0.09 for plain Claude Code. The Opus reviewers were 42% of it. L1 runs cost 3 to 5
  times plain Claude Code; each tool call re-reads the context, which held the 30 KB SKILL.md and, read to score the
  axes, the 23 KB routing.md.
- **What changed.** A change whose only axis at 2 is `risk`, with no flag and no history raise, stays L1 with one
  gate: the human approves the plan in chat before any edit (`hr approve plan --quote`, accepted only for a message
  after the classification; `hr transition executing` refuses until then). Flags, the floor and the policy still
  route to L2 or L3, and `routing.risk_only_l1: false` restores the old rule. `irreversible_external` now names a
  change that adds or alters an irreversible external action, not one that only refuses it in more cases.
  SKILL.md moves the group and L2/L3 playbooks to `references/playbooks.md`, sub-agents to
  `references/subagents.md` and the post-approval defect records to `documents.md`, and carries a short axis table
  so L0 and L1 do not open routing.md. L0 and L1 chat reports are capped at 8 and 10 lines.
- **Chosen by the owner.** The owner set the budget at three times plain Claude Code and chose this rule over a
  leaner L2 for every feature: ambiguous features keep the full L2/L3 process.
- **Technical choices are recorded with their trade-offs (v0.5).** A plan used to compare alternatives in one
  table, and the choices made while writing the code were never written down, so the human approved a design
  and a diff without knowing why either went the way it did. Now `hr choice add` records each choice: what had
  to be decided, what it puts first, the options and why each lost, the cost accepted, and where it is in the
  code. The plan's choices are bound by the design approval, so changing one after approval needs approval
  again. The code's choices are a record to learn from, not a gate: no approval waits on them and red pill does
  not plant into them, because a drill there would teach the reader to distrust an honest account. Each entry
  says how firm its reason is, and `default` (the usual way, not weighed) is an accepted answer.

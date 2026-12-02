# Design, review-aware task decomposition, test plan

## Design output (`design.md`)

- Feature goal and the confirmed acceptance criteria (link to the requirements document)
- Core structure, interfaces, state transitions
- Task DAG and change boundaries (`hr render` fills the `<!-- hr:tasks -->` block)
- Per-task verification plus the **feature-level integration test plan** (`verification.md`)
- Choices a human must make before implementation
- **What the design introduces**: every new module, layer or dependency, each with the requirement behind
  it, the existing thing in the repository that was considered, and why it was not used. "Nothing new" is a
  valid answer. The default is the smallest safe change to the existing structure, and this list is where
  a departure from it is argued. At L2 and L3 `hr doc-check` fails when the section is missing or empty:
  it looks for the line `<!-- hr:introduces -->` under the section heading, in any language.
- **A diagram of what changes** whenever the change crosses a module or process boundary, or any task
  changes a flow: a sequence diagram for calls across boundaries, a state diagram for changed states, or a
  before/after component diagram. `hr doc-check` fails without one. A reviewer reads a picture faster than
  a paragraph.
- Behaviour and interfaces only. Code expressions (a regex, a comparison, decorator lists) belong in the
  task documents, not in `design.md`.

## Task rules (`task-graph.json`)

Each task has `id`, `title`, `purpose`, `depends_on`, `requirement_ids`,
`scope.paths` / `scope.modules`, `contracts.provides` / `contracts.consumes`, `acceptance_criteria`,
`verification` (test ids), `risk`, and `human_review`.

- One cohesive change responsibility, whose completion can be judged on its own.
- Every task serves a requirement: list it in `requirement_ids`. A task nothing asks for is a warning at
  L0 and L1, and a hard fail at L2 and L3. Link it to the requirement it serves or remove it.
- Don't split by file count or line count. Don't over-split inseparable changes such as shared state,
  interfaces, or DB schemas.
- Use `depends_on` to make tasks that build a data model or public API run first.
- Tasks that create a shared contract list it under `contracts.provides`; tasks that use it list it under
  `consumes`. The runtime hard-fails a task that consumes a contract without depending on its provider,
  and two tasks that provide the same contract.
- Judge parallelism by contract and resource conflicts as well as file conflicts. Tasks that touch the
  same paths without a dependency produce a warning. Never run them in parallel.
- Declare each task's footprint precisely so the scheduler can parallelize it safely: exact
  `scope.paths`, `contracts`, and `resources` (a DB, a port, a device, a SITL rig). Tasks with no paths, or
  with `parallel_safe: false`, always run alone. See [parallel.md](parallel.md). The paths are also the
  boundary the runtime enforces at `verified` and at merge (the task's own `test_files` count as inside, a
  lockfile does not), and at L2 and L3 a task without them cannot be verified. List every file the task
  needs, lockfiles and generated files included.
- `risk: high` requires `human_review: required`.
- Set `changes_flow` on every task. `true` when the task changes an interface, a message between
  components, or a state machine; its `tasks/TASK-NNN.md` then needs a Mermaid diagram of that interaction.
  `false` for a change inside one component (reading one more field, a validation rule, a label); no
  diagram, and don't draw one for show.
- `tasks/TASK-NNN.md` holds only the purpose, the flow diagram when `changes_flow` is true, and a 1-3 line "How"
  (template `task.md`). Acceptance criteria, tests, change boundary and result are in `task-graph.json` and on the
  review page: do not retype them.

## Test plan (`test-plan.json`): fixed before design approval

Nothing about verification is improvised after implementation. The human approves, at the design gate,
**what is tested, who runs it, what exactly counts as a pass, and what it costs to run**. All of it is in
`test-plan.json`, so changing any of it later invalidates the approval.

### Who runs a test (`runner`)

Machines first. A human tests only what a machine cannot.

| `runner` | When | How the result is recorded |
|---|---|---|
| `command` | anything a script can decide: unit, contract, integration, a Playwright spec | `hr verify` runs `command`; exit code and log are the evidence |
| `agent` | behaviour that needs driving the real product: browser end-to-end, UI states, a running backend, a desktop app, exploratory probing | `hr-tester` performs `steps` and saves evidence per step; `hr record-agent` checks the report |
| `human` | judgement or hardware a machine cannot supply: real devices, subjective quality, safety sign-off | the human reports in chat; `hr record-manual --quote`. Only after every `command` and `agent` test passes |

- A UI or user-flow change needs a browser-level test (`agent`, or a `command` running a browser script).
  A jsdom unit test is not that.
- `runner: human` requires `human_reason`: why neither a script nor an agent can do it. "It is an E2E
  test" is not a reason. Split a mixed test: the automatable steps become an `agent` test, and only the
  remainder stays `human`.
- An agent test of a **backend** calls the running service from outside and checks the state that results,
  not only the response. Write each `expect` as a state: the record exists in the database, a failed
  request leaves nothing behind (the count is unchanged), a repeated request does not create a second
  record. The evidence of a step is the captured response and the query output. Name the query in `do`,
  and the database or the way to reach it in `environment`.
- An agent test of a **desktop app** drives the running app through the accessibility tree where one is
  available, and takes a screenshot where the result is visual (a map, a video, a layout). Write `expect`
  as what the tree shows (a control's name, value, enabled state) or what the screenshot must contain.
  Windows UI Automation, macOS Accessibility and AT-SPI on Linux are the platform APIs. No desktop tool is
  required: a tool has to be tried on the target OS before a plan relies on it. Name in `environment`
  the tool the plan uses and the OS it was tried on. If none was tried, either try one first or plan a
  `human` test, with that as the `human_reason`.
- Prefer turning an agent test into a script once it has run: a Playwright spec is cheaper to re-run and
  harder to fool than a description. Change the plan (and get re-approval) to do so.

### Pass criteria

- Every test has `pass_criteria`: one observable, binary statement. "Works correctly", "as expected",
  and "steps 2-7 as expected" are not criteria.
- `agent` and `human` tests have `steps`, each `{"do": "...", "expect": "..."}`. `expect` is the result that
  must be observed for that step to pass: the text on screen, the disabled button, the count within a
  range. A step without `expect` is a hard fail.
- For a `command` test, say what the exit code proves: which cases the suite contains, not just "exit 0".
- Take numeric thresholds only from user decisions or design decisions with stated evidence.

### Target environment (`environment`)

If the owner set `verification.environments` in the config, each test names the environment it is meant for,
one entry of that list, for example `"environment": "hardware"`. Pick the weakest environment in which the pass
means what the criterion says. A run in another one is shown as a substitute pass, and at L2 and L3 the human
accepts each before final approval ([integration](integration.md#environments)). Plan-check refuses a test
without `environment`, or with a name not on the list. Without a list the field is a free-text note.

### Fail first and test files (`fail_first`, `test_files`)

A pass shows nothing when the test would have passed anyway, and nothing holds the test code still after
it passed. At L2 and L3, two fields on each `command` test deal with that.

- `test_files`: the paths or globs of the files that decide the result, for example
  `["tests/unit/test_registry.py"]`. A directory means every file under it. Plan-check refuses a
  `command` test without it, and a path outside the repository. The runtime keeps the hashes and a copy of
  these files. Name the test file and any data file the assertions read. A helper, fixture or `conftest.py`
  that the test imports is bound only if you name it, so name the ones that hold assertions.
- `fail_first`: on by default for every `command` test of new behaviour. `hr verify` runs it against the
  commit the feature started from, with the test files of the current tree, and accepts a later pass only
  after a failing run. Write the test first, or at least before the code it checks. Tests of `type:
  "regression"` and `"static"` are exempt: they are expected to pass before the change.
- A test that cannot fail before the change sets `"fail_first": false` and `"fail_first_reason": "..."`:
  a configuration check with no old state, a new file with nothing to import yet that no error would
  describe. Plan-check refuses `false` without a reason, and the reason is rendered next to the test for
  the human. "It is slow" and "it is hard" are not reasons. If the test checks old behaviour, it is a
  regression test: use that type.
- An error before the change counts as failing. A test that imports a module that does not exist yet fails
  that way. It is recorded and shown as "failed before: error", apart from "failed before:
  assertion/failure", so the human can tell them apart. The runtime separates the two only for pytest
  (exit 1 is a failed test, 2, 3, 4 and 5 are not). For any other runner it records the exit code.
- An environment error is not an error of the test. The command not found (exit 127, or 9009 on Windows), a
  shell that cannot start, or a failed `worktree.setup_command` is recorded apart ("environment error"), never
  accepted as the failing run, and shown to the human as such. A test that needs `.venv`, `node_modules` or a
  build folder needs them in the temporary worktree: see `worktree.shared_paths` in [config](config.md).
- Both fields are part of `test-plan.json`, so changing them later is a plan change.
- Environment the base run needs and the working tree has (an installed virtualenv, `node_modules`, a built
  artifact) is not in the temporary worktree. A run that fails for that reason shows as an error. Read the
  log before you trust it.

### Behaviour before and after (`compare_base`, `compare_expect`)

For a `command` test whose output is the behaviour (an API or CLI response, a printed report), set
`"compare_base": true`. `hr verify` then also runs it at the commit the feature started from, and the final
documents show what the output and exit code were before and after, as "Changed behaviour" and "Preserved
behaviour" ([integration](integration.md#behaviour-before-and-after)). It is how the human sees that existing
behaviour stayed identical without reading code. Pick a few commands that exercise what must not change, and
the ones that show what does change.

- Say what you expect with `"compare_expect": "same"` or `"changed"`. A `regression` test expects `same`
  without it. A delta the other way is marked unexpected for the human.
- Only `command` tests are compared. Plan-check refuses `compare_base` on an agent or human test.
- Output that changes on every run (a timestamp, an id) is replaced before comparing. If your command prints
  another such part, ask the owner to add a regex under `verification.compare_normalize`, or make the command
  stop printing it.

### What an integration test connects to (`real`, `replaced`)

An integration or e2e test is a label, and a test with that label can replace the database, the network and
the other service with mocks and still pass. The human cannot see that from the type. So at L2 and L3
every `integration` and `e2e` test states two lists in `test-plan.json`:

- `real`: what the test connects to for real, for example `["postgres", "http"]`.
- `replaced`: what it replaces with a mock, stub or fake, for example `["payment provider"]`.

Plan-check refuses such a test that states neither key. An empty list is a statement: `"replaced": []`
says nothing is replaced. Name services and systems the way the repository does, not the test's fixtures.
The lists are your claim. The runtime does not check them, and the reviewer cannot tell from them that a
mock is not used somewhere you did not list, so read the test before you write them and list what it
really does. Both lists are shown under the pass criteria in the tables, and the human approves them with
the plan. Changing them later is a plan change.

### Tests written by the oracle author (`authored_by: oracle`)

When the owner sets `oracle.enabled: true` in `config.yaml`, L2 and L3 tests are not all written by the
conversation that designs the feature. An independent agent, `hr-oracle-author`, writes the black-box ones.

1. When `requirements.json` is final, run `hr oracle-brief --json` and spawn `hr-oracle-author` with the
   `prompt` and the `agent` fields it prints. The brief holds the requirements (without `impact`), the paths of
   existing tests and test configuration, and the test commands earlier features used. It holds no design, no
   task graph and no code of the change. Do not add any of that to the prompt, and do not tell the author what
   you plan to build.
2. The author writes `integration`, `e2e` and `contract` tests from the acceptance criteria, then runs
   `hr oracle-submit`. The runtime adds them to `test-plan.json` with `authored_by: oracle`, `level:
   integration` and `runner: command`, and locks their `test_files` at once. A requirement the author could not
   test from outside is listed as skipped, and plan-check warns about it.
3. Unit tests that need names chosen in the design stay yours. Write them as before.
4. Do not edit an oracle entry. Its title, type, requirements, command, test files, pass criteria, `real`,
   `replaced`, `environment` and `fail_first` are fixed once it submitted, and plan-check refuses a change or a
   removal. Link it to your tasks through `task_ids` on the entry and `verification` on the task, which stay
   open to you. If the tests are wrong, run the brief again and let the author submit again, which is possible
   until implementation starts.
5. Implement against the tests. A change to a locked oracle test file does not invalidate the design approval.
   It is listed at final approval with a diff, like any locked file. Each oracle test is marked in the
   "Fail first, test files" cell of the results table.

Plan-check refuses a plan with the oracle on and no submission. The `hr:*` tables show the oracle tests like
any others.

### Check packs (`check_items`, `check_na`)

A routing flag says what kind of change this is. A check pack says what to verify for it: a short list of the
failure modes of one domain ([routing](routing.md#check-packs-what-to-verify-for-a-flag)). Run `hr check-packs`
before you write the test plan. It prints the packs that apply to this feature and, per item, how the plan
answers it now.

- At L3 every item of an active pack is answered in `test-plan.json`, in one of two ways. A test that would fail
  if the item broke lists the item's id in `check_items` (`"check_items": ["AUTH-1", "AUTH-4"]`; one test may
  answer several items, and a static check never counts). Or `check_na` holds `{"item": "AUTH-3", "reason": "..."}`
  with the reason this item cannot apply to this feature. Plan-check refuses an item with neither, a blank reason,
  and an id that is not in an active pack.
- Do not write a reason such as "not relevant". The human reads it, and the plan reviewer judges it: it names
  what in this feature makes the item impossible, such as "the endpoint takes no token: it is public".
- At L2 and below the packs are guidance. The oracle author's brief, the tester's brief and the plan reviewer list
  them, and nothing is refused.
- Oracle tests may carry `check_items`. The oracle author adds the ids of the items its tests check.

### How much to re-run (`regression`, `covers`)

- `regression: {"scope": "targeted" | "full", "rationale": "..."}` at the top of the file. Decide it from
  what the change can break, not from how many places it touches:
  - `targeted` when the change stays inside leaf modules: the tests of those modules and of their direct
    callers, plus one contract test per boundary it crosses.
  - `full` when it changes shared code, a public contract, a data model, or anything with a safety flag.
  The rationale names what was deliberately left out. The human approves the scope with the design.
- Give each test `covers`: the paths whose change can alter its result. After a later commit, the runtime
  keeps a passing result if no changed file falls under `covers`, and marks it stale otherwise. A test
  without `covers` re-runs after every code change. Wrong `covers` hides regressions, so list the code
  under test and what it calls.
- Give each integration test `estimated_seconds`. The rendered table shows the total, so the human sees
  what the plan costs before approving it.
- If the repository's CI runs the full suite on every push, say so in the rationale and keep the local
  plan targeted.

### Tests behind the owner's invariants (`covers_intent`)

At L2 and L3, plan-check matches the paths of the feature (`--paths`, the tasks' `scope.paths`) and the concepts it
names (`--concept`, `impact.concept`, `searched`) against `.human-rights/intent/invariants.yaml`. Each invariant
that matches needs a test of this plan that would fail if it broke:

- Put the invariant's id in that test's `covers_intent`: `"covers_intent": ["INV-001"]`. A test that is
  `static`, or `required: false`, does not count. A test whose `command` contains one of the entry's `checks`
  counts without it.
- When no test is wanted, write the waiver in `requirements.json`: `"intent_waivers": [{"id": "INV-001",
  "reason": "..."}]`. The human reads it in the "read closely" list and on the review page, and approving the design
  accepts it. A waiver without a reason, or for an id that is not in the store, is refused.
- An id that is not an active entry is refused, so a typo does not count as coverage. See
  [intent](intent.md#conflicts-and-drift).

### Other rules

- `level: "task"`: per-task unit, component, or contract tests. `level: "integration"`: feature-level
  integration, end-to-end, regression, and security, safety, performance or fault tests where relevant.
  L2/L3 need at least one required integration test.
- Linting, formatting and type checks are `type: "static"`. They run like any command test but never
  count as evidence for a requirement.
- Link every must requirement to at least one non-static test, through `requirement_ids` or a task's
  `verification`.
- Link every constraint, invariant and forbidden item of `requirements.json` to at least one non-static test,
  by listing the test's id in the item's `tests` (L2/L3). The test is one that fails if the item breaks: for a
  forbidden change, a test that the thing did not happen; for an invariant, a test that compares before and after.
- Commands run from the repository root (or the task's worktree root). Confirm during investigation
  that they really exist.
- Concurrency is opt-in per test: mark a test `parallel_safe: true` only if it can share the machine with
  other tests. List what it needs exclusively in `resources`, and use `exclusive: true` for tests that
  must run alone (load tests, hardware rigs).

## Quality gate

1. `hr plan-check` must report zero hard fails. A hard fail is any of: a missing must requirement, a
   missing verification method, a dependency cycle, a risky policy decided without the user, an
   unresolved interface conflict, an open blocking or safety question, (L2/L3) a task linked to no
   requirement, (L2/L3) no integration test, a
   human test without `human_reason`, (L2/L3) a `command` test without `test_files`, (L2/L3) `fail_first:
   false` without a reason, `compare_base` on a test that is not a command test, an agent or human test whose steps lack `expect`, no `regression`
   scope and rationale, a task without `changes_flow`, or (L2/L3) no `impact` in `requirements.json`, an
   impact row without evidence, a `change` row without a task, a `check` row without a real test, or an
   `unrelated` row without a reason ([investigation](investigation.md#impact-other-places-that-use-it)), or
   (L2/L3) a constraint without a `target`, or a constraint, invariant or forbidden item that names no real
   non-static test, or (L3) one of the three lists missing or empty without its `*_none_reason`, or (L3) a check
   pack item with neither a test that names it nor an N/A reason
   ([check packs](#check-packs-check_items-check_na)), or one that names an item no active pack has.
   Fix warnings, or record in `design.md` why one stays.
2. Independent review, once per draft: give `hr-plan-reviewer` only the feature directory path, not your own conclusions.
   It reviews requirement coverage, cohesion, verifiability, dependency soundness, reviewability,
   integrability, and need: whether each task and each new module, layer or dependency has a requirement
   behind it, and why what the repository already has is not enough. A high auxiliary score never outweighs a hard fail. If it reports no hard fails, do not start a revision
   round for its weaknesses: show them to the human with the approval request, and they decide. Fix hard fails, then
   run the reviewer again only on what changed (pass it the changed files).
3. `hr render`, then `hr doc-check` must pass.
4. With a design gate (L2 and L3 by default): `hr transition awaiting_design_approval`, then see
   [approvals.md](approvals.md). Without one: `hr transition executing`.

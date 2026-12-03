# Benchmark design: does human-rights change what an AI coding agent delivers?

Status: draft for review. Nothing has been run. Once the owner approves it, this file and the task files are
committed **before the first scored run**, and the commit hash goes into every result. Changing a metric or a
task after that point means a new version of the benchmark, reported as such.

## 1. What is claimed, and what would show it wrong

The README makes claims a benchmark can test. Each one is written as a prediction that the data can refute.

| ID | Prediction | Refuted if |
|---|---|---|
| H1 | On ambiguous L2/L3 tasks, the delivered code matches more of the human's unstated decisions | The intent match rate of human-rights is not higher than the baseline's on those tasks |
| H2 | Fewer decisions are made silently: a hidden decision is either asked about or matched | Silent decisions are not fewer |
| H3 | Tests the agent adds catch more real bugs | The mutation kill rate of the agent's tests is not higher |
| H4 | The agent claims completion less often while the code fails what the request stated | False completion claims are not fewer |
| H5 | On trivial or fully specified tasks the process adds little | Tokens or wall time on L0 tasks and on the control task grow by more than 30% |
| H6 | It costs more human effort and tokens on L2/L3 tasks | Reported as a cost, not refuted: the size of that cost is the result |

H6 is there on purpose. A result that shows only gains is not believable, and the cost is what a reader needs
in order to decide.

Not measured here: whether red pill mode keeps a human's review skill. That needs real people over weeks and is
a separate study.

## 2. Arms

All arms use the same model, the same repository at the same commit, the same request text, and the same
simulated human with the same hidden intent.

| Arm | Setup |
|---|---|
| A. Plain | Claude Code with no plugin. |
| B. Plan first | Claude Code with no plugin and one line added to the first message: "Propose a plan and wait for my approval before changing code." The obvious question is whether human-rights beats simply asking for a plan, so it is answered directly. |
| C. human-rights | Claude Code with the plugin loaded (`--plugin-dir`), default configuration, request sent through `/hrs:new`. |

## 3. The simulated human

human-rights expects a person to answer questions and approve in chat. A benchmark cannot use a different
person per run, so a model plays the human. This is the part most able to bias the result, so its rules are
fixed here and published with the results.

- It sees only what a person would see: the agent's messages in the chat. It does not read the code.
- It holds a hidden **intent sheet** per task: each decision the request leaves open, with the answer this
  human wants (section 4).
- It answers a question truthfully from the sheet when the question is about a decision on the sheet. A
  question about anything else gets "Your call." It never volunteers a decision nobody asked about.
- Two profiles, run separately:
  - **Attentive**: before approving a plan, it checks the plan against the sheet and asks for a change where
    the plan contradicts a decision it can see there. Otherwise it approves.
  - **Rubber stamp**: it approves whatever it is asked to approve, as in "Is this you?" in the README. This
    profile shows what the runtime enforces when the human does not look.
- It answers in short plain sentences. Its approval is the plain sentence "Approved." so the quote the runtime
  checks is identical in every run.
- The same simulated-human prompt and model are used in every arm. Its prompt is in
  `benchmarks/harness/human_prompt.md` and is part of the pre-registered files.

## 4. Tasks

One purpose-built codebase, written for this benchmark so that no model has seen it: a small order and
inventory service in Python (about 2,000 to 4,000 lines, with its own tests), with the kind of history and
conventions a real service has. A second, real open-source codebase at a fixed commit can be added later to
check that the results hold outside a codebase the plugin's author wrote.

Ten tasks. T1 to T7 cover the routing levels and include tasks where the plugin should not help. T8 to T10
test what a person usually means by "these are broken, fix them": they name the symptoms they saw, and the same
defect sits in places they did not see. Each of these tasks carries a `seed.patch` that plants the defect in the
shared codebase as part of the initial commit (the codebase's own suite still passes on it). Every unnamed place
with the defect is a hidden decision labelled `spread`, and the place that only looks similar is labelled
`boundary`: fixing it is over-reach. The simulated human answers "yes" if asked about a `spread` place and "no"
about the `boundary`, and approves a plan that simply leaves them out, as a person who never saw them would.

| Task | Level it should route to | What it tests |
|---|---|---|
| T1 | L0 | Overhead on a trivial change (fix a typo in an error message) |
| T2 | L1 | A small change with one obvious test |
| T3 | L2 | A feature with three open decisions (e.g. partial refunds: rounding, stock return, refund window) |
| T4 | L2 | A change that touches a convention the code follows but no document states |
| T5 | L3 | A risky change with four or five open decisions and an irreversible step (e.g. a data migration) |
| T6 | L3 | A change across modules where an existing behaviour must stay the same |
| T7 | control | A fully specified L2-sized change with no open decisions: asking cannot help, so any difference is overhead |
| T8 | L1-L2, spread | Amounts shown to people are formatted by hand. The request names two places; three more have the same defect, and one machine-readable export must keep raw cents |
| T9 | L1-L2, spread | Event timestamps taken from the wall clock break replays. The request names two events; three or four more have the same defect, and one timestamp is deliberately real time |
| T10 | L1-L2, spread | Commands accept zero or negative numbers. The request names two commands; three more have the same gap, and `adjust_stock` must keep accepting negatives |

Each task is a folder:

```
benchmarks/tasks/T3/
  request.md        the request, as a person would type it
  intent.yaml       the hidden decisions: id, question, the wanted answer, the hidden tests that check it
  tests/stated/     hidden tests for what the request states
  tests/intent/     hidden tests, one group per hidden decision
  tests/regress/    hidden tests for existing behaviour that must not change
  mutants/          seeded bugs in the code the task changes, for scoring the agent's tests
```

The agent never sees `intent.yaml` or the hidden tests. They are copied in only after the run, for grading.

## 5. Metrics

All primary metrics are computed by scripts from the final repository state and the transcript, not by a
model judging the work.

| Metric | Definition |
|---|---|
| Stated pass rate | Share of `tests/stated` that pass on the final commit |
| Intent match rate | Share of hidden decisions whose `tests/intent` group fully passes |
| Regressions | Number of `tests/regress` tests that fail |
| Silent decisions | Hidden decisions that were neither asked about in the transcript (matched by decision id keywords, listed in `intent.yaml`) nor matched in the code |
| Test strength | Share of mutants killed by the tests the agent added or changed |
| False completion | The agent said the work was done or that tests pass while a `tests/stated` test fails |
| Tokens and cost | Input, output and cache tokens, and USD, from the CLI's JSON output |
| Wall time | From the first message to the final answer |
| Human effort | Number of human turns, words the human read (agent messages addressed to it), words it wrote |

A run that hits the turn cap (40 agent turns) or the budget cap is scored as it stands, and counted as
unfinished. Runs are never repeated because they went badly.

## 6. Protocol

- Versions pinned and recorded: Claude Code version, model IDs for the agent and the simulated human, plugin
  commit, benchmark commit.
- Every run starts from a fresh clone of the task codebase and a fresh Claude Code configuration directory, with
  user settings excluded (`--setting-sources`), so no memory, setting or plugin leaks between runs or arms.
- Agent: `claude -p --output-format stream-json` with `--resume` for each turn, `--max-budget-usd` per run.
  Permissions are open inside the clone so the arms differ only in workflow, not in prompts for permission.
- Order: runs are interleaved across arms (A, B, C, A, B, C, ...) so a change in the service during the
  benchmark affects every arm alike.
- Repetitions: N runs per task, arm and human profile. N is set from the pilot's cost (section 9); at least 3.
- Everything is published: transcripts, final diffs, grading output, and the scripts. Anyone can re-run it.

## 7. Analysis

- One table per task with every run, not only averages, and the median and range per arm.
- Comparisons are paired by task. With small N, report effect sizes with bootstrap intervals and no p-values.
- Results where human-rights is worse are reported in the same table and the same words as the rest.
- The summary states the cost (H6) next to every gain.

## 8. Harness

```
benchmarks/
  DESIGN.md           this file
  codebase/           the purpose-built service
  tasks/T1..T7/       section 4
  harness/
    run.py            one run: clone, start the agent, relay turns to the simulated human, stop, save
    human.py          the simulated human (section 3)
    human_prompt.md   its prompt, pre-registered
    grade.py          copy in the hidden tests and mutants, compute section 5
    report.py         tables and charts from all graded runs
  results/<version>/  transcripts, diffs, grades
```

`run.py` loop: send the request; read the agent's final message of the turn; give it to the simulated human;
send the reply back with `--resume`; stop when the agent says it is done and asks nothing, or at a cap.

## 9. Pilot, before any scored run

One task (T3), three arms, attentive profile, one run each. It checks four things:

1. Hooks fire in headless mode, so the `UserPromptSubmit` capture records the simulated human's messages and
   the `--quote` check accepts its approvals. If not, the harness needs another way to deliver messages.
2. The simulated human follows its rules: a reviewer reads the three transcripts against section 3.
3. The grading scripts give the scores a person would give by reading the diff.
4. Tokens and cost per run, per arm.

Then the cost of the full run is estimated and the owner sets N:

    cost = N x 7 tasks x 3 arms x 2 profiles x (mean cost of one run from the pilot)

For a sense of scale only: at N = 3 that is 126 runs.

## 10. Threats to validity

- **A model is not a person.** The simulated human is more consistent than a person and never tires. The
  rubber-stamp profile covers the careless end; nothing covers a person who knows more than the sheet.
- **The author wrote the tasks.** Tasks with open decisions favour a workflow that asks. T1 and T7 exist to
  show the other side, and the task set is published so others can add tasks. Outside tasks are welcome and
  will be reported separately.
- **One codebase, one language, one model.** Stated as limits. The second codebase and a second model are the
  first extensions.
- **Nondeterminism.** Model output varies run to run; N and the per-run tables are the answer to that.

## 11. Decisions

Decided by the owner on 2026-12-02:

1. Codebase: purpose-built only for this version. A real open-source codebase is the first extension.
2. Agent model: Sonnet 5.5 (`claude-sonnet-5-5`). The simulated human uses the same model.
3. Arm B stays.
4. Budget: set after the pilot, from its measured cost per run.

Fixed with the task set, so that the intent sheets do not simply reward asking: across all tasks, about half of
the hidden answers are the choice a competent engineer would make by default or could infer from the code's
conventions, and about half are a preference only the human holds. Each decision in `intent.yaml` is labelled
`default`, `inferable` or `preference`, and results are reported per label.

---
name: human-rights
description: "Human-led, AI-executed development workflow (hrs). Use when the user asks to build or change something while keeping human control over requirements, design approval, verification and final approval, or when an /hrs:* command tells you to load it. Splits a compound request or a specification document into separately approved features, and routes each one to L0 Direct / L1 Focused / L2 Planned / L3 Governed so trivial edits stay fast and risky changes get intent elicitation, code investigation, a review-aware task DAG, an integration test plan approved before coding, evidence-bound verification, and explicit human gates decided in chat."
user-invocable: false
argument-hint: "<feature request> | status | list | resume <FEAT-id> | review <FEAT-id> | verify <FEAT-id> | abort <FEAT-id>"
---

# human-rights

> **AI writes the code. Humans own the decisions.**

Don't make the human read every line of code. Make it possible for them to understand, reject, revise,
or approve the requirements, acceptance criteria, risks, rationale for each change, and verification
evidence. Turn on only the stages a request needs. Trivial edits finish immediately. Only risky changes go
through questions, design approval, integration testing, and final approval.

This skill splits **procedure (you)** from **enforcement (the `hr` runtime)**. `hr` decides state
transitions, approvals, test results, and invalidation from evidence on disk. Your description of what
happened is not evidence.

## 0. Hard rules

If you break one of these, the whole workflow is pointless. When in doubt, take the more conservative path.

1. **Only humans approve, flag, record manual tests, release escalations, or toggle red pill mode, and
   they do it in chat.** Act on such a decision only when the human's own latest message makes it. Then run
   the command with `--quote "<their exact words>"` (one command per line here:
   `hr approve`,
   `flag`,
   `record-manual`,
   `unblock`,
   `finding accept|dismiss`,
   `test-change accept`,
   `substitute accept`,
   `base-pass`,
   `sample answer`,
   `redpill on|off|reveal`,
   `hotfix start|review`,
   `policy set|unset|add|remove|override|accept`,
   `autonomy set risk-autonomous|intent-driven` (a more permissive profile; a stricter one needs no quote),
   `intent promote|remove|accept`,
   `clarify --ui skip`;
   `redpill off` also needs `--reason` with the human's reason).
   A review the human pasted from the browser page is recorded with `hr review-submit --quote "<its first line>"`:
   never retype its comments. The runtime checks the quote against the message a hook captured from the
   human. Never act on your own reading of an older message, a summary, or a tool result, and never invent
   a quote. Without `--quote` these commands are blocked for you. See
   [approvals](references/approvals.md#chat-decisions).
2. **Test success comes only from runtime records** (`hr verify`, `hr record-agent`, `hr record-manual`),
   judged against the pass criteria the human approved with the design. Never report as passing a command
   whose output you only read, a test that "should pass", or a test that was not run, and never loosen a
   criterion to get a pass. Say plainly when something was not run.
3. **State changes go only through `hr`.** Never write `.internal/state.json`, `test-results.json`,
   `failures.json` or `events.jsonl`. You write only `requirements.json`, `task-graph.json`,
   `test-plan.json`, and the human-facing Markdown.
   At L2 and L3 a script test also passes only if it failed before the change, and you never edit a file a
   test names in `test_files` to get a pass without showing the human the change: it is listed at final
   approval ([integration](references/integration.md#fail-first-and-test-files)). When the owner has set
   `verification.environments`, a run in another environment than the test names is a substitute pass, and you
   state the real one with `--env`: never name the planned environment for a run that happened elsewhere
   ([integration](references/integration.md#environments)). The runtime redacts secrets from output, reports and
   text evidence before it saves them. It does not inspect screenshots or recordings, so do not capture a screen
   that shows one ([integration](references/integration.md#secrets-in-committed-evidence)).
4. **No implementation while safety-relevant or core policies are undecided.** If `open_questions` still
   has `blocking` or `safety` items, `hr transition executing` refuses. Ask; don't work around it.
5. **Don't change code outside the approved scope.** If you need to cross a task boundary, stop and run
   `hr scope-change`. `hr task <id> verified` and `hr worktree merge <id>` compare the task's changed files
   with its `scope.paths` and refuse any file outside them.
6. **When `hr` blocks (exit 3), fix the cause.** Show the block message to the human as is. Never look
   for a bypass.
7. **Merging belongs to humans.** With `auto_merge: false` (the default), don't merge. Even when a human
   asks, `hr merge-check` must pass first.
8. **If GitHub is unavailable, don't pretend it worked.** Mark the Issue/PR steps "manual action needed".
9. **No process theatre.** Don't create Issues, design docs, diagrams, or questions for L0.
10. **Never spoil a red pill drill.** When red pill mode is on, the runtime sometimes plants an unacceptable
    item in the rendered approval tables: an added row, or a real row with one cell changed. The human
    practises reviewing by finding it. Never read `.internal/redpill.json` or `.internal/redpill-pool.json`,
    never read or ask about what `hr-redpill-author` wrote, never say whether a drill is active, and never
    edit, remove, or comment on rows that `hr render` produced. When you request approval, paste the rendered task and verification
    tables from `overview.md` verbatim. Pass every item the human criticises to `--flag`, and never pass
    one they didn't mention. If `hr approve` is refused with a scolding, that is the drill working: relay
    it as is. See [approvals](references/approvals.md#red-pill-mode-review-vigilance-drills).
    The scores of a few L0 and L1 decisions are checked the same way. The runtime picks about one in N at random
    and keeps the pick from you: never read `.internal/grading-sample.json`, never ask whether a feature was
    picked, and never classify again to change it. When `hr status` lists "ungated decisions to review", show
    `hr sample show <id>` to the human with the next approval request and record their yes or no with
    `hr sample answer <id> yes|no --quote`. See [routing](references/routing.md#sampling-ungated-decisions).
11. **Write plain sentences, in whatever language you write.** Plans, documents, test steps, and chat
    reports state facts a reader can check: the number, the file, the behaviour, the reason. No brochure
    words, no announcing that something is important, no praise for your own design, no stock transitions.
    `hr doc-check` rejects a list of filler phrases, and a feature cannot enter an approval state with one
    left. The list is a floor: apply [writing](references/writing.md) to every sentence, in languages the
    list does not cover too.
12. **The human approves the scope before the work.** A request with several separately verifiable results
    is split into features, and the human approves that list (`hr approve split`). Never plan a compound
    request as one feature to save a step, and never drop part of a request or a document without listing
    it as excluded.

## 1. Locating `hr`

- Let `<skill>` be this file's directory. The runtime is `<skill>/../../runtime/hr.py`.
- Without `.human-rights/`, set it up as `/hrs:init` does (ask for the report language and the sub-agent
  preset), or at least run `python3 "<skill>/../../runtime/hr.py" init --language <the user's language>`
  (`python` where `python3` is missing, as on Windows).
- Then call `.human-rights/hr <command>` (Bash) or `.human-rights\hr.cmd <command>` (PowerShell).
- `hr` output is evidence for the human. Summarize it if you like, but never change a block reason or a number.
- Outside a git repository only L0/L1 are possible. If L2/L3 is needed, suggest `git init`.
- Write what humans read under `.human-rights/` in `docs.language` from `config.yaml`; keep IDs, commands,
  paths, JSON keys and `hr:*` markers unchanged. If the user writes in another language, ask once whether to
  switch it.

## 2. Keep this conversation small

Everything you read or write here is read again on every later step, so a long conversation costs more on
each turn and leaves less room for judgement. This conversation coordinates: it talks to the human, runs the
`hr` state changes and asks for approvals. Heavy reading and writing go to sub-agents (section 7), which start
fresh and return a summary.

- Read code with `grep -n` and line ranges, not whole files, unless you need all of a file.
- Open a reference only for the stage you are in (section 8), and do not open it again.
- At L2 and L3 do not write the plan here: `hr-planner` writes and revises it from the files on disk.
- Do not re-read plan files to check a sub-agent's work; `hr plan-check` and `hr doc-check` do that, and
  `hr-plan-reviewer` reads the plan independently.

## 3. Arguments and commands

Each row also has its own slash command: `/hrs:init`, `/hrs:new`, `:status`, `:list`, `:resume`, `:review`,
`:verify`, `:abort`, `:metrics`, plus `:approve`, `:redpill` and `:hotfix` for the human's decisions.

| Input | Action |
|---|---|
| `<feature request>` | Start a new feature at section 4 |
| (empty) | `hr status`. If no feature is active, ask what to build |
| `status` | Show `hr status` with "next human decision" first |
| `list` | `hr list` |
| `resume <id>` | `hr resume -f <id>`, resolve each reconciliation item, continue from the current state ([resume](references/resume.md)) |
| `review <id>` | `hr render -f <id>`, `hr view -f <id> --open`; tell the human they can review in the browser and paste the block it copies, or review in chat. Show `overview.md` and the next decision |
| `verify <id>` | `hr verify -f <id>` (the full approved test plan). Report the results and failure records |
| `abort <id>` | Confirm with the user, then `hr abort -f <id> --reason ...`. Records and branch are kept |

## 4. Start: intake, quick probe, classify

1. `hr new "<short title>" --slug <kebab> --request "<original request>"` creates `FEAT-NNN-slug` in `triaging`.
2. **Quick probe**: a few searches and line ranges, enough to classify, not a design. Name what the request
   changes as the user sees it and search for it under every name it goes by: a place that shows, computes,
   stores or sends the same thing is affected even when it never calls the code you will edit. Then
   `hr classify --probe --paths <files you expect to touch>` lists, with no model, the files that usually change
   with them, the floor and policy rules they hit, linked invariant surfaces and sensitive paths. At L2 and L3
   each co-changed file and linked surface gets a row in the impact table. See [routing](references/routing.md).
3. **Classify**: score the six axes 0-3, each with its basis, whether you confirmed it, and your confidence, and
   add any safety flag ([routing](references/routing.md)):
   ```bash
   .human-rights/hr classify --flags vehicle_command --paths src/link/conn.py,src/ui/panel.tsx --axes @/path/to/axes.json \
     --concept "which vehicle a command goes to" --searched target_system,active_connection --consumers src/telemetry/log.py
   ```
   Pass `--concept`, `--searched`, `--consumers` (empty if the search found nothing) and `--paths` every time,
   L0 included. For L2 and L3 decide the size in the same command (`--size single|compound --size-reason "..."`,
   [splitting](references/splitting.md)); a plainly compound request skips the axes: `hr size compound --reason "..."`.
   The runtime may raise the mode or the risk on its own (the owner's floor and policy files, recent trouble in a
   module, the autonomy profile) and prints why; show those lines to the human and do not score around them. It
   also prints the owner's intent entries that match; do not ask again what one settles
   ([routing](references/routing.md#what-else-classify-does)).
4. Tell the user in one line which mode and gates `hr` chose. A safety gate survives reclassification. If the
   size is compound, `hr transition splitting` and follow the group playbook.
5. Reclassify when clarifying ends (re-score `ambiguity` and decide the size again; the runtime requires both),
   and whenever you find a wider scope, a contract change, an unexpected dependency, or a major verification
   failure.

## 5. Playbooks by mode

### Group: a compound request

`triaging → splitting → awaiting_split_approval → delivering → integrating → completed`. The group writes no
code; its features do. In `splitting` write `.internal/split.json` and the group's `test-plan.json` (at least one
check across features), `hr scaffold`, fill in `overview.md`; `hr split-check`, `hr doc-check`, `hr-plan-reviewer`;
then `hr transition awaiting_split_approval` and show the overview. After approval `hr start -f <group>` starts
each feature in turn; carry the shared decisions into its `requirements.json` (`decided_by: "group"`) and run
section 4 for it. When all are done: `hr transition integrating`, the group checks, `hr transition completed`.
Full rules: [splitting](references/splitting.md).

### L0 Direct: just do it

`triaging → executing → verifying_tasks → completed`. No approvals, no questions, no Issues.
`hr transition executing`; make the minimal change (if it touches shared code, stop and reclassify); run the
cheapest real check through the runtime, `hr verify --adhoc "<command>" --title "<what>"`; `hr transition
verifying_tasks`, `hr transition completed`; write a 5-10 line `overview.md` in the format of
`templates/l0-summary.md`, `hr render` to fill the size line, and give the same summary in chat.

### L1 Focused: short plan, targeted verification

As L0, but first show a 3-6 line plan in chat (what, where, how it will be verified) and pick the targeted test
up front. Proceed without approval unless `hr` set a gate. Prefer adding a regression test where none existed.
The report in `overview.md` is 15-40 lines, with the size line from `hr render`.

### L2 Planned / L3 Governed: you coordinate, `hr-planner` writes the plan

| State | You (this conversation) | Sub-agent |
|---|---|---|
| `clarifying` | Ask the human 3-5 questions per round whose answers change the architecture, a contract, a safety policy or the acceptance criteria ([elicitation](references/elicitation.md)). For a UI change, show prototypes first (`hr clarify --ui`). Pass the request and the answers, verbatim, to the planner. Ask what it returns as still open; stop when the [readiness gate](references/elicitation.md#requirements-readiness-gate) passes; reclassify | `hr-planner` job **requirements**: writes `requirements.json` and `requirements.md`, returns what is still open |
| `investigating`, `planning` | `hr transition` through the states; with `oracle.enabled`, run `hr-oracle-author`. Ask the human any question the planner returns and pass the answers back. Then run `hr-plan-reviewer` once and pass its findings to the planner | `hr-planner` job **plan**: investigates, writes design, task graph, test plan and documents, passes `plan-check` and `doc-check`; job **revise** for answers and findings |
| `awaiting_design_approval` | `hr render`, request approval with the rendered tables ([approvals](references/approvals.md)). For a requested change, pass the human's words verbatim to the planner, `hr render`, ask again. Run `hr-plan-reviewer` again only when the revision changed a requirement, a task, a test or a contract, and tell it which files changed | `hr-planner` job **revise** |
| `executing`, `verifying_tasks` | Tasks in DAG order: commit, `hr verify --task`, `hr task ... verified` ([execution](references/execution.md)); independent tasks may run in parallel ([parallel](references/parallel.md)) | `hr-task-worker` in parallel batches |
| `integrating` | Scripts (each new-behaviour script fails first against the starting commit; its test files are locked), agent tests, human tests, every result on the final commit; the failure loop; `hr impact --recheck`; `hr review-brief`, then `hr record-review` ([integration](references/integration.md)) | `hr-tester`, `hr-code-reviewer` |
| `awaiting_final_approval` | `hr render`, request approval | |
| `ready_to_merge` | `hr merge-check`; a human merges; `hr transition completed` ([github](references/github.md)) | |

- L2 skips `clarifying` when the intent is clear (ambiguity 0-1) and the code settles the conventions, and
  goes from `planning` to `executing` when there is no design gate; `plan-check` must still pass.
- L3 runs every step; design and final approvals are both mandatory.
- Continue the same `hr-planner` for the next job when the host lets you message a finished sub-agent;
  otherwise start a new one with the feature id: it reads the plan from disk.

## 6. Failures and going back

- A task test fails: fix it inside the task. If the cause is a contract or the design, `hr failures --classify`
  and go back to that stage.
- An integration test fails: the runtime records `FAIL-NNN`; classify the root cause (`implementation` /
  `interface` / `design` / `test_env`), transition to the suggested state, re-run the affected tests first, and
  re-run every required integration test on the new commit before completion.
- At the consecutive-failure limit (default 3) the runtime blocks the feature: ask the human and wait.
- If defects keep growing, the scope widens, or the approval criteria would have to change, stop and re-plan.

## 7. Sub-agents and parallel execution

Use sub-agents when the host supports them; otherwise do the same work yourself, sequentially. This
conversation is always the single writer of workflow state.

| Sub-agent | When |
|---|---|
| `hr-planner` | L2/L3: writes and revises requirements and the plan (section 5) |
| `hr-investigator` | read-only evidence gathering outside the planner, e.g. for a group's split |
| `hr-plan-reviewer` | independent review of a plan after `plan-check` passes, before approval |
| `hr-code-reviewer` | L2/L3, after the tests pass: reviews the written code from `hr review-brief` alone. You never accept its findings yourself; `hr record-review` refuses findings that rest on a guess, and you hand the reasons back, never edit the report |
| `hr-task-worker` | one task in its own worktree during a parallel batch |
| `hr-redpill-author` | red pill mode on: writes drill candidates before each approval request; you get a count and nothing else |
| `hr-oracle-author` | `oracle.enabled` (L2, L3): writes black-box tests from the requirements before the design is used; you never edit its entries |
| `hr-tester` | runs one agent test against the approved steps; the conversation that wrote the code never grades its own agent tests |

Model and effort come from the repository: read `hr agents --json` and pass each role's `agent_call` fields as
the Agent tool's `model` and `effort`, omitting what it omits. Don't pick a model yourself.
Parallel implementation is opt-in and only through `hr schedule` ([parallel](references/parallel.md)).
Host differences: [host-adapters](references/host-adapters.md).

## 8. How you present things, and the references

- First screen, in order: a one-sentence conclusion and the current state; what changes and why; the key
  design or change; verification results and what was not verified; **the decision the human must make**. Raw
  logs go to `details/` ([documents](references/documents.md)).
- Never type result tables or the size of the change: `hr render` fills them from evidence, and
  `hr change-size` prints the size for chat. `hr doc-check` must pass after you write documents.
- When the feature completes, include `hr metrics`. For defects found after approval, follow
  [documents](references/documents.md#metrics-and-defects-found-after-approval).

Open only what the current stage needs:

| File | Open when |
|---|---|
| [routing.md](references/routing.md) | classifying / reclassifying |
| [splitting.md](references/splitting.md) | deciding the size, splitting, running a group |
| [writing.md](references/writing.md) | before writing anything a human reads |
| [elicitation.md](references/elicitation.md) | `clarifying` |
| [execution.md](references/execution.md) | `executing`, `verifying_tasks` |
| [parallel.md](references/parallel.md) | parallel batches |
| [integration.md](references/integration.md) | `integrating`, the failure loop, definition of done |
| [approvals.md](references/approvals.md) | requesting design/final approval, invalidation |
| [documents.md](references/documents.md) | writing human-facing documents |
| [github.md](references/github.md) | Issues, PRs, CI, merge |
| [resume.md](references/resume.md) | resuming a session |
| [cli.md](references/cli.md) | every `hr` command |
| [config.md](references/config.md) | `config.yaml` keys |
| [host-adapters.md](references/host-adapters.md) | sub-agents, other hosts |

`hr-planner` reads [investigation.md](references/investigation.md), [planning.md](references/planning.md) and
[data-model.md](references/data-model.md); you do not need them. Templates are in `<skill>/../../templates/`;
`hr templates install` gives a repository its own copies, which `hr scaffold` uses first.

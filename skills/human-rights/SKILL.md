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
   At L2 and L3 a script test passes only if it failed before the change, the files a test names are locked,
   a run in another environment than the test names is a substitute pass, and the runtime redacts secrets
   from text but not from screenshots: see [integration](references/integration.md#fail-first-and-test-files).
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
10. **Never spoil a red pill drill.** With red pill mode on, the runtime sometimes plants an unacceptable row
    in the rendered approval tables, and some L0/L1 scores are sampled for the human to check. Never read
    `.internal/redpill.json`, `.internal/redpill-pool.json`, `.internal/grading-sample.json` or what
    `hr-redpill-author` wrote, never ask or say
    whether a drill or a sample is active, never touch rows `hr render` produced, paste the rendered tables
    verbatim when you ask for approval, pass to `--flag` exactly the items the human criticises, and relay a
    refused `hr approve` as is. When `hr status` lists "ungated decisions to review", show `hr sample show <id>`
    with the next approval request and record the answer with `hr sample answer <id> yes|no --quote`. See
    [approvals](references/approvals.md#red-pill-mode-review-vigilance-drills) and
    [routing](references/routing.md#sampling-ungated-decisions).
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
- If the repository has no `.human-rights/` directory yet, set it up as `/hrs:init` does (ask the human for
  the report language and the sub-agent preset), or at least run
  `python3 "<skill>/../../runtime/hr.py" init --language <the language the user writes in>`. Use `python` if
  `python3` is missing, as is common on Windows.
- After that, call it as `.human-rights/hr <command>` (Bash) or `.human-rights\hr.cmd <command>` (PowerShell).
  The wrappers are refreshed on every run.
- `hr` output is evidence for the human. You may summarize it, but never change a block reason or a number.
- Outside a git repository only L0/L1 are possible, because verification can't be bound to a code
  version. If L2/L3 is needed, suggest `git init`.
- Write everything under `.human-rights/` that humans read in the language set by `docs.language` in
  `.human-rights/config.yaml`: headings, table headers, and prose. `hr scaffold` already picks templates in
  that language (`templates/ko/` for `ko`), and `hr render` writes its tables in it. Keep IDs, commands, file
  paths, JSON keys, and the `hr:*` markers unchanged. If the user writes in another language than
  `docs.language`, ask once whether to switch it.

## 2. Arguments and commands

Each row also has its own slash command: `/hrs:init`, `/hrs:new`, `:status`, `:list`, `:resume`, `:review`,
`:verify`, `:abort`, `:metrics`, plus `:approve`, `:redpill` and `:hotfix` for the human's decisions.

| Input | Action |
|---|---|
| `<feature request>` | Start a new feature at §3 |
| (empty) | `hr status`. If no feature is active, ask what to build |
| `status` | Show `hr status` with "next human decision" first |
| `list` | `hr list` |
| `resume <id>` | `hr resume -f <id>`, then resolve each reconciliation item, then continue from the current state ([resume](references/resume.md)) |
| `review <id>` | `hr render -f <id>`, then `hr view -f <id> --open`, and tell the human they can review in the browser and paste the block it copies, or keep reviewing in chat. Show `overview.md` and the next decision. Link to details; don't paste them |
| `verify <id>` | `hr verify -f <id>` (the full approved test plan). Report the results and failure records |
| `abort <id>` | Confirm with the user, then `hr abort -f <id> --reason ...`. Records and branch are kept |

## 3. Start: intake, quick probe, classify

1. `hr new "<short title>" --slug <kebab> --request "<original request>"` creates `FEAT-NNN-slug` in `triaging`.
2. **Lightweight code probe.** Briefly find the relevant files, symbols, call paths and existing tests: a
   few searches, a few files. The goal is evidence for classification, not a design. Check whether the
   change touches shared layout, a public API, or a safety path.
   **Then look for the other places that use the same thing.** Name what the request changes as the user
   sees it ("the waypoint's display number", not "the map pin"), and search for it under every name it goes
   by. A place that shows, computes, stores or sends the same thing is affected even when it never calls the
   code you will edit, so a reference search does not find it. What you find is part of the `scope` and
   `dependency` evidence. See [routing](references/routing.md#other-places-that-use-the-same-thing).
   **When the request reports something broken, look for the same defect where the person did not look.**
   People name the places they saw; the same mistake usually sits in places they never opened, and they mean
   all of it. State the defect as the rule that is broken ("a quantity must be positive", not "the check in
   `add_line`"), and search for every place that breaks that rule in any form: a different check, a check on
   the wrong value, a helper, an inline expression. Sort what you find: a place that breaks the same rule is
   **in scope by default**; a place that only looks alike but is meant to differ (its docstring, a test or the
   domain says so) stays out, with that evidence. Say both lists before you change code, at every level, L0
   included: in the L1 plan, the L0 note, or the first clarifying round. Never leave a place with the same
   defect for the completion summary as "not asked for". If the person narrows the scope, record that. See
   [routing](references/routing.md#the-same-defect-elsewhere).
   **Let the runtime look first.** `hr classify --probe --paths <the files you expect to touch>` lists, with
   no model, the files that usually change together with them, the floor and policy rules they hit, the
   surfaces an invariant links to and any sensitive paths. At L2 and L3 each co-changed file and each linked
   surface must get a row in the impact table. See
   [routing](references/routing.md#the-pre-probe-what-the-runtime-finds-without-a-model).
3. **Classify.** Score the six axes 0-3, each with its basis, whether you confirmed it, and your
   confidence. Criteria are in [routing](references/routing.md). Add flags for physical safety, vehicle
   command, auth, secrets, destructive migration, or irreversible external actions.
   ```bash
   .human-rights/hr classify --flags vehicle_command --paths src/link/conn.py,src/ui/panel.tsx --axes @/path/to/axes.json \
     --concept "which vehicle a command goes to" --searched target_system,active_connection --consumers src/telemetry/log.py
   ```
   `--concept`, `--searched` and `--consumers` record that search. Pass them on every classification,
   L0 included; `--consumers` is empty when the search found nothing.
   Pass `--paths` with the files you expect to touch. `hr classify` also applies what the owner set and prints
   it: paths that always need a higher level (`floor.yaml`), a change boundary (`policy.yaml`, refused later
   with `[policy]`), an autonomy profile, the owner's recorded intent (`.human-rights/intent/`), and +1 `risk`
   for a module with recent escaped defects. Show those lines to the human. Never score around them, and you
   cannot change any of them. Honour a matching intent entry or ask before departing from it, and don't ask
   again what one settles (`hr intent relevant --paths ... --concept ...`). Details:
   [routing](references/routing.md), [intent](references/intent.md),
   [config](references/config.md#autonomy-profiles).

   | Axis | 0 | 1 | 2 | 3 |
   |---|---|---|---|---|
   | `ambiguity` | behaviour and scope clear | wording or details open | some behaviour open, a default can be proposed | core policy undecided |
   | `scope` | one file | several files in one module | several modules | crosses processes or services |
   | `architecture` | existing pattern | small new function | new module, shared interface extended | core interface or data model |
   | `risk` | small, reversible | user inconvenience | data corruption or security exposure possible | serious safety or integrity risk |
   | `verification` | automatic check | a targeted test | integration environment or manual | hardware or time dependent |
   | `dependency` | independent | one prerequisite | several ordered tasks | cross-team or external systems |

   The runtime sets the mode: L3 for `risk` or `architecture` 3, four axes at 2, or a safety flag; L2 for any
   axis at 2 or an approval flag, except that `risk` 2 alone (every other axis at most 1, no flag) stays L1
   with a plan approval; L1 for any axis at 1; L0 otherwise. Open [routing](references/routing.md) for the
   flags, a borderline score, or anything at L2 and above.
   For L2 and L3, **decide the size in the same command**: `--size single|compound --size-reason "..."`.
   Compound means the request holds two or more results that can each be verified and shipped on their
   own. See [splitting](references/splitting.md). A request that is plainly compound (a specification
   document, a whole product area) skips the axes: `hr size compound --reason "..."`.
4. Tell the user in one line which mode and required gates `hr` chose. The mode comes from per-axis
   rules, not a score total. A safety gate that has already triggered survives reclassification.
   **If the size is compound**, run `hr transition splitting` and follow the group flow in [playbooks](references/playbooks.md).
5. When clarifying ends, **reclassify** with the answers: re-score `ambiguity` by what is still open and any
   axis the answers changed, and decide the size again. The runtime won't leave `clarifying` without both.
6. At any later stage, **reclassify** with `hr classify` when you find a wider scope, a contract change,
   an unexpected dependency, or a major verification failure.

## 4. Playbooks by mode

### L0 Direct: just do it

`triaging → executing → verifying_tasks → completed`. No approvals, no questions, no Issues.

1. `hr transition executing`
2. Make the minimal change that fixes every place with the same defect (§3 step 2). If it turns out to
   affect shared code, stop and reclassify.
3. Run the cheapest real check through the runtime:
   `hr verify --adhoc "<build / lint / related test command>" --title "<what>"`. For UI, check in a
   browser when you can and note the screenshot path.
4. `hr transition verifying_tasks`, then `hr transition completed`
5. Write a 5-10 line `overview.md` in the format of `templates/l0-summary.md` and run `hr render` so the size
   line is filled from the diff. In chat, give the conclusion, the places you changed (with any same-defect
   places), the verification and anything not verified, in at most 8 lines. Don't retype the whole file.
6. Commits and PRs follow the repository settings and the user's instructions.

### L1 Focused: short plan, targeted verification

Same as L0, except: before implementing, show a 3-6 line plan in chat (what, where, how it will be
verified, and for a reported defect the other places with it that you will fix and the look-alikes you will
leave) and pick the targeted test up front. If `hr` requires no gate, proceed without approval. If
`hr classify` printed a plan approval (only `risk` was 2), stop after the plan and wait for the human's
answer; record it with `hr approve plan --quote "<their words>"`, which starts the work. A change to the plan
they approved needs their word again. If the
behaviour had no test, prefer adding a regression test. The completion report in `overview.md` is 15-40
lines, and its size line comes from `hr render`, as at L0. The chat report is at most 10 lines.

### Group, L2 Planned, L3 Governed

As soon as `hr` routes a feature to L2 or L3, or the size is compound, read
[playbooks](references/playbooks.md) before the next step. It holds the group flow and the L2/L3 steps:
clarify, investigate, design, plan the tests, quality gate, design approval, tasks, integration, final
approval, merge.

## 5. Failures and going back

- A task test fails: fix it inside the same task. If the cause is a contract or the design, run
  `hr failures --classify` and go back to that stage.
- An integration test fails: the runtime records `FAIL-NNN` automatically, and you classify the root cause
  (`implementation` / `interface` / `design` / `test_env`). Then transition to the suggested state,
  re-run the affected tests first, and **before completion re-run every required integration test on the
  new commit**.
- When the same test hits the consecutive-failure limit (default 3), the runtime blocks the feature. Ask
  the human for a decision and wait.
- If defects keep growing, the design scope widens, or the approval criteria would have to change, stop
  auto-fixing and re-plan.

## 6. How you present things to humans

- Every first screen holds, in order: ① a one-sentence conclusion and the current state; ② what changes
  and why; ③ the key design or change; ④ verification results and anything unverified; ⑤ **the decision
  the human must make**. Raw logs and file lists go to `details/` with a link. The standard is in
  [documents](references/documents.md).
- Never type result tables yourself. `hr render` fills the `<!-- hr:results -->` blocks from evidence.
- Never type the size of the change. `hr render` fills the `<!-- hr:size -->` block from `git diff`, and
  `hr change-size` prints the same text for chat.
- Record the technical choices with `hr choice add`, as you make them: in the plan, what each design choice
  puts first, the options weighed and the cost accepted ([investigation](references/investigation.md#design-choices-early-planning));
  in the code, each choice the plan did not settle ([execution](references/execution.md#choices-made-in-the-code)).
  Say how firm each reason is, `default` included. Show a task's choices in chat when it is implemented.
- When you ask for approval, show only what the decision needs and say how to answer in chat. See
  [approvals](references/approvals.md).
- Start documents with `hr scaffold` (it uses the repo's `.human-rights/templates/` first, then the plugin's,
  and pre-fills task documents from `task-graph.json`), then fill in the `[FILL: ...]` parts.
- After writing documents, `hr doc-check` must pass.
- When the feature completes, include `hr metrics` in the final report. If the host reports token usage
  or agent time, record it first with `hr metrics record --kind tokens --value <n>`.
- When the human reports a defect found after final approval, or a result that differs from what they meant,
  record it as [documents](references/documents.md#defects-reported-after-approval) says. Never infer whether it
  was visible at approval.

## 7. Sub-agents and parallel execution

Before you spawn any sub-agent (investigator, plan reviewer, code reviewer, tester, oracle or red pill author,
task worker) or run tasks in parallel, read [subagents](references/subagents.md): the model and effort for each
role come from `hr agents --json`, never from you. This conversation is always the single writer of workflow
state.

## 8. Reference index (open only what the current stage needs)

| File | Open when |
|---|---|
| [routing.md](references/routing.md) | classifying / reclassifying |
| [playbooks.md](references/playbooks.md) | a group, or a feature at L2 or L3 |
| [subagents.md](references/subagents.md) | before spawning any sub-agent, parallel batches |
| [splitting.md](references/splitting.md) | deciding the size, splitting a request or a document into features, running a group |
| [writing.md](references/writing.md) | before writing anything a human reads |
| [elicitation.md](references/elicitation.md) | `clarifying` |
| [investigation.md](references/investigation.md) | `investigating`, researching alternatives |
| [planning.md](references/planning.md) | design, decomposition, test plan, quality gate |
| [data-model.md](references/data-model.md) | writing the JSON files |
| [execution.md](references/execution.md) | `executing`, `verifying_tasks` (sequential) |
| [parallel.md](references/parallel.md) | parallel batches, worktrees, task workers, merging back |
| [integration.md](references/integration.md) | `integrating`, failure loop, definition of done |
| [approvals.md](references/approvals.md) | requesting design/final approval, invalidation |
| [documents.md](references/documents.md) | writing human-facing documents |
| [github.md](references/github.md) | Issues, PRs, CI, merge |
| [resume.md](references/resume.md) | resuming a session |
| [cli.md](references/cli.md) | every `hr` command |
| [config.md](references/config.md) | what each `config.yaml` policy key means |
| [host-adapters.md](references/host-adapters.md) | sub-agents, other hosts |

Templates are in `<skill>/../../templates/`: `overview.md`, `requirements.md`, `design.md`,
`verification.md`, `task.md`, `l0-summary.md`, `review-report.md`, `details-codebase.md`,
`details-research.md`, `group.md`. A team can install and customize them per repository with
`hr templates install [--from <org-pack-dir>]`. `hr scaffold` then uses the repo's copies first.

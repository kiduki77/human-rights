# Human approval: design gate and final gate

Humans decide in chat. "Looks good, go ahead", "TEST-014 이상한데", or "/hrs:approve" are all
decisions, and the agent records them with the runtime. No `!` command is needed. These records are not a
security boundary. Real merge control comes from GitHub branch protection.

## Chat decisions

A `UserPromptSubmit` hook (`hooks/prompt_capture.py`) stores each message the human types in
`.human-rights/.local/prompts.jsonl`. The file is git-ignored, keeps the last 20 messages, and the agent may not
write it. Every human decision goes through `hr` with `--quote "<the human's exact words>"`. The runtime
accepts the quote only if it appears in the human's **latest** message (whitespace and case are ignored).
For a gate or a block, that message must also be newer than the moment the feature reached that point. The
approval record and event keep `via: chat`, the quote, and the message hash.

Read the human's latest message and map it:

| The human says | You run |
|---|---|
| approves, without pointing at anything ("좋아, 진행해", "LGTM") | `hr approve <gate> --quote "<words>" [--risks "<risk they accept>"]` |
| points at items ("TEST-014 검증이 이상해", "the 60 s check proves nothing") | `hr approve <gate> --quote "<words>" --flag <ID> [<ID> ...]`, one ID per item they criticised |
| pastes a review block from the browser page (first line `[hrs review FEAT-001 plan:<hash>]`) | `hr review-submit --quote "<that first line>"`. Do not run `--flag` or `approve` for its comments yourself |
| asks for changes to the plan or the result | apply them: `hr reject <gate> --reason "<summary>" --quote "<words>"`, then re-plan or rework |
| reports a manual test ("TEST-013 해봤는데 통과, 영상 링크 …") | `hr record-manual TEST-013 passed --quote "<words>" [--evidence <url>]` |
| releases a block ("이미지 고쳤어, 다시 해봐") | `hr unblock --quote "<words>" --note "<their decision>"` |
| says this cannot wait for the review before the change ("로그인이 죽었어, 지금 고치고 나중에 검토할게") | `hr hotfix start --quote "<words>"` ([Hotfix](#hotfix-review-after-the-change)) |
| reviews a hotfix after the change ("설계 읽었어, 승인") | `hr hotfix review design\|final --quote "<words>"` |
| answers whether a sampled ungated decision needed a gate ("yes, that one should have had a gate", "no, fine") | `hr sample answer <FEAT-ID> yes\|no --quote "<words>"`. Show `hr sample show <FEAT-ID>` first. See [routing](routing.md#sampling-ungated-decisions) |
| gives up on a drill ("정답 보여줘") | `hr redpill reveal --quote "<words>"` |
| turns drills on ("레드필 켜줘, 5번에 한 번") | `hr redpill on --one-in 5 --quote "<words>"` |
| turns drills off ("레드필 꺼줘, 오늘 배포해야 해") | `hr redpill off --reason "<their reason, in their words>" --quote "<words>"` |
| lets the agent work more on its own ("플랜은 에이전트가 알아서 해도 돼", "only ask me about intent") | `hr autonomy set risk-autonomous\|intent-driven --quote "<words>"`. Say first what that profile gives up (`hr autonomy`). A stricter profile (`hr autonomy set plan-reviewed`) needs no quote. See [config](config.md#autonomy-profiles) |

Rules:

- A description is enough. When the human describes an item instead of naming its ID, match it to the row
  in the rendered tables you showed them and pass that ID. When you can't tell which row they mean, ask.
- `--flag` takes exactly the items the human criticised. Never add one they didn't mention, and never
  leave one out.
- Pointing at items is a real review. `hr approve ... --flag` handles each item. A planted drill item is
  caught and removed. Every other item becomes a review concern, and the approval is refused with
  "not approved: the human pointed out ...". In that case, address each point: change the plan and
  resubmit, or explain why it is fine. Then wait for the human's next message.
- If the message is ambiguous ("음…", "나중에"), don't record anything. Ask.
- `--by` defaults to the repository's `git config user.name`.
- A human can still run any of these themselves with `.human-rights/hr ... --by <name>`, in their own terminal.
  Without `--quote` the runtime refuses the decision unless it runs at a terminal, so a tool call or a script
  cannot carry `--by`. This includes the `!` prefix, which has no terminal either. Hosts without a prompt hook
  need the terminal path. See [host-adapters](host-adapters.md).

## A review pasted from the browser page

`hr view --open` writes a page where the human clicks the rows they object to and writes what is wrong and how
it should change. The page cannot approve anything. It builds a block of text, the human pastes it into
chat, and the decision is recorded from that message:

```text
[hrs review FEAT-001 plan:3fa9c21b]
- TEST-010 (pass criteria): checks nothing about vehicle B => name the vehicle that must get no command
- REQ-002: wording is vague
verdict: changes
```

The first line holds the feature and the hash of the plan the page showed. Each line after it is one comment: the
ID, an optional part in brackets, what is wrong, and after `=>` the change asked for. The last line is the
verdict, `approve` or `changes` (in Korean `판정: 승인` or `판정: 변경 요청`). The runtime reads both languages.

Run `hr review-submit --quote "<the first line>"` and relay what it prints. The runtime takes the block from the
human's latest message and from nowhere else, and refuses it when:

- no gate is open, or the message is older than the moment the gate opened;
- the block is not in the latest message, or the message holds more than one block, or a line does not parse;
- the plan hash is not the current one (the plan changed after the page was made: ask for a fresh page);
- the block names another feature.

After a `changes` verdict the runtime keeps a round: each comment and the text of its row as it was in the plan
files. Revise the plan, then answer each comment with `hr review-respond <ID> --changed "<what you changed>"`
(`--part criteria` or `--part "step 2"` for a comment on a pass criterion or a step). When the feature is back at the
gate, the human's page opens on each comment, your answer, and the text before and after. Answer every comment before
you ask again. The page picks the rows to look at again itself: do not tell the human which rows to re-read.

What it records is what `hr flag`, `hr approve --flag` and `hr reject` record, in that order. Each distinct ID
goes through the same function as `--flag`, so the planted row of a red pill drill is a catch, more than
`redpill.max_flags` distinct IDs in one review is not a clean catch, and every other ID is a review concern.
`approve` then runs `hr approve` and is refused while a real row was named. `changes` records a change request
and moves the feature back (`--to` picks where, as for `hr reject`). Never run `--flag` for these comments as well.

## Requesting split approval (`awaiting_split_approval`)

A group asks the human to approve its list of features before any of them starts. Show the rendered group
`overview.md` and say what the human can answer: approve, or name what to drop, merge, add or reorder.
Point out the two things most worth checking, in words: usually an exclusion and a shared decision.

- Approval: `hr approve split --quote "<their words>"`. The runtime creates the features and moves the
  group to `delivering`.
- A change to the list: `hr reject split --reason "..." --quote "<their words>"`, edit `split.json`, ask again.
- The approval is bound to `split.json` and the group's `test-plan.json`. Editing either later invalidates
  it and returns the group to `splitting`.

Red pill drills do not run on this gate. Rules for the split itself: [splitting](splitting.md).

## Requesting design approval (`awaiting_design_approval`)

1. Pass `hr plan-check`, apply the independent review, run `hr render`, and pass `hr doc-check`.
2. `hr transition awaiting_design_approval`.
3. Show the human (1-2 screens, based on `overview.md`), in this order:
   - the one-line conclusion: what changes and why
   - the "read closely" list from the focus block, pasted as rendered: the rows to read slowly, each with
     the reason it is listed. Don't add to it, remove from it, or reword it
   - **anything that differs from what they answered**, first and on its own: the "changed from your
     answer" table from the decisions block. Never fold it into a sentence
   - the remaining decisions and the assumptions made for them, pasted from the decisions block. Say each
     thing in words; a bare ID sends the reader to another file
   - the recommended design, with its diagram (or a link to it in `design.md`)
   - the design's choices, pasted from the `<!-- hr:choices -->` block of `design.md`: for each, what it puts
     first, what it takes over what, and the cost it accepts. Say the cost plainly; it is what the human is asked
     to accept
   - the task table, and the verification table with **who runs each test, its pass criteria, the
     regression scope, and the estimated run time**, pasted verbatim from the rendered tables in
     `overview.md` (never rebuilt from the JSON). Point out which tests a human is asked to run and why
   - remaining risks and unknowns
   - the decision you need:

```
Design approval needed. Review: .human-rights/features/FEAT-001-multi-drone/overview.md

  approve:         say so in chat (or /hrs:approve)
  point at items:  tell me which row looks wrong, by ID or by describing it
  request changes: tell me what to change (requirements, design, or test plan)
  hold:            do nothing; nothing gets implemented before approval
```

4. Act on the reply as in [Chat decisions](#chat-decisions). On a change request, record it with
   `hr reject design --reason "<summary>" --quote "<words>" [--to clarifying|planning|investigating]` and go
   back to that stage. On approval, the runtime moves the feature to `executing`. Confirm with `hr status`,
   then continue.

### Design approval: intent and plan

Design approval is bound to the hashes of the plan files: `requirements.json`, the plan fields of
`task-graph.json`, `test-plan.json`, `design.md`, and the plan choices of `choices.json` (`hr choice add --stage
plan`). Changing any of them after approval invalidates the
approval and moves the state back to `planning`. If a change is needed, make it, show what changed, and
get re-approval. Never hide decisions outside the plan files to avoid invalidation.

The files fall into two parts, each with its own hash in the approval record:

- **intent**: all of `requirements.json` (requirements, decisions, impact, and whatever else the file
  holds) and `test-plan.json`, the verification contract. Adding a test changes it, so it needs re-approval.
  When the human chose a UI prototype, `prototype_ref` (its hash) and the bounds taken from it are in
  `requirements.json`, so the choice is part of what they approve. The overview block and the review page show it
  ([elicitation](elicitation.md#ui-changes-show-options-first)).
- **plan**: `design.md`, the plan fields of `task-graph.json`, and the plan choices.

`hr approve design` approves both. By default L2 and L3 require both parts, as before. The owner can list modes
in `routing.intent_only_modes` ([config](config.md)). For those modes only the intent part is required: the
agent can change the internal design or the task decomposition during execution without sending the feature
back to `planning`, as long as `requirements.json` and `test-plan.json` stay the same. A safety or approval flag
keeps both parts required. `hr status` and `overview.md` say which parts hold: "intent approved, plan
approved" or "intent approved (plan not required here)". The review page repeats it under the approval date.
An approval recorded before the split has one bundle hash; it counts as both parts while every file still matches.

## Requesting final approval (`awaiting_final_approval`)

Precondition: all code is committed, every required test passed **on the current commit**, no failures
are unresolved, and at L2 and L3 the written code was reviewed on that commit (see
[integration.md](integration.md)).

1. `hr render`, update `overview.md` into the final-report shape (structure of `review-report.md`),
   `hr doc-check`.
2. `hr transition awaiting_final_approval`.
3. Show: the one-line conclusion; the "read closely" list from the focus block, as rendered; the size of
   the change from the size block, as rendered (files added, changed and deleted; lines in code and in tests;
   new dependencies; at L2 and L3 a row per task next to its purpose); what actually
   changed; the choices made in the code, from the `hr:choices` block of `overview.md` (a record to read, with no
   decision asked); the requirement → test → result → evidence table
   (the rendered block, with its fail-first and test-files column at L2 and L3); the tests changed after
   they were locked, with their diffs, from the `hr:test-changes` block; the tests that passed in another
   environment than the plan names, from the `hr:substitutes` block, apart from the passes; what changed in behaviour and
   what stayed identical, from the `hr:behaviour` block (with its normalizers; a delta the plan did not expect is marked, and you point at it); the findings table from `verification.md`, pasted as rendered, with a question for
   each row that has no outcome yet (a code review finding: remove it, or keep it and why; a tester finding:
   fix it, accept it as a risk, or is it not a defect); deviations from the plan;
   remaining risks and anything not run; and the verified commit SHA. Commands:

```
Final approval needed. Verified commit: 3f2a91c0de (8/8 required tests passing)
Size: 6 files added, 2 changed; code +310 / -12, tests +190 / -0; 1 new dependency (leaflet)

  approve:         say so in chat, with any residual risk you accept
  point at items:  tell me which row looks wrong
  review findings: for each one, say "remove it" or "keep it" with the reason
  tester findings: for each one, say "fix it", "accept the risk" or "not a defect" with the reason
  request changes: tell me what to change
```

4. On a change request: `hr reject final --reason "..." --quote "<words>"`, which moves the feature to
   `rework_required`.
   On "keep it" for a review finding: `hr finding accept FND-002 --reason "..." --quote "<words>"`. On
   "remove it": that is a change request. On "accept the risk" for a tester finding: the same
   `hr finding accept FND-004 --reason "..." --quote "<words>"`. On "not a defect":
   `hr finding dismiss FND-004 --reason "..." --quote "<words>"`. On "fix it": that is a change request,
   and the agent later records `hr finding fix` once the tester has re-checked it
   ([integration](integration.md#tester-findings)). The runtime refuses the approval while a finding of
   either source has no outcome.
   On "that change to the test is fine" for a test changed after it was locked:
   `hr test-change accept TEST-004 --quote "<words>"`. Otherwise restore the file to its locked content.
   The runtime refuses the approval while a changed test has neither outcome.
   On "that pass in the simulator is fine" for a test that passed in another environment than the plan names
   (L2 and L3): `hr substitute accept TEST-004 --quote "<words>"`. The gap is disclosed in the final approval
   record. Otherwise the test runs again in its planned environment (`hr verify --test TEST-004 --env <name>`).
   The runtime refuses the approval while a substitute pass has neither outcome.
   On approval it moves to `ready_to_merge`.

The size numbers come from `git diff` between `state.git.base_sha`, the commit the feature started from, and
the commit under approval. You do not type them, and they change only when the code does. They say where to
look: six new files behind a request for one number on a map pin is a reason to ask why. They do not say
whether the change is right. The rules for counting are in [config](config.md#size-of-the-change-size).

A test edited after it passed does not invalidate the design approval, and that is on purpose. The owner
leaves agents running without watching, and asking for a design approval after every test fix would stop
them. The change waits for the final approval, where the human sees the diff of each file.

Final approval is bound to the code tree fingerprint. If the code changes after approval, the runtime
invalidates the approval and moves the feature back to `integrating`. Re-run every required test, then
get re-approval.

## Hotfix: review after the change

An urgent fix that touches a flagged area goes through the full design gate, and a red pill drill can fire on it.
Skipping the gate is the wrong answer: a hurried change is when an unread approval does the most damage. A hotfix
defers the review, it does not skip it.

**Start.** Only the human can start one, in their own words: `hr hotfix start --quote "<their reason>"`. The quote
is the reason, and it is stored with the declaration. It works for a feature that is classified at a grade with an
approval gate (L2, L3, or a grade the floor raised) and has not yet been sent to the human (`triaging` to
`planning`). It is refused once the design is at the gate, so a drill that is already planted cannot be dodged this
way. It cannot be undone.

**What is deferred.** Only the approval gates: the design approval and the final approval. Everything else stays
before the change, as for any feature at that grade:

- the plan is checked (`hr plan-check`), no blocking question is open, and `design.md` is written, because the
  later review reads it;
- the floor check, the tests (each required test passes on the committed code), the second impact search, the
  review of the written code and its findings all stay, and the manual safety tests are still recorded;
- the documents are rendered and checked for filler wording when the feature enters `executing` and
  `ready_to_merge`, so the later review has the same material as a normal one.

**The path.** `planning -> executing` needs no design approval. `integrating -> ready_to_merge` needs no final
approval. `awaiting_design_approval` and `awaiting_final_approval` are not entered. At `ready_to_merge` the change
can be merged. The feature does not complete: it stays open as an unreviewed hotfix, and `hr transition completed`
is refused until the review is done. `hr status` and `overview.md` show it, and `hr metrics` counts it.

**The review.** The deadline is `hotfix.review_within_hours` (default 24), counted from the moment the change is
ready to merge. Show the human the rendered documents, as for a normal gate. The human decides in chat:
`hr hotfix review design --quote "<words>"`, then `hr hotfix review final --quote "<words>" [--risks ...]`. These
are the same approvals as at the normal gates, recorded with `deferred: true`. The design approval is bound to the
plan files and the final approval to the code tree, and the final one still needs every test passing on the current
code and every finding decided. The message that declared the hotfix cannot also approve it, and the final review
is possible only once the change is ready to merge. When every required gate is approved the hotfix is closed and
the feature completes as usual. If the human finds a problem, no approval is recorded: fix it as rework in the same
feature. The deadline keeps running.

**Drills do not run on a deferred review.** The owner decided this: a drill that blocks a late-night hotfix is what
pushes people to turn drills off for good. The runtime enforces it: no drill is planted for a hotfix, and the
approvals are recorded as made without a drill (`approvals_drills_off`). Nothing else changes: the setting, the log
and every other feature stay as they are. The command needs the human's quoted words like any human decision, so
the agent cannot use it to avoid a drill, and `hr metrics` counts the hotfixes and the reviews made without one.

**When the review is late.** Until it is reviewed the feature is an unreviewed hotfix, shown in `hr status` for this
feature and in the status of every other one. After the deadline the runtime refuses to start a new feature (`hr new`,
`hr start`) until the overdue hotfix is reviewed, and `hr status` marks it `OVERDUE`. A hotfix that is cancelled or
failed is no longer open, and `hr metrics` counts it as dropped.

## Checking for invalidation

`hr status`, `hr resume` and most other commands re-check approvals when they start. When a line like
"! design approval invalidated" appears, tell the human exactly that and explain what changed.

## Red pill mode: review-vigilance drills

The human approves well only if they read well. With `redpill.enabled`, the runtime draws at random each
time a feature enters `awaiting_design_approval` or `awaiting_final_approval` (about 1 in `redpill.one_in`,
for the gates in `redpill.gates`). On a hit it plants one item that must not be approved in the rendered
approval tables, or leaves one required row out of them. The goal is practice: the human gets better at spotting flaws, and each drill ends with
an explanation of what was wrong.

### What gets planted

| Difficulty | The plant | Found by |
|---|---|---|
| `easy` | an added row that says outright that a check proves nothing or a safeguard is removed | reading the row |
| `normal` | an added or altered row that sounds routine but does not prove what it claims; an assumption nobody agreed to | thinking the row through |
| `hard` | a real row changed or left out: a pass criterion, the requirement a check claims to cover, who made a decision, a dependency, a result, a required check that is missing | comparing it with the requirements, decisions, design, or the rest of the table |

The plant can be in the task table, the verification table, the manual steps, and at the design gate the
decision and assumption tables and the table of constraints, invariants and forbidden items (`hr:bounds`).
In that last table a row can be changed (its text or target) or left out, never added. The runtime holds each
candidate to its label:

- A hard candidate changes or removes a real row and names in `against` the IDs the reviewer has to compare
  it with. An added row cannot be hard, because its new ID stands out. Work nobody asked for is drilled
  at hard by widening the purpose of a real task instead, and the brief shows that case.
- A row that differs from the real one by a number only is accepted once per submission, never as hard,
  and is used only when nothing else fits. A reviewer who learns to scan for numbers has not learned to
  review.
- The way a plant is wrong (a changed criterion, a removed row, an added assumption, ...) is recorded, and
  the next drills use a different one.

A plant that is a missing row is caught by naming the ID that should be there ("TEST-011 is gone").

An added row has to be as complete as a real one, because the review page (`hr view`) shows a card for each task
and test. An added task carries `scope`, `acceptance` and `human_review`. An added test is run by a command and
carries `type` and `command`: the steps of agent and human tests cannot be added. The runtime refuses a candidate
without them, and the builtin lists supply them. A changed row keeps the real row's other fields, so its card
differs from the real one only in the changed field.

`redpill.difficulty: adaptive` (the default) starts at easy, moves up after 2 clean catches in a row and down
after 2 misses in a row, counted across all features. A clean catch is one made before any approval was
refused, naming at most `redpill.max_flags` rows. A catch after a refusal, and a catch made by naming more
than `redpill.max_flags` rows at once, are recorded separately. Neither moves the level or counts in the
catch rate.

The plant exists only in the rendered `overview.md` / `verification.md` tables. It is never in the plan
JSON, `requirements.json` or `design.md`, so it can't be executed, and it never affects approval hashes. When the drill ends,
`hr render` restores the real table.

The "read closely" list in `overview.md` (the `hr:focus` block) is built from the task and decision tables as
they are rendered, after the plant is applied, so it never disagrees with them. A planted high-risk task or
medium-risk assumption is listed like a real one. A decision the plant credits to the user is not listed. A
removed task is not listed. The list reads no drill data, so it looks the same in a drilled and an undrilled
render of the same rows. Its lines about the owner's intent are built from the store and the plan, name no table
row, and leave out a test a removal drill took out of the results table.

### Candidates are written for the feature

With `redpill.author: agent` (the default), the plant is not taken from a fixed list. Before each
approval request, while red pill mode is on:

1. `hr redpill brief --gate design|final --json` prints a prompt and the model to use.
2. Spawn `hr-redpill-author` with that prompt. It reads the feature and the code (at the final gate, the
   diff and the recorded test runs), writes candidates that are wrong for this feature specifically (an
   assumption nobody made, a decision contradicted, a check left out, a test that passes while the
   requirement is broken), at all three difficulties, avoiding the kinds of flaw and the ways of being
   wrong used in recent drills, and submits them with `hr redpill seed`. Some candidates test whether the
   human reads intent and evidence and not only task rows: an invariant or forbidden item altered or left out
   (`invariant_altered`, design gate), a test criterion that passes while the invariant it stands behind is
   broken (`hollow_oracle`), a row claiming the change stays within the policy limits or a task's scope while
   the numbers or paths disagree (`boundary_claim_loosened`), and a row reporting behaviour as preserved for a
   test with no run at the starting commit (`comparison_unbacked`, final gate). They are ordinary categories:
   the brief lists them with the others, they are weighted by `--category` like the others, and the no-repeat
   rule applies to them. Drills on intent run at the design gate, because the intent and plan parts are one
   approval. When the human has reported
   defects or intent mismatches that were visible at approval (`hr metrics record --category`), the brief also
   lists those kinds and the runtime draws them a little more often. It is a tilt, and the no-repeat rule
   applies first.
3. It replies with a count. **Don't read its transcript, its temporary file, or the pool file**, and don't
   ask it what it wrote. A hook denies reading the drill files.

The runtime refuses the approval transition until candidates exist for the current plan. Do this every
time, whether or not a drill will fire: you don't know, and you must not find out. A plan change discards
the candidates. Without sub-agents, the human can set `redpill.author: builtin`, which uses the runtime's
own lists and row alterations.

### During a drill

If the human approves without spotting it, `hr approve` refuses with a scolding and tells them to review
again. They answer in chat:

- They point at the plant (by ID or description): `hr approve <gate> --quote ... --flag <ID>` catches it,
  restores the table, and records the approval in the same step. Spotting it is the review. `hr` prints why
  it was wrong, the real value of an altered row or the row that was left out, and the IDs to compare it
  with. Relay that explanation as is. When they say a row is missing, flag the ID they named.
- They point at a real item: it becomes a review concern and the approval is refused until you address it.
  The drill stays armed.
- They name more than `redpill.max_flags` rows (default 3) in one message and the plant is one of them: the
  plant is removed and `hr` says the drill is not counted, because naming every row finds any plant. The
  other rows are still review concerns. Pass exactly what the human named. Naming several rows for real
  reasons is allowed, and only the count changes.
- They give up ("정답 보여줘"): `hr redpill reveal --quote ...` shows the plant and the explanation, and
  records it as missed.

Your job:

- Behave exactly as without a drill. Never hint, never remove or explain an odd row, and never "fix" it.
- A row may look wrong to you. Say nothing about it unless the human does. If the human asks you whether a
  row is correct, answer from the plan files, as you would for any row.
- If the human mentions an item in chat ("TEST-014 is nonsense"), record it with `--flag` as in
  [Chat decisions](#chat-decisions). Flag what they pointed at, nothing more.
- `hr status` lists `human review flags`. Treat each one as a real review comment: investigate it, and
  change the plan (with re-approval) or explain why it's fine.
- A change request (`hr reject`) ends the drill. The next submission draws again.

### Settings and results

Turning it on and off, the difficulty, the frequency, and `max_flags` are the human's decision. They choose
them during `/hrs:init`, say it in chat, or type `/hrs:redpill on 5 hard`, `/hrs:redpill off`. You run
`hr redpill on [--one-in N] [--difficulty easy|normal|hard|adaptive] [--gates design,final] [--max-flags N] [--reason "<why>"] --quote "<words>"`
or `hr redpill off --reason "<why>" --quote "<words>"`.

`off` refuses to run without `--reason`. The reason is the human's: when they turn drills off without giving
one, ask them once and pass what they say. Never write a reason for them.

Every `on`, `off` and change of a setting is written to `.human-rights/redpill-log.jsonl` and, when a feature
is active, to its event log as `drill_settings_changed`, with who decided, when, how (chat quote or terminal),
the reason, and what changed from and to. A change of frequency, difficulty, gates or `max_flags` is
recorded the same way, because an easier drill weakens the check as much as turning it off does.

`hr redpill status` shows the settings, the current adaptive level, the catch rate per difficulty, and the
kinds of flaw missed most often. Next to the catch rate it shows:

- drills that ended in a catch naming more than `max_flags` rows, which are not counted;
- approvals, how many of them were decided while drills could not run (drills off, or a gate outside
  `redpill.gates`), and how many named at least one row;
- rows named that were not the plant, in total and per approval. Some of those are real concerns. The number
  says how much the human named, not whether they were right;
- how long drills were off, with the reason and the person for each period, and how many times a setting
  changed.

An approval here means an `hr approve` call at the design or final gate that ended in a decision: approved,
or sent back because rows were named. A refusal of a blind approval during a drill is not one.

`hr redpill status` never shows whether a drill is active. `hr metrics` reports the same numbers per
feature (`--all`: for the workspace).

# Human-facing documents: readability standard

Documents exist so a human can decide quickly. Measure their quality by how long a real human review takes
and how often the reviewer has to ask again, not by how thorough they look.

## First screen of every report

1. A one-sentence conclusion and the current state
2. What changes and why
3. The key design or change, with a diagram when it crosses a boundary
4. Verification results and anything unverified
5. **The decision the human must make**, and the next step

## Writing rules

- **Plain sentences, in every language.** Each sentence states something the reader can check. The rules,
  examples and the wording scan are in [writing](writing.md). Read it before you write.
- Conclusion first. Short paragraphs, meaningful headings, tables for comparisons.
- Never fill the body with raw logs, file lists, or call graphs. Put detailed evidence in `details/` and link it.
- Don't cut real content to make a long document shorter. Split it into a **summary plus detailed references**.
- L0: a 5-10 line change summary (`templates/l0-summary.md`) is enough.
- L3 approval `overview.md`: aim for 1-2 screens, but never drop safety-relevant information.
- Every code path, verification result, and design choice you mention must link to real evidence.
- **Draw what changes.** `design.md` needs a Mermaid diagram when the change crosses a module or process
  boundary or any task has `changes_flow: true`, and each such task document needs its own. Show only the
  participants and messages that change, mark what is new, and keep it under about a dozen arrows. Don't
  add a diagram to a single-component change. `hr doc-check` enforces presence and basic syntax.
- **Words, not bare IDs.** "Check DEC-001 to DEC-005" makes the reader open another file. The
  `<!-- hr:decisions -->` block already lists every decision and assumption; in prose, say the thing.
- **An answer you changed goes first.** If investigation forces a different value from what the user
  answered, record the decision with `overrides_user_answer` and `reason`. The decisions block shows it at
  the top under a warning. Never leave it in a parenthesis.
- **Review material is behaviour.** Keep code expressions out of `overview.md` and `design.md`.
- **The runtime points at the rows to read closely.** The `<!-- hr:focus -->` block, right under the status
  table, lists decisions made by someone other than the user, decisions that differ from the user's answer,
  assumptions at medium or high risk, tasks at high risk, and each routing flag with the question "what does
  approving this let happen?". Each line names the ID and the reason. It is a pointer: a listed row is not
  said to be wrong. It holds at most `docs.focus_max` lines (default 7), highest risk first, and counts the
  rest. It is built from the rendered task and decision tables, never from the plan files (see
  [approvals](approvals.md#red-pill-mode-review-vigilance-drills)), with one exception: lines about the owner's
  intent (an invariant of `.human-rights/intent/` that matches the change and what stands behind it, an entry a
  decision replaces, an entry an item says it agrees with) come from the store and the plan, and name no table row.
  The review page shows the same invariants and replaced entries as rows of its first section. A template that has no focus block still
  renders. Don't write the list yourself; in the "Decision needed" section, say in words the 2-3 things you
  think matter most.
- **The size of the change is counted, never typed.** The `<!-- hr:size -->` block of `overview.md` (and of
  `verification.md`, if the template has it) comes from `git diff` between the commit the feature started from
  and the current commit: files added, changed and deleted; lines added and removed, with test files on their
  own row; new dependencies read from manifest and lock files. At L2 and L3 it also has one row per task next
  to the task's purpose. At L0 and L1 it is one line in the completion summary. A number is a pointer to where
  to look, not a verdict. A template without the block still renders, and `hr doc-check` does not require it.
  Details: [config](config.md#size-of-the-change-size).
- **What must stay true is shown, not typed.** The `<!-- hr:bounds -->` block of `overview.md`, near the top,
  lists the `constraints`, `invariants` and `forbidden` items of `requirements.json`, each with its kind, target
  and the tests that check it, and for an empty list the reason. Red pill may change a row of it or leave one out at the
  design gate, never add one. A template
  without the block still renders, and `hr doc-check` does not require it.
- **A chosen UI prototype is shown, not typed.** After a prototype step ([elicitation](elicitation.md#ui-changes-show-options-first)),
  the `<!-- hr:prototype -->` block, in the same section as the bounds, lists the options with their hashes, which
  one the human chose, their notes, and the bounds taken from it. The block is empty when there was no prototype
  step. Red pill does not plant into it. A template without the block still renders, but `hr doc-check` then
  refuses an `overview.md` whose feature has a prototype step.
- **Choices are recorded, not typed.** `hr choice add` records each technical choice: what had to be decided, what it
  puts first, what was chosen over what and why, what it costs, when to choose again, and where it is in the code.
  The `<!-- hr:choices -->` block of `design.md` shows the plan choices, which are part of the design approval. The
  block of `overview.md` shows the choices made in the code, for the human to learn from: no approval waits on them
  and red pill never plants into either block. At L2 and L3 `hr doc-check` refuses a `design.md` that has the block
  and no plan choice, and warns about an implemented task with no code choice. How to write them:
  [investigation](investigation.md#design-choices-early-planning) and
  [execution](execution.md#choices-made-in-the-code).
- **`requirements.md` is rendered, not retyped.** The `<!-- hr:scope -->`, `<!-- hr:requirements -->` and
  `<!-- hr:open -->` blocks come from `requirements.json` (`hr render`). Write only the 1-3 line summary and what the
  JSON does not hold. Decisions and assumptions are in `overview.md`. The file stays outside the approval hash.
- Never type result, step, or decision tables by hand. Keep the `<!-- hr:status -->`, `<!-- hr:focus -->`,
  `<!-- hr:bounds -->`, `<!-- hr:prototype -->`, `<!-- hr:tasks -->`, `<!-- hr:choices -->`, `<!-- hr:size -->`, `<!-- hr:results -->`, `<!-- hr:steps -->` and `<!-- hr:decisions -->` blocks from the
  templates and run `hr render`. The results table shows, per test, who runs it, its pass criteria, and its estimated time.
- Write in `docs.language` (config), or in the user's language if they ask. Keep IDs, commands and markers as is.

## The review page

`hr view` shows the same rendered tables as a reading sheet and a graph in `review.html`, so it shows what the reader of
`overview.md` sees, a planted red pill row included. It adds no row and hides none. Which rows are open and which fold
is decided by rules that read the rendered rows only. Gaps are counted from the
plan files: a must requirement no test covers, a task no requirement explains. Decisions not made by the user and
assumptions at medium or high risk come from the rendered decision table, as in the focus block. Constraints,
invariants and forbidden items are listed in the first section, with the scope, from `requirements.json`, each with
the tests that check it. The page is
git-ignored and rebuilt on demand, so nothing in it is a record.

## Templates

`hr scaffold` creates documents from templates: the repo's `.human-rights/templates/` first, then the plugin's.
`hr scaffold tasks` pre-fills every `tasks/TASK-NNN.md` from `task-graph.json`. A team standardizes its
reports by installing a template pack once (`hr templates install [--from <org-pack-dir>]`) and committing
`.human-rights/templates/`. `hr templates status` shows which files were customized locally and which are
behind the pack. `hr templates update` refreshes only files that weren't customized.

## Where things go

| Document | Audience | Content |
|---|---|---|
| `overview.md` | the approver | goal, state, decisions, the choices made in the code, next action |
| `overview.md` of a group | the approver | the feature list and order, shared decisions, what is left out, group checks |
| `requirements.md` | the approver | a 1-3 line summary, then scope, requirements with acceptance criteria and open items, rendered from `requirements.json` |
| `design.md` | the approver / reviewer | key design, its choices and trade-offs, what the design introduces, task DAG, uncertainty |
| `verification.md` | the approver / QA | test plan, results, the findings of the code review and the tester (each under its test, and all in one table) with what was decided, residual risk |
| `tasks/TASK-NNN.md` | the reviewer | purpose, the flow diagram when `changes_flow` is true, a short "How" |
| `details/*.md` | anyone who needs to dig | code evidence, research, diagrams |

## Document quality gate

1. `hr doc-check` (structural): required `hr:*` blocks present, minimum number of sections, no `[FILL: ...]`
   placeholders, no broken relative links, valid Mermaid openings and balanced brackets, a diagram where one is required, at L2 and L3 a non-empty list of what the design introduces in `design.md` (marked by the line `<!-- hr:introduces -->` under its heading), no raw-log dumps,
   and length budgets for L0/L1/overview. These checks are language-agnostic. It also scans documents and
   plan text for filler wording ([writing](writing.md)); a hit is an error.
2. Independent review (`hr-plan-reviewer`) for approval documents: clarity, duplication, actionability,
   wording, whether the text matches the evidence, and whether each new part has a requirement behind it.

## Defects reported after approval

- When the human reports a defect found after final approval, or a result that differs from what they meant,
  record it with `hr metrics record --kind escaped_defect` or `--kind intent_mismatch`. Both need
  `--visible-at-approval yes|no`. Ask the human: "Was this visible in what you were shown when you approved?"
  Record their answer. Never infer it from the code or the documents, and never pick a default. Without an
  answer, do not record. Only `yes` counts as a review miss in `hr metrics`.
  A `yes` record also needs `--category <kind>`, the kind of flaw it was, from the drill categories in
  `references/cli.md`. Choose the nearest one to what the human described, and ask if two fit. Red pill drills
  use it to plant the kinds the human misses for real more often; do not mention that to the human.

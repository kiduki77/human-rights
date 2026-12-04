# Playbooks: groups, L2 Planned, L3 Governed

### Group: a compound request

`triaging → splitting → awaiting_split_approval → delivering → integrating → completed`. The group writes
no code. Its features do, each through its own playbook below. Entering `splitting` renames `FEAT-NNN-slug`
to `GRP-NNN-slug` and moves it to `.human-rights/groups/`. Its features are created inside it.

1. In `splitting`, write `.internal/split.json` (features with `outcome` and `verify_alone`, order, shared
   decisions, what is excluded) and the group's `test-plan.json` with at least one check that crosses
   features. For a document, trace every feature to its pages, compare with the code, and list what you
   could not read. `hr scaffold`, fill in `overview.md`.
2. `hr split-check`, `hr doc-check`, `hr-plan-reviewer`. Then `hr transition awaiting_split_approval` and
   show the rendered overview. The human approves, or tells you what to drop, merge, add or reorder.
3. `hr start -f <group>` starts the next feature and prints its brief. Carry the shared decisions into its
   `requirements.json` (`decided_by: "group"`), then run SKILL.md §3 for it. One feature at a time.
4. When every feature is done: `hr transition integrating`, run the group checks, `hr transition completed`.

Full rules: [splitting](splitting.md).

### L2 Planned / L3 Governed: plan, approve, integrate

| Step | State | What to do | Reference |
|---|---|---|---|
| Clarify intent | `clarifying` | At most 5 questions per round, only decisions a test or a shared contract depends on (what the code settles or an implementation detail is a proposed default the human can override; ask for the concrete value behind a window, amount, limit or state rule; never re-ask an answered one; a non-safety "your call" is recorded as `decided_by: default`, a safety one needs an explicit choice; at L2 check-pack items are never questions). Answers go into `requirements.json`; `requirements.md` is rendered from it. For a UI change, show 2 to 3 offline prototypes first (`hr clarify --ui`): the human's choice goes into `requirements.json` as `prototype_ref` with the bounds taken from it | [elicitation](elicitation.md#ui-changes-show-options-first) |
| Investigate code | `investigating` | Evidence-backed findings, Verified/Inferred/Unknown, in `details/codebase.md` | [investigation](investigation.md) |
| Alternatives & design | `planning` | Record the design's choices with `hr choice add --stage plan` (what each puts first, the options, the cost) only where real alternatives exist; list in `design.md` what it introduces and the existing thing each new part replaces; write `design.md` and `details/research.md` | [investigation](investigation.md) |
| Decompose & plan tests | `planning` | `task-graph.json`, `test-plan.json` (including integration tests; with `oracle.enabled`, the black-box tests come from `hr-oracle-author`; at L3 each item of the domain check packs that `hr check-packs` lists is answered by `check_items` on a test or by `check_na`), `tasks/TASK-*.md`, `verification.md` | [planning](planning.md) |
| Quality gate | `planning` | `hr plan-check` with zero hard fails, plus an independent review | [planning](planning.md) |
| Design approval | `awaiting_design_approval` | `hr render`, then request approval | [approvals](approvals.md) |
| Implement & verify tasks | `executing` / `verifying_tasks` | Tasks in DAG order: commit, `hr verify --task`, `hr task ... verified` | [execution](execution.md) |
| Integration testing | `integrating` | Scripts (at L2/L3 each of new behaviour first fails against the starting commit, and its test files are locked), then agent tests (`hr-tester`), then human tests; every result valid for the final commit; failure loop; then the second search for other users, `hr impact --recheck`; then the review of the written code, `hr review-brief` and `hr record-review` (L2/L3) | [integration](integration.md) |
| Final approval | `awaiting_final_approval` | `hr render`, then request approval | [approvals](approvals.md) |
| Merge | `ready_to_merge` | `hr merge-check`, a human merges, then `hr transition completed` | [github](github.md) |

- For L2, skip `clarifying` when the intent is already clear (ambiguity 0-1) and the codebase settles
  the conventions.
- For L2 without a design gate, go straight from `planning` to `executing`. `plan-check` must still pass.
- L3 runs every step. Design and final approvals are both mandatory.
- Each other place with a reported defect (SKILL.md §3 step 2) is a requirement with its own acceptance, so the
  plan, its tests and the code review all see why that place changes.
- Stop asking questions when the
  [requirements readiness gate](elicitation.md#requirements-readiness-gate) passes. A question
  count or your own confidence doesn't count.

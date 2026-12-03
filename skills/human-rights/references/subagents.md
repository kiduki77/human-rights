# Sub-agents and parallel execution

Use sub-agents when the host supports them; otherwise do the same work yourself, sequentially. This
conversation is always the single writer of workflow state.

- `hr-investigator`: read-only code investigation, for evidence gathering in L2/L3 `investigating`.
- `hr-plan-reviewer`: independent review of the plan and approval documents, once per draft after `plan-check`
  passes and before you request approval. It also asks whether each task and each new module, layer or
  dependency has a requirement behind it. If it reports no hard fails, do not start a revision round for its
  weaknesses: show them to the human with the approval request, and they decide. Fix hard fails, then run it again
  only on what changed (pass it the changed files).
- `hr-code-reviewer`: at L2 and L3, reviews the written code once the tests pass and before you request
  final approval. It gets the work order from `hr review-brief` and nothing from you about what was built.
  It reports code nothing asks for, repeated code and unused code. It never edits code. You never accept
  a finding yourself: the code goes, or the human keeps it with a reason. `hr record-review` and
  `hr record-agent` refuse a report with a finding that rests on a guess (see `references/integration.md`):
  hand the printed reasons back to the sub-agent, and never edit the report to get past the gate.
- `hr-task-worker`: implements one task inside its own git worktree during a parallel batch.
- `hr-redpill-author`: when red pill mode is on, writes drill candidates for the feature before each
  approval request (`hr redpill brief --gate <gate> --json`). It submits them to the runtime itself. You
  receive a count and nothing else, and you never look at its work.
- `hr-oracle-author`: when `oracle.enabled` is on (L2, L3), writes the black-box tests from the requirements
  before the design is used (`hr oracle-brief --json`). It submits them itself with `hr oracle-submit`, and the
  runtime adds them to the plan and locks their files. It never sees the design, the task graph or the code, and
  you never edit its entries ([planning](planning.md#tests-written-by-the-oracle-author)).
- `hr-tester`: runs one agent test (browser end-to-end, UI behaviour, a backend called from outside, a desktop app, exploratory probing) against the
  approved steps and pass criteria, with evidence per step. It never edits code. The conversation that
  wrote the code never grades its own agent tests.

**Model and effort come from the repository, not from you.** Before spawning, read `hr agents --json` and
pass each role's `agent_call` fields (`model`, `effort`) as the Agent tool's `model` and `effort`
parameters. Omit a field the JSON omits, so it falls back to the session model. `hr schedule --start --json`
already puts them on each brief as `agent`. The human picks the preset during `/hrs:init`, or edits the
`agents:` section of `config.yaml`. Don't pick a model yourself.

Parallel implementation is opt-in. Use it when the user wants speed and the DAG has independent tasks.
`hr schedule` decides what may run together: no dependency, no overlapping paths, no contract or
resource conflict. Never start parallel work any other way. The loop: `hr schedule --start`, spawn one
`hr-task-worker` per brief in the same message, verify each task in its worktree, `hr worktree merge` in
dependency order, repeat, then run the full integration plan on the merged code. Details:
[parallel](parallel.md).

Host differences: [host-adapters](host-adapters.md).

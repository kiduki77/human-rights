# Implementing tasks and per-task verification

Precondition: `hr transition executing` succeeded. Any required design approval is valid, no open
questions remain, and plan-check passes.

## GitHub (depending on configuration)

For L2/L3, when the mode is in `github.issue_modes` in `config.yaml` and `hr gh status` reports
available, run `hr gh create-issues`. Showing a `--dry-run` first is fine. If GitHub is unavailable, write
"Issue creation: manual action needed (<reason>)" in the report. Never pretend it succeeded.

## Task loop (DAG order, sequential by default)

Follow the task table order (topological) in `hr status` / `overview.md`. Start a task only when all its
dependencies are `verified`.

1. Branching: one feature branch (`hr/<FEAT-id>`), or a branch or worktree per task. Sequential branches
   are enough at first.
2. `hr task TASK-001 in_progress`
3. Implement within the approved `scope.paths` / `modules`. If you need a change outside the boundary,
   **stop**: run `hr scope-change --task TASK-001 --reason "<what and why>"`, explain it to the user, and
   reclassify or re-plan. The same rule applies to small mechanical fixes in another task's scope.
   The runtime checks it: step 6 compares the task's changed files with `scope.paths` (see
   [the boundary check](#the-boundary-check)).
   While you write it, record each choice the plan did not settle (see
   [choices made in the code](#choices-made-in-the-code)).
4. Leave each task as one verifiable commit, with `FEAT-id TASK-id` in the message. `.human-rights/` document
   changes can go in the same commit or a separate one; the runtime looks only at the code tree.
5. `hr task TASK-001 implemented`, then `hr verify --task TASK-001`.
   - With uncommitted code changes, results don't count as L2/L3 evidence. Commit and re-run.
   - On failure, fix based on the printed output tail and the log path. When the same test fails as many
     times in a row as the limit allows (default 3), the runtime escalates to a human. Stop there.
     With `rollback.enabled` and a task worktree, the worktree is first reset to its last verified checkpoint and
     the failed state is kept on a side branch ([rollback](parallel.md#checkpoints-and-rollback)).
6. When it passes: `hr task TASK-001 verified`. The runtime binds the run ids, commit SHA, and code tree.
   It refuses first when the task changed a file outside its `scope.paths`.
7. Links: `hr gh link --task TASK-001 --commit <sha>`. If you opened a draft PR, add `--pr N`.
8. The result is the evidence `hr task` bound in `task-graph.json`; the task document does not repeat it.

### The boundary check

`hr task <TASK> verified` and `hr worktree merge <TASK>` list the files the task changed and compare them with
`scope.paths`. Any file outside the paths refuses the transition or the merge, and the message names the files.
To go on, revert those edits, or record the boundary change with `hr scope-change` and re-plan.

- **What counts as the task's change.** In a worktree: everything since its branch left the integration branch,
  uncommitted lines included. Otherwise: everything since the latest of the feature's base commit, the commit
  of a task already verified, and the merge of a worktree task. `.human-rights/` is never counted.
- **Paths.** An entry without a wildcard covers that file and everything under it. An entry with `*`, `?`,
  `[` or `**` is a glob over the whole path: `*` stays inside one directory, `**` crosses them.
- **Test files are inside automatically.** The files named in `test_files` by the tests tied to the task (listed
  in its `verification`, or task-level tests that name it) count as inside its scope without being repeated in
  `scope.paths`. The approved plan declares them and the fail-first rules lock them. Another task's test files
  do not count.
- **A lockfile has no exception.** A dependency change that touches `package-lock.json` or the like must list it
  in `scope.paths`, or go through `hr scope-change` like any other file.
- **No `scope.paths`.** At L0 and L1 the task is not checked. At L2 and L3 `verified` and `merge` are refused:
  declare the paths in `task-graph.json` (a plan change).
- **No git, or no base commit:** the files cannot be told and the check is skipped. L2 and L3 already need git
  for `verified`.

### Choices made in the code

The plan settles the large choices. Writing the code makes many more: a data structure, where a check lives, how
an error reaches the caller, which existing helper to follow, what to do with input the requirements did not
mention. The human wants to know why each one went the way it did, the way an interviewer asks "why this and not
that". Record each with `hr choice add` as you make it, not afterwards from memory:

```text
hr choice add --task TASK-002 --topic "Where a vehicle that stops sending is dropped"   --chose "A timestamp per vehicle, checked when the 1 Hz status tick runs"   --over "A timer per vehicle :: one timer per connection to create, reset on every message and cancel on close"   --over "Check on every incoming message :: a silent vehicle sends nothing, so it would never be checked"   --why "The status tick already runs at 1 Hz and owns the vehicle list" --basis existing_pattern   --gives-up "A vehicle is marked lost up to 1 s late"   --where src/link/registry.py:88-104
```

- **Say it as it is.** `--basis` tells how firm the reason is: the requirement fixes it, it follows existing code,
  you measured it, you reasoned it without measuring, or `default`: you took the usual way without weighing it. A
  `default` is a fine answer when it is true. Don't dress it up as reasoning.
- **Technical, and short.** Name the mechanism and its cost: work per call, copies, locks, what happens on error,
  what a caller now has to know. One sentence a field.
- **Every entry points at the code** (`--where path:lines`). The runtime refuses a file or a line that is not there.
- A task with nothing to choose (it follows an existing function line for line) gets one line:
  `hr choice add --task TASK-003 --none "<what it follows>"`.
- A choice that changes what the user would notice, or that a requirement leaves open as policy, is not yours to
  make here: stop and ask, as for any decision ([elicitation](elicitation.md)).
- A choice that departs from a plan choice is a plan change, not a code choice: re-plan.
- `hr choice drop CH-004` removes an entry you recorded by mistake.

When a task reaches `implemented`, show its choices in chat, a few lines each: what had to be decided, what you
took over what, and the cost. Nothing waits on them; the human may ask about any of them. They appear again,
rendered, in the "Choices made in the code" block of `overview.md` at final approval. At L2 and L3 `hr doc-check`
warns about an implemented task with no entry.

When a `human_review: required` task finishes, show the human a short summary: what changed and why, the
risk, and evidence links. Don't make them read all the code. If they find a problem, move the task to
`rework_required`.

When every task is done: `hr transition verifying_tasks`, then `completed` (L0/L1) or `integrating`
(L2/L3). `verifying_tasks → integrating` opens only when every task is `verified`.

`hr schedule` shows which task is next in DAG order even when you work sequentially.

## Parallelism

When the user wants speed and the DAG has independent tasks, use [parallel.md](parallel.md) instead
of this loop. `hr schedule --start` creates one worktree per conflict-free task, `hr-task-worker`
sub-agents implement them concurrently, and `hr worktree merge` brings them back in dependency order.
Integration is always re-verified on the exact merged code version.

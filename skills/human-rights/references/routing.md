# Adaptive Router: classification criteria

Classify after the probe. For each axis give `score` (0-3), `basis` (the evidence, with paths and symbols
where possible), `confirmed` (did you verify it in code or with the user?) and `confidence`
(low/medium/high). **The runtime adds 1 to any unconfirmed low-confidence axis**, so that ambiguity never
makes a change look safer than it is. If you are sure, confirm it and send `confirmed: true`.

## Axes

| Axis (`key`) | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| Intent ambiguity `ambiguity` | behaviour and scope clear | only wording/details open | some behaviour/scope open, a default can be proposed | core operating policy undecided |
| Change scope `scope` | one file/component | several files in one module | several modules | crosses system boundaries (process, service, device) |
| Architecture impact `architecture` | existing pattern as is | small new function/component | new module or shared-interface extension | core interface / data model change |
| Risk `risk` | small, reversible impact | user inconvenience | possible data corruption or security exposure | serious safety, security or integrity risk |
| Verification difficulty `verification` | easy to check automatically | needs a targeted test | needs an integration environment or manual check | depends on hardware/time, hard to observe |
| Dependency complexity `dependency` | independent | one prerequisite | several ordered tasks | cross-dependencies, external teams/systems |

## Mode rules (enforced by the runtime; not a score total)

- **L3**: `risk` >= 3, or `architecture` >= 3, or four or more axes >= 2, or any safety flag.
- **L2**: any of `scope`, `architecture`, `risk`, `dependency`, `ambiguity` >= 2, or any approval flag.
- **L1 with a plan approval**: `risk` = 2 and every other axis at most 1, with no flag and no raise from the
  module's history. The change is clear and contained and only its path is risky (payments, stored data), so
  it skips the documents, reviewers and final approval of L2, but the human approves the plan in chat before
  any edit: `hr approve plan --quote "<their words>"` records it and starts the work, and `hr transition
  executing` refuses until then. The owner's floor and policy still raise it to L2 or L3, and
  `routing.risk_only_l1: false` in `config.yaml` turns this off.
- **L1**: any axis at 1.
- **L0**: every axis 0.

Gates: L2 and L3 require design approval, and L3 also final approval (`routing.design_gate_modes` / `final_gate_modes` in
`config.yaml`). If L2 is taken out of `design_gate_modes`, an L2 change still requires design approval when `architecture` >= `routing.l2_design_gate_min_arch` (2). Flags force gates as below.

## Flags (`--flags`, comma-separated)

| Flag | When | Effect |
|---|---|---|
| `physical_safety` | affects physical safety of people or equipment | L3 + design and final approval (never released) |
| `vehicle_command` | changes vehicle command targeting or flight control | L3 + design and final approval (never released) |
| `auth` | authentication / authorization logic | approval required, at least L2 (L3 if `risk` = 3) |
| `secrets` | creating, storing or transmitting secrets | same |
| `destructive_migration` | data deletion, irreversible schema change | same |
| `irreversible_external` | the change adds or alters an irreversible external action: what a payment charges, an email sends, a deploy pushes, and when | same |

Add a flag when in doubt. A change that only makes the code refuse such an action in more cases (a new state
check before a charge) adds or alters no external action: score its `risk` instead. Once a flag gate has triggered, the runtime keeps it across reclassification
(sticky).

### Check packs: what to verify for a flag

A flag locks the gates. It does not say what to verify. Each built-in flag has a short checklist, a check pack,
under `skills/human-rights/check-packs/<flag>.md`, with 5 to 8 items that name concrete failure modes: for `auth`,
cross-user access, privilege checks on the server and token expiry; for `destructive_migration`, the rollback
path, locks and timeouts, data preservation; for `vehicle_command`, disconnect, ACK timeout, duplicate command and
the fail-safe state. Every item has an id (`AUTH-1`).

- **Which packs apply.** The packs of the feature's flags, and any pack whose path globs match a declared or
  changed path (the paths the floor uses). There is no routing flag for the `ui` pack: the owner sets
  `check_packs.ui_paths` in `config.yaml` (for example `["src/ui/**", "**/*.tsx"]`). The same works for a pack of
  the repository's own: `check_packs.payments_paths` triggers `.human-rights/check-packs/payments.md`.
- **The repository's own packs.** A file `.human-rights/check-packs/<name>.md` replaces the shipped pack of that
  name whole, so copy the shipped file and edit it. A file with a new name is triggered by its `_paths` entry. A
  file with no item lines is refused, so an override cannot silently check nothing. Lines look like
  `- AUTH-1 Cross-user access: ...`.
- **Where they show up.** `hr check-packs` lists the packs and the state of each item. The briefs of
  `hr-oracle-author` (`hr oracle-brief`), `hr-tester` (`hr test-brief`) and `hr-plan-reviewer` include them at
  every mode. At L3, plan-check refuses an item with neither a test nor an N/A reason
  ([planning](planning.md#check-packs-check_items-check_na)). At L2 and below the packs are guidance.

## Floor: paths the owner always gates

The axes are your estimate, so an under-scored change would go through ungated. The owner can list paths that
always need at least a given level in `.human-rights/floor.yaml`:

```yaml
"migrations/**": L2
"src/auth/**": L3
```

- The runtime applies the floor after scoring and after the flags. It raises the mode to the highest matching
  level and never lowers it. You cannot skip it or score around it. The raise is recorded: the classify output,
  `state.json` (`routing.floor`) and the `classified` event say which rule fired, on which paths, and the
  level it was raised from.
- A rule matches a path when the glob matches (`*` also crosses `/`), when the path is the rule's directory,
  or when the path is inside it. `**/secrets/*` does not match a top-level `secrets/x`, so the owner lists both.
- The paths checked are the union of: the files you declare with `--paths` (the files you expect to touch,
  known before any edit), every file changed between the commit the feature started from and HEAD, and every
  uncommitted or untracked file. Declared paths cover L0 before the change exists. The real diff covers what
  you did not expect to touch.
- The raise follows the normal gates. A floor of L2 adds the design gate, and L3 adds both.
- Guard: from `executing` onward (`executing`, `verifying_tasks`, `integrating`, `awaiting_final_approval`,
  `ready_to_merge`, `completed`), a transition is refused with `[floor]` when the declared paths or the diff hit
  a rule above the feature's mode. Run `hr classify` again with `--paths` and the floor raises the mode. If that
  adds a design gate after execution started, the next transition is refused until the design is approved:
  go back through `clarifying` or `rework_required -> planning`.
- Only the owner changes the floor, with `hr floor add|remove`, which is a human decision (`--quote`). Each
  change records a hash of the rules in `.human-rights/floor.seal`. A hook denies the agent's edits to both
  files. See [config](config.md#floor).
- The runtime compares the file with that record at `hr classify` and at every transition from `executing`
  onward. A file that differs, a missing file, rules with no record, or both files gone where a floor existed
  before are refused with `[floor]`, for every feature. Layout and comments do not count; only the rules do.
  When you see this, stop and show the message to the human. Do not restore or edit either file.
- An owner who edits `floor.yaml` by hand runs `hr floor accept` afterwards. It prints the rules as they are
  and records them. `hr floor add|remove` are refused until then, so that a new rule does not record a changed
  file along with it.

## History: modules that went wrong before

The floor is the owner's list. The history is what the event logs say. When the paths a feature touches fall in a
module with recent trouble, `hr classify` adds 1 to the effective `risk` score. Nothing here is an input from
you, and no flag skips it.

- **Module.** The first path segment (`services/billing/api.py` is `services`). When the first segment is a common
  source root (`src`, `lib`, `app`, `packages`), the first two (`src/auth/login.py` is `src/auth`). A file at the
  top of the repository, and `.human-rights/`, belong to no module. A feature counts toward every module it
  touches. The paths are the same union the floor uses (declared with `--paths`, the diff since the start commit,
  uncommitted files). A finished feature keeps its paths in a `touched_recorded` event.
- **When it applies.** The module has at least `routing_history.min_features` (5) completed features, and in the
  last `routing_history.window_days` (90) days it has at least `routing_history.incidents` (1) escaped defects or
  intent mismatches, or at least `routing_history.rework_rounds` (3) rework rounds (entries to
  `rework_required`). Older incidents and rework do not count. With fewer completed features the history is
  not used, and the classify output says so when it would otherwise have applied. The feature being classified does
  not count itself.
- **What it does.** `risk` + 1, once however many modules trigger, never above 3, and it stacks with the +1 for an
  unconfirmed low-confidence axis only up to 3. Nothing lowers a score. `axes` keeps the score you gave;
  `effective_scores.risk` has the bump. The mode follows the normal rules: `risk` 1 to 2 turns L1 into L2 and its design
  gate, `risk` 2 to 3 turns L2 into L3.
- **Where you see it.** Every classify prints a line `risk raised 1 -> 2 by the history of the paths touched` and one
  line per module with the numbers behind it. Show those lines to the human with the mode. They are also in
  `routing.reasons`, `routing.history` (`risk_before`, `risk_after`, the evidence) and the `classified` event.
- **Every defect counts here.** This measures where things go wrong, not what the reviewer saw, so all escaped
  defects and intent mismatches count, whatever `--visible-at-approval` says. The review-miss numbers in
  `hr metrics` keep their own definition.
- **Guard.** From `executing` onward, a transition is refused with `[history]` when the touched paths now fall in
  a module whose history applies and the last classification did not (the paths were not declared, or an incident
  was recorded since). Run `hr classify` again with `--paths`.
- **Thresholds** are in `config.yaml` ([config](config.md)). `hr metrics --by-path` lists each module with the counts,
  which ones raise risk, and, for a module with a long clean run, a suggestion in text that the owner consider
  relaxing its gate policy. That suggestion changes nothing: relaxing is the owner's decision.

## Boundary policy: limits, forbidden paths, triggers

The floor raises the level for paths. `.human-rights/policy.yaml` also limits how much an agent may change, and
what it may not touch at all. It is optional and sealed like the floor (`policy.seal`):

```yaml
paths:                       # the floor's rules, same meaning as floor.yaml
  "src/auth/**": L3
triggers:                    # boundaries that raise the mode, e.g. migrations or public API files
  "migrations/**": L2
deny_paths: ["infra/prod/**"]
limits:
  max_files: 20              # changed files, code and tests (lock files are not counted)
  max_code_lines: 800        # lines added plus removed in code files
  max_deleted_test_files: 0
  allow_new_dependencies: false
```

- **Both files work.** `floor.yaml` stays. When both exist the rules are combined, and for one glob the stricter
  level wins. To move a rule over the owner runs `hr policy add paths <glob> <level>`, then `hr floor remove <glob>`.
- **Triggers and paths raise the mode** at `hr classify` and at every transition from `executing`, exactly like
  the floor. The classify output names a trigger as a "boundary trigger".
- **Numbers and forbidden paths stop you early.** `hr task <id> verified` is refused with `[policy]` when the
  change is over a limit (the numbers come from `hr change-size`) or touches a `deny_paths` glob, whether the
  path is declared with `--paths` or already in the diff. Every transition from `verifying_tasks` on checks
  again. The message lists the numbers and the paths. Stop and show it to the human: split the work, or the
  owner changes the boundary.
- **An override is the human's.** A forbidden path is allowed for one feature only with
  `hr policy override "<glob>" --quote "<their words>"`. It covers the paths that glob names and does not change
  the policy.
- **Only the owner changes the policy**, with `hr policy set|unset|add|remove|accept` (human decisions, `--quote`),
  the same way as the floor: a hook denies your edits to `policy.yaml` and `policy.seal`, and a file that
  differs from its record is refused with `[policy]`. Do not restore or edit either file.
- A limit that is set cannot be checked on a change that cannot be measured (no git history), and is refused.

## Other places that use the same thing

The probe finds where to edit. That is not the same as what the change affects. "Show the waypoint number
on each map pin" edits one marker component, and the altitude card that also shows a waypoint number never
calls it. A reference search returns nothing, the pins get numbers, the card keeps its old numbering, and
every test passes.

Before you score:

1. Name the thing the request changes, as the user sees it: a value, an order, a label, a state, an
   identifier. Not the file.
2. Search for it under each name it goes by (`waypoint`, `sequence`, `order`, `index`), and look at who
   produces it, who transforms it, and who shows, stores or sends it.
3. Count the places outside the files you expected to edit. One or more means `scope` is at least 1, and a
   shared model or rule behind them means `dependency` is at least 1. Put the places in each axis's `basis`.
4. Pass the result to `hr classify` with `--concept`, `--searched` and `--consumers`. The runtime records it
   and prints it; a classification without it says that no search was recorded.

This costs a few searches, so do it for L0 too. At L0 and L1 the result goes into the completion summary
("Other places that use it"). At L2 and L3 it becomes the impact table: see
[investigation](investigation.md#impact-other-places-that-use-it).

## The same defect elsewhere

The search above follows what a change touches. A bug report needs a second search, which follows the
mistake. "The report header and the CSV export show dates as 2024-1-5" names two places. The person saw those
two because they opened them. The audit log, the reminder e-mail and the invoice footer each format a date by
hand too, one with `str(d.month)`, one with a `%-m` format, one through a local helper. None of them calls the
code you were pointed at, and a search for the text of the bad line finds one of the three. What the person
means is "dates come out wrong", and they mean all of them.

When the request reports something broken (wrong output, accepted bad input, a missing check, a value from
the wrong source):

1. **State the defect as the rule it breaks**: "dates shown to people are zero-padded ISO dates", "every
   event time comes from the service clock". A rule names what must be true everywhere, not where you saw it
   fail. Take it at the width the person means, not the width of their example: "an archived project can still be
   edited" is said about the project they saw; the rule is that a finished record (archived, closed, deleted)
   takes no more changes, and that no command acts on a record in a state where it makes no sense.
2. **Search for the rule, not the line.** Look for every place that produces, checks or shows the thing
   the rule is about, and read how each one does it: a different expression, a check on the wrong value, a
   check that tests `== 0` where it needs `<= 0`, a helper that copies the bug. Say which searches you ran.
3. **Sort each place.**
   - **Same defect**: it breaks the same rule for the same reason. It is in scope by default.
   - **Looks alike, meant to differ**: its docstring, a test, the domain or a caller needs it as it is (a
     machine-readable export that must keep raw numbers, a signed adjustment that must accept negatives, a
     timestamp that must be real time). It stays out, and you cite that evidence.
   - **Not sure**: fix it by default and say so, as for a same-defect place. Ask first only when fixing it
     could break something a person or a caller relies on. "You only asked about X" is never a reason to
     default to leaving it.
4. **Say both lists before you change code**, at every level: in the L0 note or the L1 plan ("You named A
   and B. The same defect is in C, D and E, and I will fix them too. F looks the same but keeps raw cents
   because the accounting import reads it"), or in the first clarifying round at L2 and L3. Then go on: a
   person who did not know about C, D and E still wants them fixed, and can narrow the scope in reply.
5. **Record it.** The places you fix count toward `scope` when you classify. At L2 and L3 each one is a
   requirement with its own acceptance and test. If the person narrows the scope, the places they drop go
   into `scope.out` with their words, not into the completion summary as "not asked for".

A same-defect place that you found and left alone without the person's say is the failure this section
exists to prevent. Fixing a look-alike that was meant to differ is the opposite failure, and the evidence
in step 3 is what keeps you out of it.

## The pre-probe: what the runtime finds without a model

Before you score, run `hr classify --probe --paths <the files you expect to touch>`. It costs no tokens and
changes nothing about the mode. From `git log` and the owner's files it prints four things and records them
as `impact_scan`:

- **Co-changed files:** files committed together with those paths in at least `impact_probe.min_cochanges` (3) of
  the last `impact_probe.lookback_commits` (200) commits and in at least `impact_probe.min_rate` (30%) of the
  commits that touched the paths. Commits touching more than `impact_probe.max_files_per_commit` (50) files,
  commits that only rename, lockfiles and generated files do not count.
- **Rules hit:** the `floor.yaml` and `policy.yaml` rules (paths, triggers, `deny_paths`) the paths match.
- **Linked invariant surfaces:** an active invariant in `intent/invariants.yaml` whose `paths` the change
  touches lists other paths. Those are surfaces tied to the same rule.
- **Sensitive paths:** names that look like authentication, secrets, payment, migrations or cryptography.

Use the list as a starting point for the search above, not as the search. `hr impact --scan` records the
same for the files the change touches so far. At L2 and L3 every co-change candidate and every linked
invariant surface needs a row in `impact.consumers` (`change`, `check` or `unrelated` with a reason): the plan
check and `hr impact --recheck` refuse without it. At L0 and L1 the list is information. The history bump
under [history](#history-modules-that-went-wrong-before) is separate: it reads the event logs, this reads
`git log`, and only that one can raise `risk`.

## Examples

- "Center the login card." The probe shows only `LoginCard.css` is involved and no shared layout, so
  every axis is 0: **L0**. If the card uses a shared `AuthLayout`, `scope` = 1: L1.
- "Add input error hints." The validation logic is located and needs a targeted test, so
  `verification` = 1: **L1**.
- "Add social login." `auth` flag, a new OAuth callback module (`architecture` = 2): **L2, approval required**.
- "Connect several drones to the GCS at once and control each one by selecting it." `vehicle_command`,
  connection model change (`architecture` = 3): **L3**.

## Input format

Write the axes to a file (or pipe them on stdin with `--axes -`):

```json
{
  "ambiguity":    {"score": 3, "basis": "max vehicles and policy for deselected vehicles undecided", "confirmed": false, "confidence": "high"},
  "scope":        {"score": 3, "basis": "src/link, src/command, src/ui", "confirmed": true, "confidence": "high"},
  "architecture": {"score": 3, "basis": "global single connection src/link/conn.py:12 -> per-vehicle sessions", "confirmed": true, "confidence": "high"},
  "risk":         {"score": 3, "basis": "a wrong command target flies the wrong vehicle", "confirmed": true, "confidence": "high"},
  "verification": {"score": 2, "basis": "needs several SITL instances", "confirmed": false, "confidence": "medium"},
  "dependency":   {"score": 2, "basis": "registry -> router -> UI order", "confirmed": true, "confidence": "medium"}
}
```

```bash
.human-rights/hr classify --flags vehicle_command --axes @.human-rights/features/FEAT-001-multi-drone/details/axes.json
```

## Size: one feature or several

For L2 and L3, the classification also records whether the request is one feature:

```bash
.human-rights/hr classify --axes @axes.json --size single --size-reason "one endpoint and its screen"
.human-rights/hr classify --axes @axes.json --size compound --size-reason "sign-up, log-in and reset ship separately"
```

`compound` means two or more results that can each be verified and shipped on their own. The runtime
refuses to leave `triaging` or `clarifying` at L2/L3 without a size, and refuses to plan a compound
request as one feature. L0 and L1 skip the decision. Criteria and the group workflow:
[splitting](splitting.md).

## Reclassification

Run `hr classify` again (with all axes) as soon as you find: a wider scope after exploring, a public
contract change, an unexpected dependency, or a major verification failure.

**Always reclassify when clarifying ends, and decide the size again.** The user's answers usually lower `ambiguity` (a decided policy is
no longer ambiguous: score it by what is *still* open), and they can also change `scope`, `risk`, or
`verification` (for example "only the monitor tab" narrows scope). Update each axis's `basis` to cite the
answers. The runtime refuses to leave `clarifying` until a classification newer than entering it exists.

Moving to a lower mode is allowed, but safety-related approval requirements that already triggered stay.
Tell the user the new classification and why in one line.

## Sampling ungated decisions

The floor stops under-grading on the paths the owner named. The sample measures it everywhere else. About one
in N L0 and L1 decisions (`grading_sample.one_in`, default 20) is picked at random.

- **You do not know which one.** The runtime rolls when `hr classify` first leaves a feature at L0 or L1, and
  records the result in a file you cannot read. Nothing shows it while you work: score every change the same
  way. Never look for the pick, never ask whether a feature was picked, and never classify again to change
  your odds (a second classification does not roll again).
- **It is asked later, not when the change is done.** When a picked feature completes, `hr status` lists it
  under "ungated decisions to review", and the next approval request names it in "next human decision". Show
  it to the human together with that request.
- **Show the decision and the diff.** `hr sample show <FEAT-ID>` prints the six scores with their evidence and
  the diff of the change. Paste it as it is, then ask the one question: would you have wanted a gate here?
- **Record the answer, never your own reading.** Only the human's chat message answers:
  `hr sample answer <FEAT-ID> yes|no --quote "<their words>"`. If the message is ambiguous, ask again.
- **A "yes" is only counted** as a measured under-grade. It does not change any level. `hr metrics` shows the
  rate with the number of answers behind it, and `hr sample` lists what is waiting.

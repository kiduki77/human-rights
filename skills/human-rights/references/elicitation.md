# Intent elicitation

Goal: resolve, by asking, only the undecided user decisions that change what gets built. Before asking,
check what the code can already tell you.

## Procedure

1. From the request, extract the **goal, observable behaviour, boundary conditions, and forbidden behaviour**.
2. Check the facts in the existing code. Don't ask about conventions it already settles (libraries,
   error handling, naming); present them as **proposed defaults** instead.
3. For each candidate question, ask: "Does the answer change the architecture, an API contract, a safety
   policy, or the acceptance criteria?" If not, drop it or turn it into a default.
4. Ask **at most 5 questions** per round. Give each one options, a recommended default, and one line on what
   the choice changes. If the host has a question UI (for example `AskUserQuestion` in Claude Code), use it.
   Ask only a decision whose answer changes behaviour a test would check, or a contract others use. What the
   code's conventions settle, or an implementation detail, is not a question: write it as a proposed default
   (`decided_by: "code"` or `"default"`) that the human sees in the plan and can override. Do not ask again what
   was answered: carry the answers forward. When a time window, an amount, a limit or a state rule depends on the
   answer, ask for the concrete value ("which order states, and up to how many days after delivery?"), not only
   the category.
5. Write what the request asks to keep, bound or avoid into the three lists below, not into prose. Record each
   answer in `requirements.json` `decisions` (`decided_by: "user"`) and set the question to
   `status: "answered"` with `answered_by` set to that decision's id. An answered question keeps only `id`, a short
   `text`, `status` and `answered_by`: drop `proposed_default` and the options. Ask follow-ups only about issues
   the answers raised.
   If the human delegates a non-safety decision ("your call", "you decide"), record your proposal with
   `decided_by: "default"` and a `reason` that notes the delegation, and close the question: the overview flags it
   for a close read. A safety decision cannot be delegated that way (below).
6. End every round with three groups: `confirmed decisions / proposed defaults / still open`.

## Example question round

```
These 3 decisions change the design. Everything else proceeds with defaults.

1. Max simultaneous vehicles: 2 / 4 (recommended: the current UI is a 4-pane layout) / unlimited
   -> changes the connection registry size and the UI layout.
2. A vehicle that gets deselected: keeps its mission (recommended) / switches to LOITER
   -> safety policy. I won't implement without an answer.
3. Switching target while a command is in flight: after the ACK (recommended) / immediately
   -> changes the command router's state transitions.

Proposed defaults: keep the existing MAVLink library; show a toast when a 5th vehicle tries to connect.
```

## Rules for `requirements.json`

- Mark safety-related decisions `safety: true`. **A `safety: true` decision must have `decided_by: "user"`**;
  otherwise plan-check hard-fails. "Your call" does not settle it: show one concrete proposal and ask the human to
  accept or change it explicitly. Record `decided_by: "user"` only on that explicit choice, never with "your call"
  as the quote.
- At L2, domain check-pack items are guidance (`plan-check` does not require them): never turn one into a blocking
  or safety question, and do not write `check_items` or `check_na`. They matter at L3 only.
- A decision's `reason` is required only when `overrides_user_answer` is set or `decided_by` is not `user`.
- An unanswered question that affects the design is `blocking: true`; a safety-related one is
  `safety: true`. While any remain open, the runtime refuses to enter implementation.
- Give every `must` requirement verifiable acceptance criteria (`acceptance`). "Works well" is not a
  criterion. Take quantitative thresholds (counts, latency, time) only from the user's answers or from a
  design decision with stated evidence.
- Write down what must hold, with a test behind each item, in `requirements.json`:
  - `constraints` (`CON-001`): a measurable bound, such as a dimension, a latency, a resource limit or a reused
    design token. Each has a `target`, the value or range it must stay within. Take it from the user's answer or
    from the code, not from a guess.
  - `invariants` (`INV-001`): something that stays true across components before and after the change, for
    example that waypoint numbers match on the map, the altitude chart and the mission list.
  - `forbidden` (`FOR-001`): a prohibited change or side effect, or an explicit non-goal, for example "do not
    resize the map area" or "do not alter existing flight command payloads". Forbidden behaviour you extracted in
    step 1 goes here.
  - Each item has `id`, `text`, `tests` (ids of the tests that would fail if it broke) and, when a vague request
    became this item, `clarified_from`: the words of the request and how you read them.
  - The lists are optional at L2 and required at L3. At L3 a list with no items says why in
    `constraints_none_reason`, `invariants_none_reason` or `forbidden_none_reason`; the human reads the reason.
- Check the decisions and the three lists above against what the owner decided, once the store has entries
  (`hr intent relevant --paths ... --concept ...`). When a decision or an item is about what an active entry of
  `decisions.yaml` or `invariants.yaml` covers, plan-check refuses until it says which it is: `consistent_with:
  ["CD-001"]`, or `supersedes: "CD-001"` when it replaces the entry. Superseding is the human's call: ask them,
  and set `decided_by` to `user` only after they said so in chat. You never edit the store. See
  [intent](intent.md#conflicts-and-drift).
- Bump `revision` on every change. Changing it after design approval invalidates the approval; that is
  intended.
- `requirements.md` is rendered from this JSON by `hr render` (scope, requirements with acceptance criteria, open
  items; the revision is in the block). Write only a 1-3 line summary there and anything the JSON does not hold.
  Do not retype the tables.

## UI changes: show options first

A request such as "add a clean mission panel on the right" leaves layout, width, density and hierarchy open, and
people often cannot say what they want until they see it. When the request is about UI layout or interaction, or
the human asks to see options, start the prototype step. The runtime never starts it on its own judgement; you
do, with `hr clarify --ui`, while the feature is `clarifying`.

1. `hr clarify --ui` creates `.internal/prototypes/` and prints the brief, plus the owner's earlier preferences
   and decisions that match (read them; do not offer an option the owner has rejected).
2. Write **2 to 3** HTML files there. Each is one self-contained file (inline CSS, no remote URL, no external
   script, so it opens offline) that shows a **distinct** layout, width, density or visual hierarchy for the
   change. Colour variations are not options. Use the repository's own tokens and styles where they exist, and
   show the regions the change must not disturb.
3. Register each: `hr clarify --ui add .human-rights/.../.internal/prototypes/narrow.html --title "Narrow panel"
   --summary "280 px panel, one column, dense"`. The runtime stores its hash. The files are git-ignored; the
   record in `prototypes.json` is committed.
4. `hr view --prototypes --open` writes the picker page. The human looks at each option, chooses one (or
   "none of these"), writes adjustment notes, and copies a block into the chat. Record it with
   `hr review-submit --quote "<its first line>"`. Never retype it, and never write `prototypes.json`: it holds the
   human's words and only the runtime writes it. If they choose none, their notes say what to change: write new
   options and ask again.
5. From the choice and the notes, write into `requirements.json`: `prototype_ref` (the hash `hr clarify --ui
   status` prints), and the layout and style bounds the prototype shows, each carrying the same `prototype_ref`:
   - `constraints`: the width range, the density, any dimension or token, each with a `target`;
   - `invariants` and `forbidden`: the placement, and the regions that must be preserved ("the map area keeps its
     size", "the existing toolbar is not moved");
   - `clarified_from`: the human's note and how you read it. A bound needs tests like any other item, and a test
     that checks one is given to `hr-tester` together with the prototype (`hr test-brief`).
6. The runtime will not leave `clarifying` for `planning` while the step is open, and plan-check refuses when
   `prototype_ref` is not the hash the human chose, when no bound carries it, or when the prototype file changed
   after the choice. The choice, the notes and the bounds appear in the `hr:prototype` block of `overview.md` and
   on the review page, so the human approves them with the rest of the intent. If the human decides the feature
   needs no prototype, they say so in chat and you run `hr clarify --ui skip --quote "<their words>"`.

A chosen preference reaches repository intent memory only if the human asks for it, through `hr intent promote`
with their words ([intent](intent.md)). Never write `.human-rights/intent/` yourself.

## Requirements readiness gate

Move on to `investigating` / `planning` only when all of these hold:

- [ ] You can state the problem being solved, who it is for, and what is in and out of scope.
- [ ] The normal, failure and edge-case behaviours that matter for this feature are defined.
- [ ] Questions and conflicts with major design impact are resolved.
- [ ] Every must requirement has verifiable acceptance criteria.
- [ ] (L3) Constraints, invariants and forbidden changes are listed, each with a target where it is a constraint,
  or the list says why it is empty.
- [ ] Remaining assumptions are low-risk, recorded in `assumptions`, and visible to the user.
- [ ] Core safety-related policies are settled by user decision. Otherwise, **do not implement**.

Don't end elicitation because of a question count or your own confidence score.

When the gate passes, re-score the axes with the answers (`ambiguity` by what is still open, plus any axis
the answers narrowed or widened) and run `hr classify` before `hr transition`. Tell the user the new mode and
gates in one line. A drop from L3 to L2 can remove the design and final gates unless a flag or
`routing.*_gate_modes` keeps them.

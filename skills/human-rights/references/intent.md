# Intent memory

A feature's decisions, preferences and invariants live in its own folder. When the feature completes, the next
one starts without them, and the human repeats themselves. `.human-rights/intent/` keeps what the owner wants to
outlive a feature. It is git-tracked, owner-sealed, and read by the agent before it asks.

## Files

| File | Kind (`hr intent promote <kind>`) | Id | Holds |
|---|---|---|---|
| `invariants.yaml` | `invariants` | `INV-001` | what must stay true across features, with the paths it covers and the tests that guard it |
| `decisions.yaml` | `decisions` | `CD-001` | architectural and policy decisions that apply across features |
| `preferences.yaml` | `preferences` | `PREF-001` | choices the human made, and the alternatives they rejected |
| `delegation.yaml` | `delegation` | `DLG-001` | areas where the owner lets the agent decide without asking |
| `intent.seal` | | | the hash of the four files at the owner's last decision |

Each YAML file is a mapping of entry id to entry. Superseded and removed entries are kept under an `archived:`
key at the end of the same file. The files are read by the same small YAML reader as `floor.yaml` and
`config.yaml` (PyYAML when installed), so write them as the runtime does: a list is inline (`["a", "b"]`), a
text is one quoted line without `"` or `\`.

## Entry schema

```yaml
INV-001:
  text: "A session expires 30 minutes after the last request"
  paths: ["src/auth/**", "src/session.py"]
  concepts: ["session", "login"]
  checks: ["tests/test_auth.py::test_expiry"]
  provenance: "FEAT-003 / DEC-002"
  quote: "yes, sessions must always expire after 30 minutes"
  by: "owner"
  at: "2026-12-01T05:07:29Z"
archived:
  INV-000:
    text: "..."
    superseded_by: "INV-001"
    archived_at: "2026-12-01T05:07:29Z"
    archived_by: "owner"
    archived_quote: "..."
```

| Field | Type | Meaning |
|---|---|---|
| `text` | text, required | what holds, was decided, was preferred, or may be decided without asking |
| `paths` | list of globs | the files it applies to (`src/auth/**`; a directory covers what is under it) |
| `concepts` | list of tags | what a change is about (`session`, `error handling`); matched as whole words, ignoring case |
| `checks` | list of test refs, invariants only | the tests that guard it (`path::name`); `hr intent promote invariants` says when none is named |
| `rejected` | list, preferences only | the alternatives the human turned down |
| `provenance` | text | `FEAT-NNN / DEC-NNN`, `FEAT-NNN` or `owner` (the active feature when `--from` is not given) |
| `quote`, `by`, `at` | text | the human's words (chat), who recorded it, when |
| `superseded_by`, `removed`, `archived_at`, `archived_by`, `archived_quote` | archived entries only | what replaced the entry (or `removed: true`), and who archived it, when, with their words |

An entry with neither `paths` nor `concepts` applies everywhere. An unknown field is refused, so a typo does
not silently drop a constraint. `hr intent list --json` and `hr intent relevant --json` print the parsed
entries for tools that read the store.

## Reading it

- `hr classify` prints the active entries that match its `--paths` (the paths you declare) and `--concept`.
  `hr intent relevant --paths ... --concept ...` prints them on its own: run it at `triaging` and `clarifying`,
  before you ask the user a question, and do not ask again what an entry already settles.
- Only active entries are printed. Archived ones are in the file and in `hr intent list --archived`.
- An invariant is not a suggestion. Plan so it holds, plan the check that guards it into the test plan, or
  ask the human before departing from it.

## Conflicts and drift

Planning and integration check the feature against the store, at L2 and L3. Nothing here writes to it, and nothing
settles a conflict: it is shown to the human, and the plan is refused until the file says what the feature does.

- **Which invariants apply.** An invariant matches when a path the feature declares (`hr classify --paths`) or a
  task may change (`scope.paths`) falls under one of its `paths`, or a concept the feature names (`--concept`,
  `impact.concept`, `impact.searched`) is one of its `concepts`. An invariant with neither applies to every
  feature. At integration and final approval the paths the code really changed count too; an invariant they pull
  in that the plan never named is refused with `[intent drift]`.
- **Each matching invariant needs a test or a waiver.** A test names it in `covers_intent` (or runs one of the
  entry's `checks`), and is a real test: not `static`, not `required: false`. Otherwise `requirements.json` holds
  `intent_waivers: [{"id": "INV-001", "reason": "..."}]`. A waiver is the human's to accept: it is listed in "read
  closely" and approving the design accepts it. A decision of this feature that supersedes the invariant, with
  `decided_by` user, stands in for the test.
- **A decision or item that overlaps an owner's entry says which it is.** A decision, constraint, invariant or
  forbidden item whose text holds a `concepts` tag of an active entry of `decisions.yaml` or `invariants.yaml`, or a
  path its `paths` cover, carries `consistent_with: ["CD-001"]` (they agree) or `supersedes: "CD-001"` (it replaces
  the entry). The runtime finds the overlap by words and paths and cannot tell a contradiction from an agreement, so
  it makes the writer commit to one and shows the claim to the human. `supersedes` needs `decided_by: user` (or
  `group`) on the item: only a human changes what the owner decided, so ask, and record their answer first.
  A superseded entry stays active until the owner runs `hr intent promote ... --supersedes ID --quote`.
- **Where it shows.** `hr plan-check` and the transition to `awaiting_design_approval` list the refusals. The
  "read closely" list of `overview.md` has a line for each matching invariant (what stands behind it), each entry a
  decision replaces and each `consistent_with` claim; the review page lists the invariants and replaced entries
  as rows of its first section, tagged "owner's rule".
- **Drift rate.** `hr metrics` counts a feature as drifted when a test that guards a global invariant ended failed,
  or the owner superseded a decision or invariant while it was active. The rate is drifted features over all
  features; the line also gives how many features had a test guarding an invariant.

## Changing it

Only the owner changes the store, and only through human decisions (`--quote` in chat, or `--by` at a terminal):

- `hr intent promote <kind> --text "..." [--paths ...] [--concept ...] [--checks ...] [--rejected ...]
  [--from FEAT-NNN/DEC-NNN] [--supersedes ID] --quote "<words>"` adds an entry. `--supersedes` moves the old
  active entry to `archived:` with `superseded_by` and the quote.
- `hr intent remove <ID> --quote "<words>"` moves an entry to `archived:` with `removed: true`. Nothing is
  deleted silently. The owner who wants a line gone edits the file and runs `hr intent accept`.
- `hr intent accept --quote "<words>"` records the files as they are, after a hand edit or when `[intent]`
  reports a change nobody recorded.

**Promotion is never automatic.** When a feature reaches `completed`, the runtime prints the decisions the
human made in it (`decided_by: user` or `group`) that no entry cites yet, with their `FEAT-NNN / DEC-NNN`
reference, and writes nothing. Tell the human which ones could outlive the feature and ask. Run
`hr intent promote` only on their reply, with their words as the quote.

The same holds for a UI prototype the human chose in `clarifying` ([elicitation](elicitation.md#ui-changes-show-options-first)).
The choice lives in the feature (`prototypes.json`, `prototype_ref` in `requirements.json`). When the human says
it should hold for later features too, run `hr intent promote preferences --text "..." --rejected "<the options
they turned down>" --from FEAT-NNN --quote "<their words>"`; the runtime prints that line after the choice and
writes nothing. At the start of a prototype step it prints the entries of `preferences` and `decisions` that
match, so new options do not repeat one the owner rejected.

## Seal and guard

Like the floor: every promote, remove and accept writes `intent.seal`, a hash of each file's parsed content
(layout and comments are free). `hr classify` and every transition from `executing` on are refused with
`[intent]` while the files and the seal disagree, a file is missing, entries have no record, or the store and
its seal are gone where one existed before (the state of the feature, or the git history, remembers it).
`hr intent promote|remove` are refused until the owner runs `hr intent accept`. The PreToolUse hook denies the
agent's writes to the five files, and `intent promote|remove|accept` without `--quote`. Commit the directory.
Like the floor, this is not a security boundary: an agent that rewrites a file and its seal on purpose gets
through.

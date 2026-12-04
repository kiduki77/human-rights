# Codebase investigation and implementation research

## Code investigation (`investigating`)

Never settle a design without investigating. Cover only what is needed, but back every claim with evidence.

- Relevant files, symbols, call paths, state and data flow.
- Reusable modules and existing tests, including the command that runs them. That command goes straight
  into the test plan.
- Change impact, compatibility, concurrency, performance, security and safety constraints.
- Label each finding:
  - **Verified**: confirmed by reading or running code (`src/link/conn.py:40-88`, command output).
  - **Inferred**: guessed from names or structure. If the design relies on it, mark it as a risk.
  - **Unknown**: could not be confirmed. If it drives a design decision, turn it into a question or a test.

Put the results in a table in `details/codebase.md` (template `details-codebase.md`). The design document
gets only a 3-5 line conclusion and a link.

When the investigation is broad in L2/L3, delegate it to the `hr-investigator` sub-agent. Give it the
goal, what you already know, and the questions it must answer. Before promoting a returned claim to
Verified, re-check yourself any claim the design depends on.

If the investigation reveals a wider scope, a contract change, or a hidden dependency, reclassify with
`hr classify`.

### Impact: other places that use it

For L2 and L3, write what the probe started into `requirements.json` as `impact`. The plan check refuses a
plan without it, and `hr render` shows it as a table in `design.md` and `overview.md`, so the human approves
it with the design.

```json
"impact": {
  "concept": "the waypoint's display number",
  "searched": ["waypoint", "sequence", "displayNumber", "order"],
  "consumers": [
    {"id": "IMP-001", "where": "src/ui/MapMarker.tsx", "uses": "draws the number on the pin",
     "relation": "change", "tasks": ["TASK-001"], "evidence": "src/ui/MapMarker.tsx:40-52"},
    {"id": "IMP-002", "where": "src/ui/AltitudeCard.tsx", "uses": "labels each row with the number",
     "relation": "change", "tasks": ["TASK-002"], "evidence": "src/ui/AltitudeCard.tsx:18-31"},
    {"id": "IMP-003", "where": "src/mission/store.ts", "uses": "saves the order",
     "relation": "check", "tests": ["TEST-012"], "evidence": "src/mission/store.ts:60-88"},
    {"id": "IMP-004", "where": "src/link/upload.ts", "uses": "sends the MAVLink sequence",
     "relation": "unrelated", "reason": "uses the protocol sequence, not the display number",
     "evidence": "src/link/upload.ts:22-40"}
  ]
}
```

- Before you write the table, `hr classify --probe` (or `hr impact --scan`) lists what the runtime found
  without a model: files that usually change together with yours, and surfaces an invariant links to. Each
  one needs a row here, found by you or not. See
  [routing](routing.md#the-pre-probe-what-the-runtime-finds-without-a-model).
- `change`: this place is edited. Name the task (`tasks`).
- `check`: this place is not edited but must still work. Name a test that would show it broke (`tests`). A
  static check does not count. If no test exists, add one to the plan.
- `unrelated`: found by the search and not affected. Say why (`reason`). Listing it shows the human that you
  looked and decided, which they can disagree with.
- Every row needs `evidence`. A row you could not confirm is Inferred: say so in `uses`, and treat it as
  `check`.
- A search that found nothing is a valid result: `"consumers": []`, with the terms you searched for.
- When several places must agree ("the map and the altitude card show the same number for the same
  waypoint"), write that rule as a requirement with acceptance criteria, and give it a test that looks at
  both places at once.

## Design choices (early `planning`)

A design is a set of choices, and each one trades something for something else. Record each with
`hr choice add --stage plan`. `design.md` shows them in its `<!-- hr:choices -->` block, and they are part of what
the human approves: the plan part of the design approval holds their hash, so changing one after approval sends
the feature back to `planning` like any other plan edit.

- The default choice is **the smallest safe change to the existing structure**. Don't favour introducing
  new technology.
- Record a choice only where real alternatives exist. Don't invent straw men. If the design has only one
  real option, record `hr choice add --stage plan --none "<why no other fits>"`.
- **Say what the choice puts first** (`--priority`), as a property someone could check, and why it comes first
  here: the latency of a command, the frame rate of a view, memory on the device, consistency after a crash, the
  number of modules a change touches. "Performance" or "simplicity" alone is not a priority.
- **Weigh each option in technical terms** (`--over "<option> :: <why it lost>"`): the mechanism and what it does
  to the priority and to the rest, such as work per message, round trips, copies, locks held, what happens on
  failure, how many places change, what a test needs. Give numbers you know, and say "not measured" when you
  don't. Use `--basis measured` only for numbers you measured.
- **Say the cost you accept** (`--gives-up`): the complexity, the delay, the memory, the dependency, the case the
  choice handles worse. Every real choice gives something up; a choice that costs nothing was not a choice.
- **Say when to choose again** (`--revisit-if`): the load, size or requirement at which another option wins.
- `--where` can name the existing code the choice builds on. It is optional at the plan stage.
- For external libraries and standards, check the **version actually in use** and its compatibility (lock
  files, official docs). If you can't check, mark it Unknown.

An example of the level of detail:

```text
hr choice add --stage plan --topic "How the map takes position updates from several vehicles"   --priority "The map stays at 60 fps with 4 vehicles at 50 Hz each (200 messages/s): the operator steers by it"   --chose "Keep the latest position per vehicle in a map and draw once per animation frame"   --over "Update the view on every message :: 200 redraws/s; each one lays out the whole marker layer"   --over "Parse in a Web Worker :: frees the main thread, but adds a copy per message and a second build target"   --why "Drawing work stops depending on the message rate; parsing is not the cost (not measured)"   --basis reasoned   --gives-up "Up to one frame (16 ms) of display delay, and positions between frames are never drawn"   --revisit-if "The map has to draw the full track, not only the latest position"
```

Output: the choices in `design.md` (rendered by `hr render`); details in `details/research.md`.

Then list what the design introduces: each new module, layer or dependency, with the requirement behind it,
the existing thing found in the investigation, and why it was not used. If the design adds nothing,
write "Nothing new".

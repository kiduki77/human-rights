<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png">
  <img alt="human-rights" src="assets/logo-light.png" width="280">
</picture>

<p><b>AI writes the code. Humans own the decisions.</b></p>

<p>A human-led, AI-executed development workflow for Claude Code.<br>
It picks how much process each request gets, and a small runtime enforces the human approvals.</p>

<p>
<img alt="version" src="https://img.shields.io/badge/version-0.5.0-b4441c">
<img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-1d1b16">
<img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab">
<img alt="dependencies" src="https://img.shields.io/badge/dependencies-stdlib%20only-2f7a4a">
<a href="https://github.com/kiduki77/human-rights/actions/workflows/test.yml"><img alt="tests" src="https://github.com/kiduki77/human-rights/actions/workflows/test.yml/badge.svg"></a>
<img alt="license" src="https://img.shields.io/badge/license-MIT-blue">
</p>

<p>
<a href="#is-this-you">Is this you?</a> ·
<a href="#faster-is-not-better">The question</a> ·
<a href="#why">Why</a> ·
<a href="#quick-start">Quick start</a> ·
<a href="#how-it-works">How it works</a> ·
<a href="#big-requests-are-split-first">Splitting</a> ·
<a href="#what-the-runtime-enforces">Enforcement</a> ·
<a href="#red-pill-mode">Red pill mode</a> ·
<a href="#parallel-execution">Parallel</a> ·
<a href="#reference">Reference</a>
</p>

<img alt="Red pill mode refusing an unread approval, then accepting it once the planted row is named" src="assets/redpill-demo.gif" width="720">

</div>

# human-rights: human-in-the-loop AI coding workflow for Claude Code

human-rights is an open-source Claude Code plugin that keeps developers in control of AI-generated code. It sizes
the process to the risk of each request, clarifies intent before planning, and requires a human to approve the
design and the final change. A deterministic Python runtime, not the prompt, enforces those rules: an approval is
bound to the plan and the code it approved, a later change invalidates it, and every test run is recorded as
evidence.

```text
> /hrs:new connect several drones to the GCS and control each one by selecting it

mode: L3  |  required gates: design, final  (vehicle command targeting / flight control change)

3 decisions change the design:
  1. max simultaneous vehicles    2 / 4 (recommended) / unlimited
  2. a deselected vehicle         keeps its mission (recommended) / switches to LOITER
  3. switching target mid-command after the ACK (recommended) / immediately
...
plan quality gate: PASS
Design approval needed. Approve, point at anything that looks wrong, or ask for changes, in chat.
```

<br>

## Is this you?

- You type "LGTM" on a diff you scrolled past.
- The agent picked the schema, the retry policy, and the error handling. You found out in code review, or in production.
- "Tests pass" is something the agent told you.
- You approve the plan because it is too long to read.

Then you have given up rights you did not know you had: to be asked before the agent decides, to see
the evidence, and to say no before the work starts. **[Install the plugin](#quick-start) and take them back.**

## Faster is not better

**AI can make you a faster developer. Can it make you a better one?**

Writing good code and shipping good software used to be the same skill. They have come apart. The agent
writes the code now. What is left to you is the judgment: what to build, which trade-off to take, what a
test has to prove, and whether to sign off. That judgment is a skill, and a skill you stop using gets weaker.

- In a randomized trial by Anthropic (January 2026), engineers who learned a new library with AI help
  scored **17% lower** on a quiz of what they had just used than those who coded by hand, and they were not
  meaningfully faster. The gap was widest on debugging questions. Those who asked the AI to explain
  concepts kept their scores; those who had it produce the code did not. It is one small study (52 mostly
  junior engineers, one library). [Source](https://www.anthropic.com/research/AI-assistance-coding-skills)
- In Stack Overflow's 2025 survey, 84% of developers use or plan to use AI tools, and more of them distrust
  the accuracy of the output (46%) than trust it (33%).
  [Source](https://survey.stackoverflow.co/2025/ai)

Think of the last thing an agent built for you:

- Can you say why it is designed that way, and which alternative was rejected?
- Do you know what its tests prove, or only that they are green?
- If it broke in production tonight, could you debug it without the agent?
- Did you read what you approved?

If the answers are no, you did not decide anything. You pressed a button, and your name is on the result.

Your employer measures how fast you ship. Nobody measures whether you can still tell a good design from
a bad one, and that is the part of your job an agent does not replace. human-rights is built to keep you
doing it: the decisions that shape the design are asked of you, the evidence is put in front of you, and
[red pill mode](#red-pill-mode) checks whether you read it.

It does not yet measure whether you understand the code itself. The drills test whether you read what
you approve, which is a start. And every technical choice comes with its reasons: what the design puts first,
the options it weighed, the cost it accepts, and the same for each choice made while writing the code. You see
why it was built that way, the way an interviewer asks "why this and not that".

## Why

AI agents now write more code than anyone can review line by line, and unverified code gets approved anyway.
**human-rights doesn't make you read every line.** It puts in front of you what you decide on: the
requirements, the acceptance criteria, the risks, the reason for each change, and the evidence.

<table>
<tr><th width="50%">Without it</th><th width="50%">With it</th></tr>
<tr><td>Every request gets the same heavy process, or none at all</td><td>Trivial edits finish immediately; risky changes get questions, design review, and gates</td></tr>
<tr><td>A big request becomes one plan too large to review</td><td>It is split into features, and you approve that list before any work starts</td></tr>
<tr><td>The agent guesses at undecided policy</td><td>Decisions that change the design are asked as 3-5 focused questions; safety policy must come from you</td></tr>
<tr><td>"Tests pass" because the agent said so</td><td>A pass is a recorded run on the commit you approve</td></tr>
<tr><td>An approval survives plan changes</td><td>Approvals are bound to plan hashes and code fingerprints, so any change invalidates them</td></tr>
<tr><td>On a long plan every row gets the same attention, so the ones that matter get skimmed</td><td>The overview opens with a short list of rows to read closely and why: decisions you did not make, assumptions at medium or high risk, high-risk tasks, and what each routing flag lets happen. It is a pointer, never a verdict</td></tr>
<tr><td>The agent made dozens of technical choices and you saw none of them</td><td>Each choice is recorded as it is made: what it puts first, what it took over what and why, what it costs, and where it is in the code. The design's choices are part of what you approve; the ones made in the code are there to read and learn from, with a plain "no strong reason" when that is the truth</td></tr>
<tr><td>You approve a wall of text you didn't read</td><td>Reports lead with the conclusion and your decision, filler wording is rejected, and <a href="#red-pill-mode">red pill mode</a> checks that you read them</td></tr>
</table>

It is a Claude Code plugin with two parts:

<table>
<tr>
<td width="50%" valign="top">

**One skill**

Picks the process for each request. That ranges from "just fix it" to "ask, investigate, design, get
approval, test everything, get approval again".

</td>
<td width="50%" valign="top">

**A deterministic runtime, `hr`**

Enforces what the skill can't be trusted to enforce: state transitions, approvals bound to hashes and
commits, test evidence, and failure escalation.

</td>
</tr>
</table>

## Quick start

> **Requirements:** Python 3.8+ (stdlib only), git, Claude Code.
> Optional: an authenticated `gh` CLI for Issues/PRs, and `pip install jsonschema` for schema checks.

```text
/plugin marketplace add kiduki77/human-rights
/plugin install hrs@human-rights
/hrs:init                                 set up .human-rights/: report language, sub-agent models, review drills
```

```text
/hrs:new center the login card            L0: changed and checked in one pass
/hrs:new add social login with Google     L2: questions, design, approval
/hrs:new add login                        compound: split into features, you approve the list
/hrs:new docs/spec.pptx                   a specification: features traced to its pages
/hrs:status                               where are we, what do you need from me
/hrs:resume FEAT-001                      pick up in a new session
/hrs:review FEAT-001                      the summary, and the plan to review in your browser
/hrs:approve                              approve the gate the feature is waiting on
/hrs:verify FEAT-001                      run the approved test plan
/hrs:redpill on 5 hard                    review drills: frequency and difficulty (off / status)
/hrs:hotfix login is down                 ship now, review within a deadline (design and final approval deferred)
/hrs:metrics                              lead time, rework, drill catch rate
/hrs:list                                 every group and feature, as a tree
/hrs:abort FEAT-001                       stop; records and branch are kept
```

The first run creates `.human-rights/` in your repo. When the workflow needs a decision, it stops and asks you in chat.

## How it works

<table>
<tr>
<th width="25%">🟢 L0 Direct</th>
<th width="25%">🟢 L1 Focused</th>
<th width="25%">🟡 L2 Planned</th>
<th width="25%">🔴 L3 Governed</th>
</tr>
<tr>
<td valign="top"><i>"Center the login card."</i><br><br>probe, minimal change, minimal check<br><br><b>Approval:</b> none</td>
<td valign="top"><i>"Add input error hints."</i><br><br>short plan, change, targeted test<br><br><b>Approval:</b> only if a flag forces it</td>
<td valign="top"><i>"Add social login."</i><br><br>questions, investigation, design, task DAG, verification<br><br><b>Approval:</b> design, when architecture or risk calls for it</td>
<td valign="top"><i>"Control several drones from one GCS."</i><br><br>everything, plus required integration and regression tests<br><br><b>Approval:</b> design <b>and</b> final</td>
</tr>
</table>

The router scores six axes from 0 to 3: ambiguity, scope, architecture, risk, verification difficulty, and
dependencies. Each score comes with its evidence, whether it was confirmed, and a confidence level.
Unconfirmed low-confidence scores get bumped up. **The mode is never a score total.** One high axis can
force L3 on its own, and so can one flag (`physical_safety`, `vehicle_command`, `auth`, `secrets`,
`destructive_migration`, `irreversible_external`). Gates triggered for safety are never released by
reclassification.

```mermaid
flowchart LR
  U[request] --> R[Adaptive Router] --> P[code probe] --> D{mode}
  D -->|L0 / L1| Q[change + check] --> O[summary]
  D -->|L2 / L3| I[ask] --> C[investigate] --> A[design + DAG + test plan]
  A --> H{design approval}
  H -->|changes| I
  H -->|approved| E[implement + verify tasks]
  E --> V{integration tests}
  V -->|fail| X[classify] --> E
  V -->|pass| Z{final approval}
  Z -->|approved| M[merge]
```

<details>
<summary><b>The L2 / L3 path, step by step</b></summary>

<br>

<table>
<tr>
<td width="25%" valign="top"><b>1 · Intent elicitation</b><br>Only questions whose answers change the architecture, a contract, a safety policy, or the acceptance criteria. Conventions in the code become proposed defaults.</td>
<td width="25%" valign="top"><b>2 · Code investigation</b><br>Every finding is labelled Verified, Inferred, or Unknown, and backed by <code>path:lines</code> or command output.</td>
<td width="25%" valign="top"><b>3 · Design, DAG, tests</b><br>Each task gets a boundary, contracts, acceptance criteria, and verification. The integration plan is fixed <i>before</i> approval.</td>
<td width="25%" valign="top"><b>4 · Quality gate</b><br>Hard fails: uncovered requirements, unverifiable tasks, cycles, a safety policy decided without you, contract conflicts.</td>
</tr>
<tr>
<td valign="top"><b>5 · 👤 Design approval</b><br>By a human, bound to the plan's hashes.</td>
<td valign="top"><b>6 · Implement + verify</b><br>In DAG order, one verifiable commit per task, in parallel worktrees when the tasks are independent.</td>
<td valign="top"><b>7 · Integration testing</b><br>Everything on one commit. Failures are classified and routed back, then the full plan re-runs. Then an agent that did not write the code reads the diff for code nothing asked for. Each defect the tester reports needs a fix or your decision.</td>
<td valign="top"><b>8 · 👤 Final approval</b><br>By a human, bound to the verified commit, with the size of the change counted from the diff (files, lines in code and tests, new dependencies, per task). Then merging follows your repo's rules. Auto-merge is off.</td>
</tr>
</table>

</details>

## Big requests are split first

"Add login" is several features. A 120-page specification is a handful of changes and a lot of
background. Planned as one feature, either one produces an approval nobody can review. So the first
judgment on a request is its size, and a compound request becomes a group of features:

```mermaid
flowchart LR
  U[request or document] --> S{one feature?}
  S -->|yes| F[L0-L3 workflow]
  S -->|no| G[split into features]
  G --> A{you approve the list}
  A -->|drop / merge / add / reorder| G
  A -->|approved| N[next feature] --> F
  F -->|done| N
  N -->|all done| C[check the features together]
```

- **You approve the scope before any work starts**: each feature's result, the order, the decisions they
  share, and what was left out and why.
- **Each feature then runs the normal workflow**, one at a time, with its own grade and approvals. A
  feature that turns out to be compound splits again.
- **The folders show the split.** A group is `groups/GRP-001-login/`, with its overview on top and its
  features inside. You open one folder and read downwards.
- **A document is traced both ways.** Features cite their pages, pages that are not requirements are
  listed as excluded, and parts that could not be read are listed for you to check.

## What the runtime enforces

The skill decides *what to do*. `hr` decides **whether it's allowed**, from evidence on disk and never
from the agent's description of what happened.

<table>
<tr>
<td width="33%" valign="top"><b>No coding on open safety questions</b><br>Implementation is refused while blocking or safety questions remain, or while a safety policy was decided by default.</td>
<td width="33%" valign="top"><b>No approval for a broken plan</b><br>Plan-check hard fails block the approval request itself.</td>
<td width="33%" valign="top"><b>Approvals bound to their subject</b><br>Design approval hashes the plan. Final approval binds to the code tree, with <code>.human-rights/</code> excluded. Any change invalidates the approval and pulls the state back.</td>
</tr>
<tr>
<td valign="top"><b>A pass is a recorded run</b><br>The exit code, commit, code tree, and log hash are recorded. After a code change a result is <code>stale</code>, unless nothing the test covers was touched.</td>
<td valign="top"><b>Repeated failures escalate</b><br>Each failure becomes a <code>FAIL-NNN</code> record. Three in a row, and the feature blocks until a human decides.</td>
<td valign="top"><b>Tamper-evident history</b><br>The event log is a hash chain, so <code>hr check</code> catches edits and deletions. <code>hr resume</code> reconciles state with git and GitHub.</td>
</tr>
<tr>
<td valign="top"><b>Scope approved before work</b><br>A compound request can't be planned as one feature. Its features start only after you approve the list, and changing the list needs approval again.</td>
<td valign="top"><b>No filler in what you read</b><br>Documents and plan text are scanned for filler phrases (English and Korean lists; the reviewer covers other languages). A hit blocks the approval request.</td>
<td valign="top"><b>Machines test first</b><br>Your "it passed" is refused until every script and agent test has passed.</td>
</tr>
<tr>
<td valign="top"><b>A test must be able to fail</b><br>At L2 and L3 a script test of new behaviour runs first against the commit the feature started from. Its pass counts only after that run failed.</td>
<td valign="top"><b>Test code is bound</b><br>A test names the files that decide its result. Edit one after the test passed, and final approval lists the diff and waits for your decision.</td>
<td valign="top"><b>Paths you mark are always gated</b><br>List paths in <code>.human-rights/floor.yaml</code> with a minimum level. A change that touches one is raised to it in code, whatever the agent scored. Only you change the list (<code>hr floor add</code>). <code>policy.yaml</code> adds limits on files, lines, deleted tests and new dependencies, and forbidden paths.</td>
</tr>
</table>

> [!NOTE]
> None of this replaces GitHub branch protection. The records are evidence, not a security boundary.

### Verification is decided with the design

What is tested, who runs it, what counts as a pass, and what it costs to run are all part of the
plan you approve. Changing any of it later invalidates the approval.

| Run by | For | Evidence |
|---|---|---|
| **script** | anything a command can decide | exit code + log, bound to the commit |
| **agent** (`hr-tester`) | browser end-to-end, UI states, a running backend (the state it leaves, not only the response), a desktop app, exploratory probing | a result and an evidence file for every approved step; a separate agent from the one that wrote the code |
| **human** | what a machine cannot do, with the reason stated | your report in chat, asked for only after every machine test passes |

- Every step of an agent or human test states the result that must be observed. "As expected" doesn't pass plan-check.
- At L2 and L3 a script test of new behaviour must fail before the change. `hr verify` runs it in a temporary
  worktree of the commit the feature started from, with the test files of the current tree, and records that run.
  A later pass counts only after a failing run. An error there (the module does not exist yet) counts as failing
  and is shown as "failed before: error", apart from "failed before: assertion/failure". A missing tool or a
  failed worktree setup (`worktree.setup_command`, `worktree.shared_paths`) is an environment error, not a failing
  test, and is never accepted as the failing run. A test that passes
  before the change is reported and not accepted: you decide whether it is a regression test (re-type it, a plan
  change) or does not test the change (the test is fixed). `regression` and `static` tests are exempt. Any other
  test sets `fail_first: false` only with a reason, and you read the reason next to the test.
- A script test names the files that decide its result (`test_files`). The runtime keeps their content when the
  test is locked, at the run that failed before the change or at the first pass. Editing one later does not
  re-open the design approval, so an unattended agent can keep working. The change goes to final approval
  instead: it lists each file with the diff since the lock, and approval waits until you accept each change in
  chat or the file is put back. Only the files a test names are bound. A helper or fixture it imports is not.
- You can set a short list of environments in the config (`verification.environments`, strongest first, for
  example `[hardware, staging, sim]`). A test names the environment it is meant for, and a run states where it
  ran. A pass somewhere else is not `passed` but `passed in a substitute environment`, shown with both. At L0
  and L1 it counts as verified. At L2 and L3 final approval lists these separately and waits until you accept
  each one in chat as a disclosed gap, or the test runs again in its planned environment.
- A script test can set `compare_base: true`. `hr verify` also runs it at the commit the feature started from
  (the same temporary worktree and the same run a fail-first test uses, so it is not run twice), keeps the
  normalized output of both under `evidence/<TEST-ID>/`, and the documents and the review page show a "Changed
  behaviour / Preserved behaviour" block: what the output and exit code were before and after. Timestamps, UUIDs,
  durations, localhost ports, memory addresses and the working directory are replaced before comparing, and the
  block lists them. The owner can add regexes in `verification.compare_normalize`. A change the plan did not
  expect (a regression test whose output changed) is marked. Only script tests are compared, not agent steps or
  screenshots.
- Before the runtime writes command output, a tester's report, an event or a text evidence file, it replaces
  secrets (Bearer and Basic headers, cookies, cloud and GitHub keys, private keys, passwords in URLs and in
  `PASSWORD=`-style assignments) with `[REDACTED:<kind>]` and records how many. The set is conservative, a commit
  SHA is never touched, and you can add regexes under `verification.redact_patterns`. Screenshots and recordings
  are not inspected: the runtime reminds you to look at them. Stored hashes are taken over the redacted bytes.
- The plan names its regression scope (`targeted` or `full`) and why. Each test lists the paths it covers,
  so a later fix re-runs only what it could have broken, and the table shows the estimated run time.
- Changes that cross a module or process boundary come with a diagram, and so does each task that changes a flow.

### Human decisions, in chat

Approvals, review comments, manual test results, releasing escalations, red pill controls, hotfixes, answers on sampled ungated decisions, changes to the path floor and the change boundary (`policy.yaml`), a more permissive autonomy profile, and what goes into the repository's intent memory belong to you.
You make them by saying so in chat:

```text
you> TEST-014 looks wrong: finishing in 60 s doesn't prove anything     points at an item (review concern)
you> fine, approved                                                     design approval
you> TEST-013 passed on the bench, video: https://example.com/recording manual test result
you> approved; the field radio test is still pending, I accept that     final approval with accepted risk
you> I fixed the SITL image, retry                                      releases an escalation
you> the weaker assertion in TEST-012 is fine                           accepts a test change
```

A `UserPromptSubmit` hook captures what you type. The agent records your decision with
`hr ... --quote "<your words>"`, and the runtime accepts it only if the quote is in your latest message,
sent after the gate opened. The agent can't approve on its own: without a quote from you, a plugin hook
denies those commands. If you prefer, you can still run them yourself in your own terminal
(`.human-rights/hr approve design --by alice`). Without a quote the runtime accepts a decision only at a terminal.

### Hotfix: review after the change

An urgent fix that touches a flagged area goes through the full design gate, and a drill can fire on it. Late at
night that is when you are most likely to turn drills off or approve without reading. Skipping the gate is the wrong
answer, so a hotfix defers it:

```text
you> login is down, customers are locked out. Ship the fix now, I'll review it tomorrow     /hrs:hotfix: the reason is yours
you> I read the design and the plan, approved                                                review design, after the change
you> I read the results and the diff, approved                                               review final
```

- Only the approval gates are deferred. The plan check, the floor check, the tests, the code review and the
  documents (`design.md`, the results tables) all still come before the change, so the later review reads the same
  material.
- The feature does not complete until you review. It stays open as an unreviewed hotfix, shown by `hr status` and
  `hr metrics`.
- You have `hotfix.review_within_hours` (24 by default) from the moment the change is ready to merge. After that
  the runtime refuses to start a new feature until you have reviewed it, and `hr status` says `OVERDUE`.
- Red pill drills do not run on a deferred review, so a drill never stands between you and a late-night fix. The
  hotfix needs your own words as the reason, like any decision, so the agent cannot use it to avoid a drill.
  `hr metrics` counts hotfixes and the reviews made without a drill.

### Review in the browser

`hr view --open` (or `/hrs:review`) writes `review.html` next to `overview.md` and opens it. It is one file with
no network and no libraries, in the language of `docs.language`, and it is git-ignored. It is made for coming back
to an agent that kept working and reading for a few minutes.

- **One sheet, in the order of the questions you ask.** What is built and what is not. What the agent decided.
  How we will know it is done. Where it is risky. What is new. Each section shows only the rows that need a
  judgment, with the evidence under each row: the decision and where it came from, a requirement with its tests
  and their full pass criteria, a high-risk task with its change boundary and whether a human reviews the code.
  Rows that need no judgment fold into one line you can open in place. A requirement no test covers says so.
- **Two words on each row.** "Looks fine" marks it. "Comment" opens a box under the row for what is wrong and how
  it should change. The left rail shows how far you are, and `j`/`k`, `o`, `c` and `g` move, mark, comment and
  switch to the structure view.
- **Structure** (the link at the top) is the plan drawn as a graph: feature, requirements, tasks, tests, with task
  order as dashed arrows. Drag to pan, scroll to zoom, select a node to light up the path through it, and press
  Enter to jump to its row. A group gets one lane per feature.
- **A second review opens on what you asked for.** For each comment, what the agent changed, with the old text
  struck through and the new one under it (the agent records it with `hr review-respond`). Under it are the rows
  that changed since your last review and three more picked at random to look at again. The rest fold.
- **At final approval** the sheet asks: did it come out as approved (each requirement, each test's result on the
  final commit), what was not confirmed, which findings to settle (code review and tester), and the size of the
  change. "Copy as final approval" stays off until every decision is made.
- The bar at the bottom copies what to paste into chat. The filled button is "Copy as change request" when you
  wrote comments, otherwise "Copy as approval":

```text
[hrs review FEAT-001 plan:3fa9c21b]
- TEST-010 (pass criteria): checks nothing about vehicle B => name the vehicle that must get no command
- REQ-002: wording is vague
verdict: changes
```

The agent runs `hr review-submit --quote "<the first line>"`. The runtime reads the block from your latest
message, refuses it if the plan has changed or no gate is open, and records each comment as it would a flag
and the verdict as it would an approval or a change request. A comment on the planted row of a red pill drill
is a catch, as in chat. The page has no button that approves: a decision still needs your words in chat.

### See options first, for a UI change

Layout, width and density are hard to describe and easy to point at. For a request about UI, the agent runs
`hr clarify --ui` (the runtime never starts it by itself), writes 2 to 3 offline HTML prototypes, and
`hr view --prototypes --open` shows them side by side. You pick one, or "none of these", write what to adjust,
and copy a block into the chat. The agent records it with `hr review-submit --quote`, and your choice becomes part
of the intent you approve: its hash and the width range, placement, density and preserved regions taken from it
are in `requirements.json`, in `overview.md`, and on the review page. The tester gets the prototype as a reference
for the checks that name those bounds. The prototype files are git-ignored; the record (hashes, summaries, your
choice and words) is committed. A preference that should outlive the feature reaches `.human-rights/intent/` only
if you ask, through `hr intent promote`.

## Red pill mode

<div align="center">

<i>Blue pill: approve what you're shown. Red pill: see what you're actually approving.</i>

</div>

A human gate works only if the human reads what they approve. With red pill mode on, roughly one in N
approval requests contains **one planted item that must not be approved**, or is missing one row that
must be there. You find it, and you get better at reviewing. Each drill ends with the reason it was wrong.

| Difficulty | What is planted | You find it by |
|---|---|---|
| easy | an added row that says outright that a check proves nothing or a safeguard goes away | reading the row |
| normal | a row that sounds routine but does not prove what it claims, or an assumption nobody agreed to | thinking it through |
| hard | a real row changed or left out: a pass criterion, the requirement a check covers, who made a decision, a dependency, a required check that is gone | comparing it with the requirements, the decisions, and the rest of the table |

The plants are not taken from a fixed list. Before each approval request a separate agent reads the
feature and its code and writes candidates that are wrong for that feature: an assumption you never
made, a decision of yours contradicted, a check left out, a test that passes while the requirement is
broken. The agent that asks for your approval never sees them.

A drill is only worth doing if it looks like a real miss, so the runtime refuses the cheap ones:

- **No number games.** A row that differs from the real one by a number only is accepted once per set,
  never as hard, and used last. Scanning a table for numbers is not reviewing.
- **Hard means hard.** A hard plant is a real row changed or removed, never an extra row, and it names
  what you have to compare it with. You are told that after the drill. Work nobody asked for comes as a
  real task that does more than its requirement, with no new ID to give it away.
- **No repeats.** The kind of flaw and the way it is wrong are recorded, and the next drills differ.
- **An added row is complete.** The review page shows a card for each task and test: a task with its change
  boundary, acceptance criteria and human review, a test with its type and command. An added row carries all of
  these, so its card has the same fields as a real one. The runtime refuses a candidate that lacks one. A
  changed row keeps the real row's fields, with the changed one shown changed.

On a host without sub-agents, set `redpill.author: builtin` to use the runtime's own lists and row changes.

`adaptive` difficulty (the default) starts easy, moves up after 2 catches in a row, and down after 2
misses in a row. A catch made after an approval was already refused is recorded separately and does not
move the level.

Naming every row would find any plant, so a catch that names more than `redpill.max_flags` rows (default 3)
in one approval is recorded as its own outcome. It is left out of the catch rate and the level, and the
message says why. Naming several rows for real reasons still works. Only the count changes.

Approve without noticing, and you get told off:

```text
you> approved
[blocked] You didn't really review this, did you, human? Keep approving like that and the AI really
will take your job. lol. Review it again.
```

```text
you> 승인                                            (with --language ko)
[blocked] 너는 제대로 검토하지 않았구나 인간. 이러다 다시 AI한테 일자리를 뺏기겠구나 ㅋㅋㅋ 다시 검토하거라.
```

### How to answer

Say it in chat, in your own words. Name the row by its ID or describe it.

| You say | What happens |
|---|---|
| "approved", pointing at nothing | With a plant present: told off, not approved. With none: approved. |
| You point at the planted row | Caught, and approved in the same step. You don't need to add "approved". The reason it was wrong is shown. |
| You name a row that should be there and isn't | The same, when that row is the one that was left out. |
| You point at a real row | No scolding. It is recorded as a review concern, and approval waits until the agent has dealt with it. |
| You name more than 3 rows, the plant among them | The plant is removed, and you are told it does not count toward your catch rate or level. The other rows stay review concerns. |
| "show me the answer" | The plant and the reason are shown, and it counts as missed. Approve again afterwards. |
| You ask for a change | Handled as a change request. The drill ends, and the next request draws again. |

The runtime decides whether a row you named is the plant. The agent only passes on what you named, from
your latest message.

```text
you> TEST-010 checks 2 vehicles, but we agreed on 4         caught it: table restored, approved
     Why it was wrong: you decided on four vehicles (DEC-001), and this criterion checked two.
     The real value is: AC-001, AC-002 and AC-003 met
you> TEST-011 is gone, nothing checks REQ-004 now           caught it: the row is back, approved
     Why it was wrong: without this row nothing verifies the latency limit in REQ-004.
     The row that was left out: TEST-011 4x SITL: latency during switching
     Compare with: REQ-004
you> show me the answer                                     give up: see it and why (recorded as missed)

/hrs:redpill on 5 hard                    about 1 in 5 approval requests, hard
/hrs:redpill on 10 adaptive final         final gate only, difficulty follows your record
/hrs:redpill off <reason>                 the reason is recorded, and shown in status and metrics
/hrs:redpill status                       catch rate per difficulty, kinds of flaw you miss most
```

Next to the catch rate, `/hrs:redpill status` and `/hrs:metrics` show what the rate leaves out:

- approvals given, how many of them while drills could not run, and how many named at least one row;
- rows you named that were not the plant, in total and per approval (some are real concerns, so this counts
  what you named, not whether you were right);
- drills not counted because too many rows were named;
- how long drills were off, with who turned them off and why.

Turning drills off needs `--reason`. Every on, off and change of frequency, difficulty or gates is written to
`.human-rights/redpill-log.jsonl` with who, when, how, and why. A hand edit of `redpill.enabled` in
`config.yaml` is not detected.

`/hrs:init` asks whether to turn it on, at which difficulty, and how often.

<details>
<summary><b>Why it's safe</b></summary>

<br>

- The plant exists only in the rendered review tables (`overview.md`, `verification.md`). It is never in
  the plan the agent executes and never in `design.md`. So it can't run, can't merge, and doesn't touch
  approval hashes.
- The runtime decides by random draw when to plant and which candidate to use. The candidates are stored
  where the approving agent is denied access, and that agent is instructed never to hint at a drill or
  touch the rendered rows.
- If you point at a real item instead, it is recorded as a review concern and the agent has to address it.
  The agent passes only the items you named, and the event log keeps your exact words next to each flag.
- It's off by default. Only you can turn it on, change the difficulty or frequency, or turn it off.
- `hr metrics` records drills, catches, catches after a refusal, misses, and refused rubber-stamp approvals.

</details>

## Parallel execution

`hr schedule` reads the task DAG. A task starts only when its dependencies are **verified and merged**, and
it shares no paths, contracts, or resources with anything running. Tasks with unknown footprints always
run alone.

```text
.human-rights/hr schedule --start                     one git worktree + one sub-agent brief per task
   ... one hr-task-worker per brief, all at once ...
.human-rights/hr verify --tasks TASK-002 TASK-003     each in its own worktree
.human-rights/hr task TASK-002 verified
.human-rights/hr worktree merge TASK-002 --remove     dependency order, clean, verified-and-unchanged only
.human-rights/hr verify --level all                   the full plan again, on the merged commit
```

<table>
<tr>
<td width="33%" valign="top"><b>Isolated</b><br>Worktrees live outside the repo (<code>&lt;repo&gt;.hr-worktrees/</code>), so your test runners and linters never pick them up.</td>
<td width="33%" valign="top"><b>A conflict stops the merge</b><br>A conflict aborts the merge, leaves the integration branch untouched, and sends the task back to rework.</td>
<td width="33%" valign="top"><b>Verified as integrated</b><br>Worktree evidence goes stale after merging. Final verification runs on the integrated code, concurrently where tests opt in.</td>
</tr>
</table>

### Team templates and metrics

```text
.human-rights/hr templates install --from ../org-templates   a shared report format, kept in the repo
.human-rights/hr scaffold                                    feature docs from templates (repo copies first)
.human-rights/hr metrics --all                               lead time, approval wait, rework, coverage, cost
```

Locally customized templates are never overwritten without `--force`. The runtime can't observe some
values itself (agent tokens, human review minutes, escaped defects). Record those with
`hr metrics record --kind <kind> --value <n>`.

An escaped defect or an intent mismatch is only a review miss if the problem was visible in what the human was
shown when they approved. A bug that appears after a later feature is built on top, or a need that changed after
the approval, could not have been seen, and no drill can lower that count. So both kinds take
`--visible-at-approval yes|no`, and the agent asks the human for the answer every time. `hr metrics` reports
yes, no and unknown separately. Only yes counts as a review miss, and records entered before this option
existed show as unknown.

A record that was visible at approval also takes `--category`, the kind of flaw it was, one of the red pill
drill categories (`wrong_thing_measured`, `silent_exclusion`, `safeguard_removed`, and so on). Red pill drills
then plant the kinds the human has missed for real a little more often. It is a tilt: one record changes the odds
only slightly, the weight never goes above four times that of a kind never missed, and the rule that the same
kind or way of being wrong is not planted twice in a row still comes first. The plant is still written from the
state of the feature. Records that were not visible at approval do not count.

## Reference

<details>
<summary><b>What it writes in your repo</b></summary>

<br>

```text
<repo>/.human-rights/
├── config.yaml                 repository policy
├── floor.yaml                  (optional) paths that always need at least a level, owner-only
├── floor.seal                  what the floor was at the owner's last decision
├── policy.yaml                 (optional) change boundary: limits, forbidden paths, triggers, owner-only
├── policy.seal                 what the policy was at the owner's last decision
├── autonomy.seal               (when set with `hr autonomy set`) the autonomy profile at the owner's last decision
├── autonomy-log.jsonl          every autonomy profile change: who, when, how
├── intent/                     (optional) what you decided that outlives a feature, owner-only
│   ├── invariants.yaml  decisions.yaml  preferences.yaml  delegation.yaml
│   └── intent.seal             what the files were at your last decision
├── redpill-log.jsonl           every red pill on, off and setting change: who, when, why
├── active.json                 the active feature
├── templates/                  (optional) your team's report templates
├── features/FEAT-001-multi-drone/          a feature on its own
│   ├── overview.md             for humans: conclusion, state, rows to read closely, decision needed
│   ├── requirements.md  design.md  verification.md
│   ├── review.html             (git-ignored) the plan to review in a browser, from `hr view`
│   ├── tasks/TASK-001.md ...
│   ├── details/                evidence you read only when you need it
│   └── .internal/              machine data
│       ├── requirements.json  task-graph.json  test-plan.json     written by the agent
│       ├── prototypes/         (git-ignored) offline HTML options of a UI change, from `hr clarify --ui`
│       └── state.json  test-results.json  failures.json  events.jsonl  prototypes.json  redpill.json  grading-sample.json  logs/    written by hr only
└── groups/GRP-002-login/                   a compound request, split into features
    ├── overview.md             the feature list, shared decisions, what was left out, group checks
    ├── .internal/              split.json, test-plan.json (group checks), state.json, events.jsonl
    └── features/
        ├── FEAT-003-signup/    same files as a feature on its own
        └── FEAT-004-login/
```

A request that turns out to be compound is renamed from `FEAT-NNN` to `GRP-NNN` and moved under `groups/`.
A workspace from an older version keeps working, and `.human-rights/hr migrate` moves it to this layout.

Commit `.human-rights/` with your code. `logs/` and the machine-local `hr` wrappers are git-ignored. Result
tables are generated from recorded evidence by `hr render`, never typed by the agent.

</details>

<details>
<summary><b>Configuration</b></summary>

<br>

`.human-rights/config.yaml` is repository policy. Humans edit it, and the agent is never allowed to loosen it.

| Section | Defaults |
|---|---|
| `routing` | `design_gate_modes: [L2, L3]`, `final_gate_modes: [L3]`, `l2_design_gate_min_arch: 2` |
| `github` | `enabled: auto`, `issue_modes: [L2, L3]`, `draft_pr_modes: [L2, L3]`, `auto_merge: false` |
| `verification` | `max_same_failure_retries: 3`, `default_timeout_seconds: 900`, `max_parallel_tests: 4` |
| `scheduler` | `max_parallel_tasks: 3`, `worktree_root` (default: sibling `<repo>.hr-worktrees/`) |
| `worktree` | `setup_command: ""`, `shared_paths: []`: how a fresh worktree gets `.venv`, `node_modules`, `build/` |
| `rollback` | `enabled: false`: when on, a task worktree is reset to its last verified checkpoint (the failed state is kept on `hr/failed/...`) before the feature is blocked |
| `redpill` | `enabled: false`, `one_in: 10`, `difficulty: adaptive`, `author: agent`, `max_flags: 3`, `gates: [design, final]` |
| `docs` | `language: en`, `l0_summary_max_lines: 15`, `overview_max_lines: 120`, `prose_check: error` |
| `groups` | `max_active_children: 1` |
| `agents` | model and effort per sub-agent, from the preset chosen at `/hrs:init` |

Every key: [`references/config.md`](skills/human-rights/references/config.md) · Every command:
[`references/cli.md`](skills/human-rights/references/cli.md)

</details>

<details>
<summary><b>Other hosts</b></summary>

<br>

The skill text, templates, schemas, and runtime are host-independent. Claude Code is the primary host
because its hooks are what stop the agent from approving its own work. On Codex, Cursor, or similar
hosts, point the host at `skills/human-rights/SKILL.md`. Where there are no hooks, enforce merges with
GitHub branch protection. See [`host-adapters.md`](skills/human-rights/references/host-adapters.md).

</details>

<details>
<summary><b>Repository layout</b></summary>

<br>

```text
human-rights/
├── .claude-plugin/       plugin.json, marketplace.json
├── skills/human-rights/  SKILL.md (routing + procedure) and references/ (loaded per stage)
├── skills/<command>/     /hrs:init, new, status, list, resume, review, approve, verify,
│                         redpill, metrics, abort
├── agents/               hr-investigator, hr-plan-reviewer, hr-code-reviewer, hr-task-worker,
│                         hr-tester, hr-redpill-author, hr-oracle-author
├── hooks/                approval guard (PreToolUse), active-feature reminder (SessionStart),
│                         chat decision capture (UserPromptSubmit)
├── runtime/              the hr CLI: routing/, state/, approvals/, verification/, scheduler/,
│                         adapters/github/, metrics, red pill mode, templates
├── schemas/              JSON Schemas for every .internal file
├── templates/            human-facing report templates
├── tests/                python -m unittest
└── docs/                 decisions.md (design choices)
```

</details>

<details>
<summary><b>Development</b></summary>

<br>

```bash
cd tests && python -m unittest
```

The runtime uses only the Python 3.8+ standard library, and the suite runs on 3.8 and 3.12. The tests need
`pytest` (a fixture runs it as the project's test command) and `jsonschema` (`pip install pytest jsonschema`). It runs these
scenarios end to end against temporary git repositories:

- L0 completes without approvals;
- a safety-ambiguous L3 request can't be implemented;
- plan gaps block approval, and design edits invalidate it;
- code changes invalidate final approval, while docs-only commits don't;
- final approval waits for a review of the written code, and for a decision on each finding of that review and of the tester;
- the size of the change is counted from the diff, per task from its commits, and a missing task commit falls back to its paths;
- a script test must fail before the change, and a test file edited after it passed is listed at final approval until you accept it;
- repeated failures escalate, and the agent can't approve or release an escalation;
- resume detects unrecorded commits, and tampering is detected;
- independent tasks run in real worktrees, while conflicting ones are serialized;
- merge conflicts leave the integration branch untouched, and integration re-runs on the merged commit;
- Red pill drills refuse rubber stamps and are caught, revealed, or ended correctly.

The code has no comments by convention. Explanations live in the docs.

</details>

<details>
<summary><b>Status</b></summary>

<br>

**v0.5.** All three planned phases are built, plus red pill mode. Human decisions are made in chat, and every action has its own `/hrs:<command>`. Compound requests and specification documents are split into separately approved features, and filler wording in plans and documents is rejected.

| Phase | Scope | |
|---|---|---|
| 1 | Adaptive routing, elicitation, investigation, review-aware planning, readable reports, per-task and integration tests | ✅ |
| 2 | State machine, approvals bound to plan hashes and code trees, failure loop and escalation, GitHub adapter, tamper-evident history | ✅ |
| 3 | DAG scheduling with conflict detection, worktree isolation, task-worker sub-agent, parallel tests, metrics, shared templates | ✅ |
| + | Red pill mode (review-vigilance drills) | ✅ |

Not yet run: the GitHub adapter against a live repository, and concurrent `hr-task-worker` sub-agents in
a real Claude Code session. The test suite simulates the workers' commits.

</details>

## License

[MIT](LICENSE)

<br>

<div align="center">
<sub>human-rights · AI writes the code. Humans own the decisions.</sub>
</div>

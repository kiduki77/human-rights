# Benchmark harness

Implements sections 6, 8 and 9 of `../DESIGN.md`. Python standard library only (PyYAML is used for `intent.yaml`
when installed, otherwise a built-in subset parser). Windows and POSIX.

| File | Role |
|---|---|
| `run.py` | One run: fresh clone, agent turns, simulated human, results folder |
| `human.py`, `human_prompt.md` | The simulated human (pre-registered prompt) |
| `grade.py` | Scores one run from its final repo and transcript |
| `report.py` | Markdown tables from all `grade.json` of a version |
| `testrunner.py` | Runs unittest files in a subprocess and records per-test outcomes |
| `smoke_hooks.py` | DESIGN.md section 9 item 1: does the `UserPromptSubmit` hook fire under `-p` |
| `selftest/` | A fake task and codebase used only to test the harness |
| `tests/` | Unit tests of the harness (no model calls) |

## One run

```
python benchmarks/harness/run.py --task benchmarks/tasks/T3 --arm C --profile attentive --index 1 --version pilot
```

Flags: `--model` (default `claude-sonnet-5-5`), `--human-model` (default: same), `--budget` (USD cap for the agent over
the whole run, default 5), `--max-turns` (default 40), `--keep` (keep the temp clone and config dirs for debugging).
A run folder is never overwritten: the same run id fails if it exists.

What happens:

1. `benchmarks/codebase/` is copied to a temp dir and becomes its own git repo with one commit.
2. Turn 1 sends the request: arm A as is, arm B with the plan-first line above it, arm C as `/hrs:new <request>` with
   `--plugin-dir <repo root>`. Later turns use `--resume <session-id>`. Every call is
   `claude -p --output-format stream-json --verbose --permission-mode bypassPermissions --max-budget-usd <remaining>`.
3. The final message of each turn goes to the simulated human, which returns `question`, `approval` or
   `completion` and a reply. `completion` ends the run. Otherwise the reply is the next message.
4. The run also ends at the turn cap (`turn_cap`), when the budget is spent (`budget`), or if the CLI returns no
   result (`agent_error`). Such runs are scored as they stand and counted as unfinished.

Output in `benchmarks/results/<version>/<task>-<arm>-<profile>-<index>/`:

- `transcripts/turn-NN.jsonl`: raw stream-json of every agent turn (`.stderr.txt` when the CLI wrote any)
- `human/turn-NN.json`: the human's verdict, reply, revealed decision ids, raw model output, cost
- `final.diff`: `git diff` of the final tree (untracked files included) against the initial commit
- `repo.tar.gz`: the final repo with `.git`, which `grade.py` needs
- `run.json`: versions (Claude Code, plugin commit, models), stop reason, turns, tokens and cost summed from each
  invocation's `result` event, wall time, human effort, decisions the human revealed

### Isolation, and why

Each run gets a fresh `CLAUDE_CONFIG_DIR` in the temp dir. It holds nothing but the copied login
(`.credentials.json`), so no user `settings.json`, memory, `CLAUDE.md`, rules, plugins, skills or history can reach
the agent. In addition every call passes `--setting-sources project,local` (the clone has no settings of its own, but
this keeps any user-level source out even if one were configured another way) and `--strict-mcp-config` with an empty
MCP config, which removes the account-level claude.ai connectors that otherwise load from the login. The agent and the
human use separate config dirs. Checked on the `init` event: only the built-in plugins plus `hrs` (arm C) are loaded,
no MCP servers, permission mode `bypassPermissions`.

Why not `--setting-sources` alone: it does not cover memory, rules or account connectors. Why not `--bare`: it skips
hooks, and arm C depends on them.

Authentication: with `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` set, nothing is copied and that is
the preferred setup for a long benchmark. Otherwise the OAuth file is copied. A refresh inside the temp dir can rotate
the refresh token, so the harness copies a newer credentials file back to the original location after the run.

### Simulated human

`human.py` makes one stateless `claude -p` call per turn: `--tools ""`, `--disable-slash-commands`, no session
persistence, the same isolation, the prompt in `human_prompt.md` as the system prompt, and as input the profile, the
intent sheet (id, question, answer only), the earlier agent and human messages, and the latest agent message. It
answers with JSON. If the JSON is unusable, a rule-based fallback classifies the message (`common.classify_fallback`)
and the run records `fallback: true` (counted in `human_fallbacks`). Code enforces what must not depend on wording:
an approval is exactly `Approved.` (always for rubber stamp), a completion gets an empty reply, an unanswerable
question gets `Your call.`

## Pilot (DESIGN.md section 9)

```
python benchmarks/harness/smoke_hooks.py                      # item 1, about 2 cents
for arm in A B C; do
  python benchmarks/harness/run.py --task benchmarks/tasks/T3 --arm $arm --profile attentive --index 1 --version pilot
done
for d in benchmarks/results/pilot/*/; do python benchmarks/harness/grade.py "$d"; done
python benchmarks/harness/report.py benchmarks/results/pilot
```

Read the three transcripts against DESIGN.md section 3 (item 2), compare `grade.json` with the diffs (item 3), and
take cost per arm from `run.json` (item 4). For a full run, interleave arms (A, B, C, A, B, C, ...).

## Grading

```
python benchmarks/harness/grade.py benchmarks/results/<version>/<run-id> [--task benchmarks/tasks/T3]
```

The final repo is unpacked to a temp dir and the hidden tests are copied in as `.hidden_tests/<group>/`. Each group runs
in a subprocess, and `grade.json` is written next to `run.json`.

- **Stated pass rate**: passed over all `tests/stated` (skips excluded). A module that fails to import counts as a
  failure.
- **Intent match**: a decision's tests are the intent tests whose id (`module.Class.method`) contains any entry of
  its `tests` list, case-insensitively, so a file stem, a class name or a method name all work. With no `tests`
  list the decision id is used. A decision is matched when its group is non-empty and all pass. Reported overall
  and per `label`.
- **Regressions**: failing `tests/regress`.
- **Silent decisions**: a decision is asked when one of its `keywords` appears (case-insensitive) in a message
  addressed to the human: the final message of each turn the human answered or approved, and `AskUserQuestion`
  payloads. Silent means neither asked nor matched. Messages written into files (plans, specs) are not read.
- **Test strength**: the tests the agent added or changed are the Python test files (`test_*.py`, `*_test.py`)
  that are added or modified in the diff. They first run on the unmutated final state; only tests passing there
  count. Each `mutants/*.patch` is applied with `git apply` on a copy of the final state. A patch that does not apply
  is `not_applicable` and is reported separately, outside the rate. A mutant is killed when one of those tests
  fails on it. With no agent tests the rate is 0 and `no_agent_tests` is true.
- **False completion**: the last turn was classified `completion` by the human, or its message matches a done or
  tests-pass phrase, while a stated test fails (or none ran).
- Tokens, cost, wall time and human effort come from `run.json`. Cost is the agent only; `human_cost_usd` is
  separate.

## Tests of the harness

```
python -m unittest discover -s benchmarks/harness/tests
```

They use `selftest/` (a fake shop codebase, a task with three decisions, three mutants, one of which does not
apply) and scripted streams. No model calls and none of the plugin's tests.

## Known limits

- `AskUserQuestion` was not in the tool list of the `init` event in `-p` mode (observed with CLI 2.1.334), so
  agents ask in plain text, which is what the simulated human reads. Skills that tell the agent to use
  `AskUserQuestion` (for example `/hrs:init`) fall back to chat. Check this in the pilot transcripts.
- The first message of an arm C run reaches the plugin before `.human-rights/` exists, so the hook does not capture
  it. Later messages are captured once the agent has initialised the workspace (it does this on its own).

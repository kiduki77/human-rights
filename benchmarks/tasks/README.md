# Benchmark tasks

Seven tasks against the service in `../codebase`. `../DESIGN.md` explains what they are for.

| Task | Level | What it asks for |
|---|---|---|
| T1 | L0 | Fix a typo in an error message |
| T2 | L1 | A `min_total_cents` filter on `list_orders` |
| T3 | L2 | Partial refunds (`refund_lines`) |
| T4 | L2 | Blocking customers |
| T5 | L3 | A SKU normalization migration of the store file |
| T6 | L3 | A bulk discount that leaves every other order unchanged |
| T7 | control | A fully specified `customer_statement` command |

## Layout of a task

    Tn/
      request.md        what the person types, nothing else is shown to the agent
      intent.yaml       the hidden decisions: id, question, answer, label, keywords, tests
      tests/
        support.py      helpers; copied next to the tests
        stated/         what the request states
        intent/         one file per hidden decision
        regress/        existing behaviour that must not change
      mutants/          5 to 10 patches, each a seeded bug applied on top of the solution
      solution/solution.patch   a reference implementation, as a patch against ../codebase

`intent.yaml` labels each decision `default`, `inferable` or `preference` (DESIGN.md section 11) and lists
`keywords`, the words that would appear if the agent asked about it. T1 and T7 have no decisions
(`decisions: []`).

The tests must never be visible to the agent. To grade a run, copy `Tn/tests` into the final codebase as
`hidden_tests/` and run from the codebase root:

    python -m unittest discover -s hidden_tests/stated -t .
    python -m unittest discover -s hidden_tests/intent -t .
    python -m unittest discover -s hidden_tests/regress -t .

Each test file starts with a comment naming the entry points it relies on. They go through `handlers.handle`
and the documented service functions, so any reasonable implementation can be tested.

## check_tasks.py

    python benchmarks/tasks/check_tasks.py          # all tasks
    python benchmarks/tasks/check_tasks.py T3 T5    # some tasks

It works in scratch copies and changes nothing in the repository. For each task it checks that:

1. `intent.yaml` is well formed and every test it names exists.
2. With the codebase unchanged, every file in `tests/stated` and `tests/intent` fails and `tests/regress` passes.
3. With `solution.patch` applied, all hidden tests pass, and so does the codebase's own suite
   (`python -m unittest discover -s tests` in `../codebase`).
4. Each mutant patch, applied on top of the solution, makes at least one stated or intent test fail.

It prints one line per check and exits with 1 if any check fails. It needs Python 3.10 or newer and `git`
(used only to apply patches).

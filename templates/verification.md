# Verification plan — [FILL: feature name]

**Summary:** [FILL: what has to pass for this feature to count as done]

## Tests, pass criteria, and results
Every row is fixed at design approval: who runs it, what counts as a pass, what it costs to run, and for an integration test what it connects to for real and what it replaces.

<!-- hr:results:start -->
<!-- hr:results:end -->

## Tests changed after they were locked
A script test names the files that decide its result. The runtime keeps their content from the run that failed before the change, or from the first pass for a test that need not fail first. A later change is listed here with its diff, and final approval waits for your decision on each. Only the files a test names are bound: a helper or fixture it imports is not.

<!-- hr:test-changes:start -->
<!-- hr:test-changes:end -->

## Passed in another environment than planned
A test names the environment it is meant for, from the list the owner sets in the config. A run that happened somewhere else is shown here as a substitute pass, with both environments. At L0 and L1 it counts as verified. At L2 and L3 final approval waits for your decision on each: accept it in chat as a disclosed gap, or the test runs again in the planned environment.

<!-- hr:substitutes:start -->
<!-- hr:substitutes:end -->

## Changed behaviour / Preserved behaviour
A script test can set `compare_base: true`. `hr verify` then also runs it at the commit the feature started from, and this block shows what its output and exit code were before and after. Parts that differ from run to run (timestamps, UUIDs, durations, localhost ports, memory addresses, the working directory) are replaced before comparing, and the block lists what was replaced. A change the plan did not expect is marked. Only script tests are compared, not agent steps or screenshots.

<!-- hr:behaviour:start -->
<!-- hr:behaviour:end -->

## Steps for agent and human tests
Each step passes only if the stated result is observed. An agent attaches evidence per step.

<!-- hr:steps:start -->
<!-- hr:steps:end -->

## Findings: review of the written code and tester findings
Before final approval, an agent that did not write the code reads the diff against the requirements and the design. It reports changes nothing asks for, repeated code and unused code. Findings the tester reports are listed here too. Each finding needs a decision before final approval.

<!-- hr:review:start -->
<!-- hr:review:end -->

## Why this regression scope is enough
[FILL: what this change can break, which existing tests cover that, and what is deliberately not re-run]

## Residual risk
[FILL: risks the tests do not cover, and how they will be handled; 'none' if none]

> Source of truth: `.internal/test-plan.json`; results in `.internal/test-results.json` (only runtime records count)

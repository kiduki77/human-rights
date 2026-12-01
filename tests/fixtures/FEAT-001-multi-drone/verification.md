# Verification plan — multi-vehicle connection and control

**Summary:** Done when commands provably reach only the selected vehicle, link failures stay isolated, single-vehicle behaviour is unchanged, and a human has confirmed missions survive selection switches.

## Tests, pass criteria, and results
<!-- hr:results:start -->
<!-- hr:results:end -->

## Tests changed after they were locked
<!-- hr:test-changes:start -->
<!-- hr:test-changes:end -->

## Passed in another environment than planned
<!-- hr:substitutes:start -->
<!-- hr:substitutes:end -->

## Changed behaviour / Preserved behaviour
<!-- hr:behaviour:start -->
<!-- hr:behaviour:end -->

## Steps for agent and human tests
<!-- hr:steps:start -->
<!-- hr:steps:end -->

## Review of the written code
<!-- hr:review:start -->
<!-- hr:review:end -->

## Residual risk
Real radio links behave differently from SITL; a field check is outside this feature and is noted for the release checklist.

> Source of truth: `.internal/test-plan.json`; results in `.internal/test-results.json` (only runtime records count)

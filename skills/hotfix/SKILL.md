---
description: "Ship an urgent fix now and review it later: defers the design and final approval, and starts a review deadline."
argument-hint: "<why this cannot wait> | review [design|final]"
disable-model-invocation: true
---

Follow the human-rights workflow skill at `${CLAUDE_PLUGIN_ROOT}/skills/human-rights/SKILL.md` (read it first if it is not loaded in this conversation).

The human typed this command themselves. Map `$ARGUMENTS` to `hr hotfix` and pass their message as the quote:

- A reason (`/hrs:hotfix login is down, customers are locked out`) -> `.human-rights/hr hotfix start --quote "<the words of the reason they typed>"`. The reason is the human's. When they typed the command alone, ask why this cannot wait for the review before the change, wait for the answer, and pass their words. The feature must already be classified at a grade with an approval gate (L2 or L3), and not yet at a gate.
- `review design` or `review final` -> `.human-rights/hr hotfix review <gate> --quote "<the command line they typed>"`. This is the review that was deferred: show them the rendered `overview.md` and `verification.md` first, and run it only when their message approves. It needs a new message, not the one that started the hotfix. `review` alone closes a hotfix that has no gate left to review.

Then follow the hotfix section of the approvals reference (`${CLAUDE_PLUGIN_ROOT}/skills/human-rights/references/approvals.md`). Relay what `hr` prints. If `hr` refuses, relay the message as is.

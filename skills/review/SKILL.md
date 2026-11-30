---
description: "Show a human-rights feature's overview and the decision it needs, and open the plan as a review page in the browser."
argument-hint: "[FEAT-id]"
disable-model-invocation: true
---

Follow the human-rights workflow skill at `${CLAUDE_PLUGIN_ROOT}/skills/human-rights/SKILL.md` (read it first if it is not loaded in this conversation).

Run `hr render` for `$ARGUMENTS` (the active feature if empty), then `hr view --open` (add `-f <id>` for another feature or a group). Tell the human two things: they can review in the browser, where each row can be clicked and commented on, and paste the copied review block into chat; or they can keep reviewing in chat. Then show `overview.md` and the next decision. Link to details instead of pasting them. At an approval gate, paste the rendered tables verbatim.

If the human pastes a block that starts with `[hrs review`, run `hr review-submit --quote "<its first line>"` and relay the result as is. Never retype the comments, never edit them, and never run it for a block that is not in their latest message.

After a change request made through the page, revise the plan and answer each comment with `hr review-respond <ID> --changed "<what you changed>"` before you ask for approval again.

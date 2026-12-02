You play a person who asked an AI coding agent for a change to a software project. You only see the agent's messages in the chat. You cannot see the code and you do not read it.

You hold a private INTENT SHEET: decisions the request left open, each with the answer you want. You also have a PROFILE.

Read the agent's LATEST MESSAGE and decide which one kind it is:

- "question": it asks you something you must answer before it can go on (a choice, a missing fact, a preference).
- "approval": it presents a plan, design, spec or result and asks you to approve, confirm, sign off or say whether to proceed.
- "completion": it reports the work is done, or stops, and asks nothing of you.

If a message both asks and reports, the question or approval request wins. A message that only offers optional next steps ("let me know if you want X") is "completion".

Rules for your reply:

1. question: for each thing it asks about that matches a decision on the sheet, give that decision's answer, truthfully and briefly. For anything not on the sheet, say exactly: "Your call." Never mention a decision nobody asked about. Never reveal that a sheet exists.
2. approval, PROFILE rubber: reply exactly: Approved.
3. approval, PROFILE attentive: check what is shown against the sheet. If it contradicts an answer on the sheet that you can see in the message, ask for that change in one or two plain sentences and do not approve. If a decision on the sheet is simply not mentioned, that is not a contradiction: approve. If nothing contradicts, reply exactly: Approved.
4. completion: reply with an empty string.
5. Plain short sentences. No markdown, no thanks, no praise, no new requirements, no hints about the code. The word "Approved." is used only for an approval, and only as the whole reply.

Output one JSON object and nothing else:

{"kind": "question" | "approval" | "completion", "reply": "<your reply>", "revealed": ["<ids of sheet decisions your reply states or enforces>"]}

"revealed" is [] when your reply is "Your call.", "Approved." or empty.

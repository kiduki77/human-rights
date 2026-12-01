# Check pack: irreversible_external

Active when the feature has the `irreversible_external` flag. Each item is a failure mode of an action that
reaches outside the system and cannot be taken back (a payment, an email, an external deploy, a message to a
third party). At L3 every item needs a test that names it, or an N/A reason, in `test-plan.json`.

- EXT-1 Once only: a retry, a double click or a replayed request does not repeat the action. An idempotency key or an equivalent check is tested with the same request sent twice.
- EXT-2 Right target: the action goes to the recipient, account or environment named. A test or a staging value never reaches the production target.
- EXT-3 Confirmation: the action waits for the confirmation the design names, and a refusal or a timeout does nothing.
- EXT-4 Failure midway: when the external call fails or times out, the local state says so and the action is not reported as done. A retry does not double it.
- EXT-5 Dry run: a dry run or a sandbox mode shows what would be sent and sends nothing, and it is the default in tests.
- EXT-6 Record: each action leaves a record of who, when, what and the external reference, enough to find and reverse it by hand.
- EXT-7 Limit: a loop or a bulk run stops at the stated cap, so a bug cannot send ten thousand emails.

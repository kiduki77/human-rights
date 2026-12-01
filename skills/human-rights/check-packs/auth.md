# Check pack: auth

Active when the feature has the `auth` flag. Each item is a failure mode of authentication and authorization
changes. At L3 every item needs a test that names it, or an N/A reason, in `test-plan.json`.

- AUTH-1 Cross-user access: a signed-in user A requests, changes or deletes a resource that belongs to user B, by id and by guessing the id. The answer is a refusal and B's data is unchanged.
- AUTH-2 Missing or invalid credentials: a request with no token, a malformed token, or a token signed with another key is refused on every changed entry point, not only on the one the UI uses.
- AUTH-3 Token expiry: an expired token is refused. A token that expires between two steps of one operation does not leave the operation half done.
- AUTH-4 Privilege check on the server: a user without the role calls the privileged action directly, skipping the UI. The role is read from the stored account, not from a field the client sends.
- AUTH-5 Privilege change takes effect: after a role is removed or an account is disabled, the next request is refused, including from a session that was already open.
- AUTH-6 Failure does not leak: a wrong password, an unknown user and a locked account give the same answer and about the same timing, and the log holds no password or token.
- AUTH-7 Repeated attempts: the limit on failed logins or token requests holds, and a successful login does not reset it for other accounts.

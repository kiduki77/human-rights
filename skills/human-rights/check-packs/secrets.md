# Check pack: secrets

Active when the feature has the `secrets` flag. Each item is a way a secret leaks or is lost. At L3 every item
needs a test that names it, or an N/A reason, in `test-plan.json`.

- SEC-1 Not in the repository: no key, token or password in tracked files, fixtures, test data or default config. A search of the diff for the secret's shape finds nothing.
- SEC-2 Not in output: the secret is absent from logs, error messages, exception traces, CLI output and API responses, also when the operation fails.
- SEC-3 Not in transit in clear: the secret travels only over the channel the design names (TLS, a local socket), and a request over plain HTTP is refused or never sent.
- SEC-4 Storage: the secret is stored hashed or encrypted as the design says, and the stored value differs from the input.
- SEC-5 Rotation and revocation: after the secret is replaced or revoked, the old value is refused and the new one works without a restart, or the restart is stated.
- SEC-6 Least reach: only the components that need the secret can read it. Another user, role or service asking for it is refused.
- SEC-7 Missing secret: when the secret is absent or empty, the feature stops with a clear error and does not fall back to a default or to no authentication.

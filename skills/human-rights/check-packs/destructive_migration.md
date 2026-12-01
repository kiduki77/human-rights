# Check pack: destructive_migration

Active when the feature has the `destructive_migration` flag. Each item is a failure mode of deleting data or
changing a schema in a way that cannot be undone. At L3 every item needs a test that names it, or an N/A
reason, in `test-plan.json`.

- MIG-1 Rollback path: the steps to undo the migration are written and were run once on a copy. After the rollback the schema and the data match the state before.
- MIG-2 Data preservation: row counts and a checksum or sample of the kept columns match before and after. Every dropped column or row is named in the plan.
- MIG-3 Backup first: a restorable backup exists before the destructive step runs, and the restore was tried.
- MIG-4 Locks and timeouts: the migration on a table of production size does not hold a lock longer than the stated limit, and a statement timeout stops it cleanly.
- MIG-5 Interrupted run: a migration stopped halfway (crash, timeout) leaves a state that running it again completes or that the rollback undoes.
- MIG-6 Old code during rollout: while the migration runs, the previous release still reads and writes without error. Or the plan states that the service is stopped.
- MIG-7 Dry run: a dry run lists what would be deleted or changed without changing it, and its list matches what the real run changed.

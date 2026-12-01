# Check pack: physical_safety

Active when the feature has the `physical_safety` flag. Each item is a way the change can hurt a person or
damage equipment. At L3 every item needs a test that names it, or an N/A reason, in `test-plan.json`.

- SAFE-1 Safe state on fault: on a sensor fault, a lost signal or a crash of the component, the equipment goes to the safe state the design names, and the test shows which state that is.
- SAFE-2 Limits enforced in the controller: speed, force, range and rate limits hold when the input asks for more. The limit is not left to the caller.
- SAFE-3 Stop works first: the emergency stop or the interlock acts at every step of the operation, and nothing the feature adds delays or masks it.
- SAFE-4 Unsafe input refused: a value out of range, not a number, or stale is refused and does not move the equipment.
- SAFE-5 Startup and recovery: after a power loss or a restart the equipment does not resume the earlier motion by itself.
- SAFE-6 Timing: the worst-case delay from the trigger to the safe action is measured and is within the stated bound.
- SAFE-7 Simulation is not enough alone: a test on real equipment or a hardware-in-the-loop rig is planned, or the N/A reason says what covers the gap.

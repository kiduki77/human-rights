# Check pack: vehicle_command

Active when the feature has the `vehicle_command` flag. Each item is a failure mode of sending a command to a
vehicle or changing flight control. At L3 every item needs a test that names it, or an N/A reason, in
`test-plan.json`.

- VEH-1 Right vehicle: a command goes only to the vehicle it names. With several vehicles connected, a command for one does not reach another, and an unknown id is refused.
- VEH-2 Disconnect: when the link drops during a command, the vehicle goes to its fail-safe state (hold, return or land, as the design says), and the operator sees the loss.
- VEH-3 ACK timeout: a command with no acknowledgement within the timeout is reported as unconfirmed, not as done. What the vehicle then does is tested.
- VEH-4 Duplicate command: the same command delivered twice, or one that arrives after a newer one, is applied once or dropped. Order is kept.
- VEH-5 Fail-safe state: the state the vehicle takes on any fault is stated, reachable from every mode the feature adds, and tested for each.
- VEH-6 Mode and range guard: a command that is not allowed in the current mode, or is outside the altitude, speed or geofence limits, is refused by the sender and does not depend on the vehicle refusing it.
- VEH-7 Operator override: a manual command or the stop command wins over the automatic one at any moment, and the automatic one does not resume without the operator.

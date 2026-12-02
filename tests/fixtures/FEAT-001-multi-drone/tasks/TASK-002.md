# TASK-002 — Route commands to the selected vehicle

**Purpose:** Make every command path go out through exactly one selected session.

## Flow
```mermaid
sequenceDiagram
  participant UI
  participant Target as CommandTarget
  participant S as Session
  UI->>Target: select(B) while a command awaits ACK
  Target-->>UI: queued
  S-->>Target: ACK (or 3 s timeout)
  Target->>Target: selection becomes B
```

## How
Change `src/command/router.py` only.

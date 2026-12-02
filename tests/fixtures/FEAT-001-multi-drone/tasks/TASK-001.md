# TASK-001 — Per-vehicle connection sessions

**Purpose:** Replace the global connection with a registry of sessions keyed by system_id.

## Flow
```mermaid
sequenceDiagram
  participant Link
  participant Reg as VehicleRegistry
  Link->>Reg: add(system_id, session)
  Reg-->>Link: refused if duplicate
  Link->>Reg: get(system_id)
  Reg-->>Link: session
```

## How
Change `src/link/registry.py`, `src/link/session.py` only.

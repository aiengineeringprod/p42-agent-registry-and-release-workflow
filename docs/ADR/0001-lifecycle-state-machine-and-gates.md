# ADR 0001: Release lifecycle as an explicit state machine with gates in code

**Status:** accepted (this build)

## Context
A release must be reviewed, approved and published by different people, and must not drift between approval and
publication. The rules must be testable and must not depend on how a caller phrases a request.

## Decision
- Five states and five transitions, listed in one module (`lifecycle/machine.py`). Any other pair is illegal.
- One file per transition declares its role, its gate and whether it calls the catalog.
- Gates are pure functions of a `TransitionContext`, so each can be unit-tested without a database.
- Role is checked in the service, at the point of state change, after legality and before the gate.
- Refusals (illegal, forbidden role, gate failed) are written to the audit trail in their own transaction.

## Consequences
- Adding a transition means adding one file and one test; illegal-pair tests enumerate every other pair.
- Publishing re-runs only the schema and version order, because the hash already proves the manifest is unchanged.
- Gate results are returned to the caller, so the UI can show which checks passed and which failed.

## Alternatives considered
- A workflow engine (for example a durable orchestrator). Rejected for this slice: the lifecycle is five states and
  the value here is the rules, not the scheduling.
- Checking roles only in the HTTP layer. Rejected: the service is the enforcement point and may be called by other adapters.

# ADR 0002: Canonical SHA-256 manifest hashes, and unknown outcomes instead of retried writes

**Status:** accepted (this build)

## Context
Approval must name exactly what was approved. Publishing calls a dependency whose acknowledgement can be lost.

## Decision
- The manifest hash is SHA-256 over canonical JSON (sorted keys, compact separators, UTF-8). Formatting cannot change it;
  list order does. A golden-hash test pins canonicalisation so it cannot change silently.
- Approval stores the approved hash. Publishing recomputes the hash and refuses a mismatch.
- Catalog reads are retried a bounded number of times within a deadline. The publish write is attempted once; a
  timeout becomes `unknown_remote_outcome`, leaves the state at `approved`, and is audited.
- Reconciliation is by reading the version (catalog status) and publishing again. Registration is idempotent for the
  same hash, so a repeat cannot duplicate it.

## Consequences
- Operators can see a lost acknowledgement as a visible state (approved, but registered in the catalog).
- A caller never receives a false "published" for a write that may not have landed.
- Retrying a publish is an explicit operator action, not an automatic side effect.

## Alternatives considered
- Retry writes with backoff. Rejected: a timed-out write may already have landed, so a retry can conflict or duplicate.
- Store the whole manifest in the catalog and compare on read. Rejected for now: the hash is sufficient and smaller.

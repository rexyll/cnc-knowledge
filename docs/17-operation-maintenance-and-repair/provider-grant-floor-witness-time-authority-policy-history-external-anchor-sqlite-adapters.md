# Round117-TAI-11 — Durable Root / Continuity / Client Journal Reference Adapters

**Status:** LOCAL IMPLEMENTATION / PENDING CI / NOT PRODUCTION VALIDATION  
**Scope:** Single-host SQLite persistence and process-restart recovery semantics.

## Components

- `SQLiteExternalMonotonicRoot`: immutable Root identity/generation/epoch metadata, transactional CAS, append-only commit positions, and durable request-ID outcome lookup.
- `SQLiteRootContinuityAnchor`: separate database and identity, ordered Root-position proof chain, exact commit digest binding, idempotent proof recovery, and gap/fork rejection.
- `SQLiteClientRequestJournal`: exact canonical request bytes and digest persisted before transmission; state progression PREPARED -> ROOT_COMMITTED -> ACKNOWLEDGED; conflicting request-ID reuse or invalid transitions fail closed.

## Recovery contract

1. Persist the exact client request before any Root call.
2. Submit a Root successor using expected sequence, previous digest and Root epoch.
3. Persist ROOT_COMMITTED locally after resolving the Root outcome by request ID.
4. Append/verify the Continuity proof for the exact Root commit.
5. Persist ACKNOWLEDGED only after the proof is verified.
6. On restart, recover the exact request bytes, query Root by request ID, and idempotently append/verify the matching Continuity proof before acknowledging.

## Test coverage

The companion suite covers Root identity/epoch pinning, CAS, idempotent replay, request-ID payload conflict, restart recovery, Continuity restart/idempotency/gap/fork rejection, client exact-byte journal persistence and ordered acknowledgement.

## Limitations

The three adapters use local SQLite files. Separate files, WAL mode, FULL synchronous writes and append-only logical tables do not establish independent administrators, credentials, backup operators, recovery keys or physical failure domains. SQLite files and backups can still be jointly replaced or rolled back. No remote quorum, cross-host linearizability, WORM, mTLS, RBAC/ABAC, HSM/KMS, dual-control, independent backup or production service is implemented. The tests are local synthetic protocol checks only.

# Round117-TAI-11 — Durable Root / Continuity / Client Journal Reference Adapters

**Status:** LOCAL IMPLEMENTATION / ROUND117-TAI-12 CI PASSED (Run 46424610717) / NOT PRODUCTION VALIDATION  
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


## Recovery coordinator (Round117-TAI-12)

The recovery coordinator reads the complete ordered Root log and Continuity proof log before mutating state. It validates sequence/root-position continuity and the previous-record digest chain, and requires the Continuity log to be an exact prefix of Root. If Root is ahead, missing proofs are appended one by one and verified before the client journal can reach ACKNOWLEDGED. A PREPARED request absent from Root remains retryable; a request already ACKNOWLEDGED whose Root or Continuity evidence has disappeared is rejected. Forks, ahead-of-Root proofs, malformed chains and journal-position conflicts fail closed.

The coordinator cannot detect coordinated rollback of Root, Continuity and Client Journal to a mutually consistent old snapshot. This remains a single-host synthetic recovery model, NOT_PRODUCTION_VALIDATION.


## CI result — Round117-TAI-12

Run 46424610717 completed successfully on commit a8576e5c1d295784e40e4d87d71e67a8d4c6819a. The recovery suite passed 12/12; repository suite 1294 tests / 40 skipped; structure/data checks reported 0 errors and 5 warnings; strict validation reported 0 errors; CH12 numerical resource tests passed. This is local synthetic validation only.

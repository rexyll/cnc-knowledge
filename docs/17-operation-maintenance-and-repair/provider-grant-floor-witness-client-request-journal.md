# Round110 — Local Durable Client Request Journal

## Status

**Status: implementation in progress; local SQLite reference model only.** The journal persists exact client requests and event history across process restarts. It is separate from the Round109 volatile service and does not create an independent anti-rollback authority.

## Implementation

- Module: \`scripts/spare_parts_provider_grant_floor_witness_request_journal.py\`
- Tests: \`tests/test_spare_parts_provider_grant_floor_witness_request_journal.py\`
- Storage: SQLite with WAL mode and FULL synchronous setting for file-backed journals; explicit transactions use \`BEGIN IMMEDIATE\`.
- Canonical request: RFC 8785 JCS bytes for the same envelope used by the service request digest:
  \`{format, operation, witness_id, namespace_id, payload}\`.
- Digest: the exact Round109 request domain-separated SHA-256 digest, so the journal and service agree on request identity.
- Request rows and event rows are protected by SQLite UPDATE/DELETE triggers. The journal itself remains a local mutable file and can be replaced, rolled back, or copied by an actor with filesystem/database control.

## Request lifecycle

| State | Meaning |
|---|---|
| \`PENDING\` | Exact canonical request and request ID have been committed to the journal before transmission |
| \`OUTCOME_UNKNOWN\` | Client cannot establish whether the service committed |
| \`COMMITTED\` | Caller recorded the digest of a receipt it has already verified |
| \`REJECTED\` | Caller recorded a terminal service rejection |

Allowed lifecycle:
- PENDING → OUTCOME_UNKNOWN / COMMITTED / REJECTED
- OUTCOME_UNKNOWN → PENDING / COMMITTED / REJECTED
- OUTCOME_UNKNOWN → PENDING requires explicit \`service_proved_not_committed=True\`; this records a RETRY_AUTHORIZED event and does not change the original request bytes, digest, or request ID.
- COMMITTED and REJECTED are terminal.

The journal does not itself send requests or verify service signatures. The caller must persist first, send the exact canonical request, query GetRequest with the original request ID after uncertainty, verify a returned receipt against independently pinned trust, then record the verified receipt digest. Only a linearizable service proof of non-commit authorizes exact replay.

## Integrity checks

- Request bytes must remain valid canonical JCS and match their stored request digest.
- Request metadata columns must match the canonical request envelope.
- Every request has an initial PENDING event.
- Per-request event sequences are contiguous; each event binds the prior event digest and canonical details.
- Event types, states and transitions are checked; retry authorization must carry the exact service non-commit evidence marker.
- Committed events require a lowercase SHA-256 receipt digest.
- SQLite quick_check is executed during integrity verification.

These checks detect accidental corruption and unsophisticated file edits. They do not prevent an attacker with full filesystem control from replacing the database, dropping triggers, recomputing a chain, or restoring an old database snapshot.

## Explicit limitations

- No private keys, API tokens, client certificates, or service credentials are stored.
- No network calls or production service connections are implemented.
- The journal is not an independently protected anti-rollback store. Local SQLite triggers and hash chains are not a substitute for an external trust root, immutable backup, or independent failure domain.
- The current module provides storage/lifecycle primitives only; it is not yet wired into the Round109 adapter's request transmission path.
- Service-side durability, quorum, request-result retention and receipt verification remain separate responsibilities.

## Test coverage

Tests cover persist-before-send PENDING state, exact request digest compatibility with Round109, same-ID idempotency and different-payload rejection, restart recovery, OUTCOME_UNKNOWN, proof-gated exact retry, committed/rejected terminal states, immutable row triggers, request/event tampering detection, invalid namespace/operation/receipt digest, and concurrent duplicate preparation.


## CI verification

The first Round110 journal implementation passed [Knowledge Quality run 46261077178](https://github.com/rexyll/cnc-knowledge/actions/runs/46261077178): both required jobs succeeded; 919 unit tests ran with 40 environment skips. The module remains a storage/lifecycle primitive and is not yet wired into the Round109 adapter's transmission path.undefinedundefined
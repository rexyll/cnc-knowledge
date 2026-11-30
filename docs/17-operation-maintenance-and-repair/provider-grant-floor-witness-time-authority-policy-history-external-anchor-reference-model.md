# External Anchor Local Reference Model

**Round:** 116-TAI-10 implementation slice 1  
**Status:** LOCAL REFERENCE MODEL / NOT PRODUCTION VALIDATION  
**Scope:** Deterministic protocol logic only

## Implemented

- Domain-separated SHA-256 over deterministic canonical JSON bytes.
- Digest-addressed exact-byte archive with explicit read-back.
- Root namespace generation and service epoch checks, sequence progression, compare-and-swap head matching, durable-in-model request outcome lookup, and request-ID payload binding.
- Separate in-process Continuity Anchor proof chain; a Root commit without continuity acknowledgement returns `COMMIT_UNACKNOWLEDGED`, never a success tuple.
- Recovery lookup by the original request ID and digest, plus local-vs-Root rollback, unanchored advance, and same-sequence fork classification.
- Fail-closed archive tamper/missing-object checks.

## Tests

The companion unittest module exercises ten deterministic cases: archive/Root/Continuity ordering, exact idempotent replay, request-ID payload conflict, local rollback, unanchored local advance, same-sequence fork, continuity outage, unknown-outcome resolution, archive tampering and canonical JSON rejection.

Run:

```bash
python -m unittest tests.test_spare_parts_provider_grant_floor_witness_time_authority_policy_history_external_anchor_reference -v
```

## Explicit limitations

All three fakes live in one process and can be rolled back, modified or destroyed together. The Root is not quorum-linearizable; Continuity is not an independent administrator/backup/recovery domain; archive storage is not WORM; there is no network, mTLS, RBAC/ABAC, HSM/KMS, service authentication, dual-control workflow, provider integration or disaster-recovery implementation. The local model cannot validate split-brain, cross-host CAS, real quorum loss, administrator separation or production durability.

Therefore TAIEA-001..020 remain `PROPOSED_NOT_APPROVED / NOT_RUN`. These tests are protocol unit tests only and must not be relabelled as production acceptance evidence.

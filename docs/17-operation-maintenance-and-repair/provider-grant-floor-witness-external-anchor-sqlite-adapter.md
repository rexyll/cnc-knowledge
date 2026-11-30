# SQLite External Witness Anchor Adapter — Round106

## 1. Purpose and status

This document records the Round106 single-host persistence adapter for the Round105 External Witness Anchor reference model. The adapter persists anchor checkpoints, pending transition envelopes and transition-ID history in a dedicated SQLite database. It is a protocol/persistence reference implementation, not a production anti-rollback authority.

## 2. Storage model

- `anchor_checkpoints` stores the complete checkpoint record as canonicalized JSON fields. On every load, the adapter recomputes the domain-separated checkpoint digest and rejects mismatches.
- `anchor_pending` stores one pending transition per `(witness_id, namespace_id)`, including the original signed attestation envelope. On reopen, the envelope is re-verified against the caller-supplied Trust Registry before the pending state is reconstructed.
- `anchor_transition_history` permanently binds each transition ID to its attestation digest, preventing reuse after restart.
- SQLite uses WAL, `synchronous=FULL`, foreign-key enforcement, a busy timeout and `BEGIN IMMEDIATE` for each mutating operation. Each operation reloads the durable state while holding the write transaction, applies the existing Round105 state machine, writes the resulting state and commits.
- No signing private key is stored in this database. Trust Registry lifecycle remains an injected dependency and is not made durable by this adapter.

## 3. Recovery and failure semantics

After process restart, a newly constructed adapter reloads checkpoint, pending envelope and transition history. A pending transition can be resumed with the same transition ID and exact signed envelope. A commit whose response was lost can be read back by replaying the same commit request; the Round105 state machine enforces exact digest matching.

Each adapter operation is one SQLite transaction. This does not create an atomic transaction with the SQLite Witness database, Etcd, a Trust Registry, backup storage or any other system. Cross-store ordering remains Prepare → Witness transaction → Anchor Commit, with unknown outcomes reconciled by exact readback and fail-closed behavior.

## 4. Backup, rollback and corruption boundaries

- A checkpoint payload whose digest no longer matches is rejected on load.
- A pending envelope is re-verified on load and its digest must match the stored pending digest.
- A restored old Anchor database cannot prove that it is current using only data inside that same restored database. Detecting Anchor rollback requires a separately protected monotonic checkpoint, immutable remote backup/version evidence or an independent authority outside this SQLite failure domain.
- Rolling back the Witness database while retaining the newer Anchor database remains detectable through `assert_witness_matches` when the caller supplies the observed Witness revision/head/root/attestation/pending tuple.
- Two SQLite files on one host, even when stored at different paths, do not establish independent physical, administrative or backup failure domains.

## 5. Explicit limitations

- The adapter is single-host SQLite persistence, not a multi-host linearizable service.
- The injected `InMemoryExternalTrustRegistry` remains volatile; a restart requires the caller to reconstruct an equivalent trusted registry state. Durable Trust Registry, authenticated approver identities, mTLS/RBAC, KMS/HSM and key lifecycle service are out of scope.
- No independent anti-rollback root for the Anchor database itself is implemented.
- WAL recovery behavior is delegated to SQLite and must still be exercised in platform-specific crash testing; the current unit tests validate close/reopen behavior, not power-loss certification.
- This work does not connect the adapter to the production SQLite Witness, Etcd transactions or Production Unified. It does not authorize migration, restore, activation or cutover.

## 6. Verification plan

The dedicated tests cover checkpoint reopen, pending transition reopen and resume, exact commit replay after restart, and tampered checkpoint payload rejection. Additional production qualification must cover process-kill fault injection at each transaction boundary, WAL checkpoint/backup restore, filesystem/device failure, concurrent processes, disk-full/I/O errors, Anchor backup rollback against an independent monotonic witness, and the cross-store unknown-outcome matrix.

Production Unified schema-v2 remains the only production authority. Grant-aware Restore/Cutover remains unimplemented; generic Restore involving Grant history remains fail-closed.


## 7. Round106 test results

The six dedicated tests pass: checkpoint reopen; pending transition reopen and resume; exact commit replay after restart; checkpoint payload tamper rejection; SQLite online backup/restore with a pending transition; and concurrent Prepare replay through two adapter instances. The repository Knowledge Quality run passed both required jobs: 856 unit tests executed with 40 environment skips; CH12 numerical resource tests 143 passed; knowledge lint 0 errors / 5 warnings; structure/data checks 0 errors; CH17 offline simulation 30 scenarios, failed=0, external_connections=NO, writes=NO.

These results establish only the tested single-host SQLite reference behavior. They do not certify power-loss durability, abrupt process termination at every transaction boundary, cross-host linearizability, or anti-rollback of the Anchor database itself.

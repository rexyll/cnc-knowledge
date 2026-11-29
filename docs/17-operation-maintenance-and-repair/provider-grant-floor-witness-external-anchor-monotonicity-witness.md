# External Anchor Monotonicity Witness — Round107

## 1. Purpose

Round106 persists the External Witness Anchor in SQLite, but an Anchor database restored wholesale to an older valid snapshot cannot detect its own rollback. Round107 introduces an injected Monotonicity Witness contract outside the Anchor database's rollback domain. The witness stores a strictly increasing record sequence and a digest of the complete externally observed Anchor state.

## 2. Protected state

Each monotonicity record binds:

- Witness ID and namespace ID;
- monotonicity sequence and prior record digest;
- Anchor checkpoint digest;
- pending transition ID and attestation digest (including the expected checkpoint digest through the state digest);
- a domain-separated SHA-256 digest of the record.

The state digest deliberately includes pending state. A rollback to a snapshot taken before `prepare` must be detected even though Round105's checkpoint revision itself did not advance during `prepare`.

## 3. Update protocol

1. Bootstrap the Anchor, then initialize the independent witness from the exact checkpoint and pending-state snapshot. If witness initialization fails, the namespace is not considered safely initialized.
2. Before every guarded read or mutation, load the Anchor checkpoint and pending transition and compare the complete state digest with the external witness record. Missing witness state or any mismatch is fail-closed.
3. Execute one Anchor operation. If its checkpoint/pending state changed, CAS-advance the external witness using the previously read sequence and record digest.
4. Return success only after the external witness confirms the advance. Exact replay with no state change does not advance the sequence.
5. If the Anchor transaction commits but the witness CAS fails or its response is lost, the outcome is unknown. Subsequent guarded access detects the mismatch and fails closed; it does not silently repair or infer which side is authoritative. Recovery requires an explicit operator-controlled reconciliation procedure backed by independently verifiable evidence.

## 4. Failure and rollback behavior

- Restoring an old Anchor snapshot while the external witness retains its newer record changes the observed checkpoint or pending-state digest and is rejected.
- Restoring a snapshot taken before `prepare` is detected because pending transition identity/digest is included in the protected state.
- Missing external witness record fails closed.
- If the Anchor commits but external witness advancement is unavailable, the wrapper returns the witness error; subsequent access fails closed because the Anchor and witness disagree.
- The witness itself must provide durable, linearizable, monotonic CAS semantics and must be protected against rollback, deletion, cloning and unauthorized writes. If the witness is rolled back together with the Anchor, the protection is defeated.

## 5. Trust and deployment boundary

`InMemoryMonotonicityWitness` is a volatile deterministic test fake only. It proves wrapper protocol behavior under a non-rollback test authority; it is not a production monotonicity service. A production implementation must be supplied by an independently protected service or hardware-backed authority with authenticated identities, durable monotonic CAS, access control, audit, backup/restore controls and independently protected recovery. A second SQLite file on the same host is not sufficient evidence of an independent failure domain.

The current wrapper and tests do not establish production availability, cross-region linearizability, protection against compromise of the external witness, or automated reconciliation of unknown outcomes. No Anchor DB / Witness DB / Etcd cross-store atomic transaction is introduced.

## 6. Verification

Dedicated tests cover an old Anchor snapshot restored after a completed transition, a snapshot restored to before `prepare`, missing external witness state, and a simulated external CAS outage after the Anchor operation has committed. The expected result in all mismatch/unknown-outcome cases is fail-closed.

Production Unified schema-v2 remains the only production authority. The Round107 adapter is a protocol reference only; it is not wired into production migration, Restore, activation or Cutover.


## 7. Round107 test results

The guarded-anchor tests pass for: restoring an old Anchor snapshot after commit; restoring a snapshot from before `prepare` (where the checkpoint itself is unchanged but pending state is lost); missing external witness state; and an Anchor mutation that commits while external witness CAS is unavailable. All mismatch/unknown-outcome cases fail closed. Final Knowledge Quality CI [Run 46254273077](https://github.com/rexyll/cnc-knowledge/actions/runs/46254273077) passed both required jobs: 872 unit tests executed with 40 environment skips; knowledge lint 0 errors / 5 warnings; structure/data checks 0 errors; CH17 offline simulation 30 scenarios, failed=0, external_connections=NO, writes=NO. CH12 numerical resource job completed successfully.

The in-memory witness is only a volatile test fake. Production rollback protection still requires a separately protected durable linearizable monotonic CAS service. This round does not deliver or certify such a service.

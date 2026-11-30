# Time Authority Policy History External Monotonic Anchor Contract

**Round:** 116-TAI-10  
**Status:** DESIGN BASELINE / PROPOSED / NOT APPROVED / NOT DEPLOYED  
**Date:** 2026-11-30  
**Baseline:** main @ ad8c7498718dfb5bcb3982090f593c7636e33799  
**Related:** Round108 monotonicity service protocol; Round111 production architecture; Round113 Witness Protocol; Round114 signed receipt; Round115 SQLite persistence.

## 1. Purpose and decision boundary

Round115 makes the policy-history Witness durable across process restarts, but SQLite and its backups can be restored together to an older valid state. Round114 receipts do not close this gap: a service retaining its signing key after restoring old state can sign a fresh nonce around stale history.

This contract defines an independent monotonicity boundary for the Time Authority Policy History Witness namespace. It is a protocol design, not a remote service implementation, vendor selection, infrastructure deployment or production authorization. Production Unified schema-v2 remains the sole production business authority. The external anchor is a security control over policy-history continuity, not a policy signer, TSA, grant authority, Restore authority or business database.

## 2. Security objective and threat model

Detect stale, forked, cloned or partially restored local Witness state even when the SQLite file, local backups, service process and service signing key share one compromised failure domain.

Threats include: restoring an older valid SQLite database and request journal; replaying a valid old Anchor checkpoint or receipt; cloning a Witness identity and advancing divergent hosts; rolling back service epoch/key-selection metadata; losing an Advance response and resolving it against the wrong generation; Root or continuity unavailability; namespace reset, sequence reset, generation reuse and request-ID reuse.

The design does not claim protection if both the independent Root and its separately governed continuity evidence are simultaneously compromised or rolled back. Hashes cannot reconstruct missing business payloads. This is not TSA UTC-accuracy evidence or PKI certification.

## 3. Trust and failure domains

1. **Policy/Witness domain:** PolicyHistoryAuthority checkpoints, SQLite Witness and local service process.
2. **Receipt-signing domain:** service Ed25519 key controls, separate from PolicyHistoryAuthority signing key.
3. **External Monotonicity Root domain:** quorum-linearizable per-namespace commit order, service/cluster epoch and terminal request outcomes.
4. **Root Continuity Anchor domain:** separately governed append-only evidence of every Root position that may have been acknowledged; separate administrators, backups, credentials and recovery keys from Root.
5. **Immutable payload/audit archive domain:** exact canonical envelope bytes, receipts and audit material retained by digest; archive alone is not commit authority.
6. **Client/offline recovery domain:** durable client request journal, externally provisioned trust pins, independent exports and dual-control recovery approvals.

Different tables, containers, disks, VMs or cloud projects under shared organization-wide administrators do not automatically establish independent rollback domains. Deployment review must identify distinct administrators, credentials, backup operators, recovery keys and failure assumptions for Root and Continuity Anchor.

## 4. Namespace and committed record

Namespace identity is immutable and includes protocol ID, witness ID, namespace ID, Root-allocated namespace generation, service ID/epoch/cluster ID, PolicyHistoryAuthority key ID and first policy revision.

A committed envelope binds the complete canonical policy-history Witness record, checkpoint digest, previous/new record digest, request ID/digest, namespace generation, sequence, Root commit position and immutable archive object digest. A digest pointer without retained exact bytes is insufficient for recovery.

The Root authoritative head is the tuple (namespace_generation, sequence, record_digest, envelope_digest, root_position). Bootstrap is explicit and one-time. Sequence thereafter increases exactly by one. Generation changes require a separate dual-control recovery workflow and a new immutable generation ID; generation reuse is forbidden.

## 5. Minimal API contract

| Operation | Required semantics |
|---|---|
| GetHead | Linearizable read of generation, sequence, record/envelope digest, Root position, active epoch and trust revision |
| Initialize | Explicit expected-absent bootstrap; assigned namespace and dual approval; no implicit reset |
| AdvanceCAS | Compare generation, expected sequence, expected record digest and expected Root epoch; atomically commit successor and terminal request outcome |
| GetRequest | Linearizable durable outcome lookup in original service/cluster/namespace generation |
| GetAuditRange | Integrity-verifiable committed envelope and receipt export |
| GetTrustStatus | Root/Continuity trust revision, active epoch, key metadata and continuity coverage |

No generic overwrite, DELETE, sequence reset, force restore, caller-selected generation or arbitrary administrative mutation endpoint is permitted. Security decisions require linearizable reads; follower/cache reads are diagnostic only.

## 6. Commit and acknowledgement protocol

1. Client validates the signed policy checkpoint and creates one canonical request with a cryptographically random request ID.
2. Client durably journals exact request bytes, digest, operation and original service/cluster/namespace generation before transmission.
3. Exact immutable envelope bytes are archived and read back by digest before Root commit. Unreferenced archive objects are not commits.
4. Root executes one quorum-linearizable transaction: authorize caller and active epoch; compare generation, sequence and previous digest; enforce request-ID uniqueness; append immutable successor; persist terminal request outcome; advance Root position.
5. Root Continuity Anchor durably records the Root position and commit digest in its independently protected append-only domain.
6. Service acknowledges success only after verifying the matching Root commit and Continuity evidence, then signs a receipt binding both positions, generation, request digest and new head.
7. Client verifies the receipt against externally pinned trust, checks exact request and previous/new head tuple, and retains receipt and continuity proof.

A Root commit without required Continuity evidence is COMMIT_UNACKNOWLEDGED, not success. Resolve it with GetRequest against the original generation plus continuity evidence. Never mint a new request ID to escape an unknown outcome.

## 7. Rollback, fork and recovery rules

- Local SQLite head below Root: LOCAL_ROLLBACK_DETECTED; quarantine and rebuild only from verified Root envelopes and archive payloads.
- Local head above Root: UNANCHORED_LOCAL_ADVANCE; never promote it.
- Same sequence with different digest: FORK_DETECTED; quarantine and preserve both evidence sets.
- Root position absent from Continuity Anchor or continuity suffix gap: CONTINUITY_PROOF_INCOMPLETE; no acknowledgement or restore admission.
- Root unavailable or no linearizable proof: ANCHOR_UNAVAILABLE; fail closed, no local fallback.
- Namespace generation/service epoch below independently pinned minimum: EPOCH_ROLLBACK; quarantine.
- Root and Continuity conflict: TRUST_DOMAIN_CONFLICT; stop writes and require independent adjudication.

Recovery requires dual approval, immutable incident/change ticket, verified contiguous Root/Continuity history, exact archive read-back and signed recovery record. A backup is never a monotonicity root. Root snapshots cannot self-admit after restore; compare with independently protected continuity evidence and replay the complete verified suffix. Missing or contradictory evidence means quarantine.

## 8. Idempotency, keys and authorization

Same request ID plus same canonical digest returns the original terminal outcome. Same ID with a different digest returns IDEMPOTENCY_KEY_REUSE without mutation. Request tombstones or equivalent non-reuse proof survive compaction and exceed the maximum outage/recovery horizon.

Future deployment requires independently governed mTLS identities and deny-by-default RBAC/ABAC. Bootstrap, epoch/key rotation, generation changes, archive retention changes and disaster recovery require two distinct approvers; requester cannot self-approve. Service signing keys require KMS/HSM or evaluated non-exportable equivalent. Service receipts alone do not prove Root commit truth.

Trust pins, minimum Root position and minimum service epoch must be provisioned outside the local Witness, its database, signing-key domain and ordinary backups. Never learn a trust root solely from the response being verified.

## 9. Availability and consistency

Quorum loss, continuity-anchor loss, archive read-back failure, authorization uncertainty, epoch ambiguity or missing proof returns explicit unavailable/unknown. No stale read, local fallback, cached receipt or guessed sequence is allowed for security decisions. Availability is subordinate to monotonic safety.

The selected backend must prove transaction scope, linearizable reads, CAS, durable idempotency, failover, backup admission and outage semantics. A vendor label such as strongly consistent is insufficient evidence.

## 10. Production acceptance gates

- independent Root and Continuity Anchor failure-domain evidence, including administrator and recovery-credential separation;
- API conformance and linearizability evidence for exact namespace transaction scope;
- immutable archive retention, digest read-back and tested recovery;
- mTLS identity validation, least-privilege RBAC/ABAC, dual control and key lifecycle;
- Root/continuity rollback, split-brain, lost response, partial commit and archive-loss fault injection;
- independently pinned Root/Continuity trust roots and minimum epoch/high-water;
- disaster-recovery rehearsal proving stale-backup quarantine and verified suffix replay;
- security review, operational runbooks, monitoring, audit export and formal production approval.

No gate is approved or executed by this document. Local fake tests cannot prove remote consensus, WORM retention, administrator separation, HSM protection or production anti-rollback.

## 11. Deliverables and status

This contract is a design baseline only. The companion TAIEA-001..020 matrix contains 20 threat/acceptance scenarios, all PROPOSED_NOT_APPROVED / NOT_RUN. A future implementation round may build a protocol verifier and deterministic local model after review; it must remain non-production and must not be wired into Production Unified schema-v2.

**Conclusion:** Round116 defines the independent Root plus Root Continuity Anchor contract needed to detect local Witness rollback. It does not deliver or validate that independent service.

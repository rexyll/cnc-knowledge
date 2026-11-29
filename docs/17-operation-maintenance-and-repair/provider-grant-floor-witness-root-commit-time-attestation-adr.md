# ADR-111-002 — Root Commit Trusted Time Attestation

**Status:** PROPOSED / NOT APPROVED  
**Date:** 2026-11-29  
**Scope:** Round111 strict Root commit protocol and Root Continuity Anchor  
**Related risks:** R111-03, R111-09, R111-10, R111-11  
**Assets:** ASSET-000100, ASSET-000101

## 1. Context and problem

The local Root reference model has a globally ordered Root log (`root_position`, `previous_root_digest`, `commit_digest`) and a separate Root Continuity Anchor chain. Neither the Root database nor its Anchor fake currently carries a trusted commit-time proof. A workstation timestamp, SQLite/file modification time, CI timestamp or ordinary application log time is not an independently verifiable statement about when a specific Root commit existed.

The design needs to support auditable time intervals for committed Root records without allowing wall-clock time to replace the Root's monotonic commit order.

## 2. Decision

**Propose a two-token RFC 3161 evidence bracket for the strict time-attested profile. Do not select a TSA vendor or enable the profile in production.**

Root ordering remains exclusively determined by the Root append log and the independent Continuity Anchor. Time tokens supply an additional, separately verified proof-of-existence/time interval. They cannot allocate a Root position, authorize a retry, or make an unanchored Root commit successful.

The two phases avoid a circular hash dependency:

1. An intent token is issued before Root CommitCAS and binds the exact immutable request/envelope inputs.
2. A commit token is issued after Root CommitCAS and binds the final immutable Root commit proof.

The Root commit core includes the digest of the intent evidence. The post-commit token is stored as an immutable sidecar; the combined evidence-bundle digest is included in the Continuity Anchor entry. The already-computed Root commit digest is never rewritten to insert a token that could only exist after that digest was created.

## 3. Canonical evidence contract

### 3.1 Pre-commit intent imprint

Create a domain-separated SHA-256 imprint over canonical RFC 8785 JSON containing:

- protocol and imprint version;
- service ID, service epoch and cluster ID;
- Root request ID and exact Root request digest;
- immutable envelope digest and content-addressed archive version;
- expected namespace sequence and record digest;
- key ID, trust revision and policy revision.

Do not include customer secrets, credentials or raw business payload in the timestamp request. The timestamped object is a digest of the immutable intent.

The Time Authority returns a signed RFC 3161 token with a unique request nonce. Root verifies exact imprint, nonce, TSA signer identity, certificate chain, timestamping EKU, token signature, TSA policy and the required accuracy bound. The exact DER token bytes are stored in an immutable evidence archive. Root binds the resulting evidence digest into the request/envelope binding and the Root commit core.

### 3.2 Post-commit Root proof imprint

Only after Root CommitCAS has durably assigned the global Root position and commit digest, create a second domain-separated imprint over canonical JSON containing:

- service ID, service epoch and cluster ID;
- Root position and commit ID;
- Root predecessor digest and exact commit digest;
- pre-commit intent-evidence digest.

The second token proves that this exact Root commit record existed no later than the TSA token's upper time bound. It is archived as immutable DER evidence. Its digest is combined with the intent-token digest, TSA policy identifiers and verification profile into a canonical time-evidence bundle digest.

The Continuity Anchor append must bind this bundle digest in its own append-only entry digest, alongside the exact Root position, commit ID, commit digest and Root predecessor digest. The Anchor must verify both tokens and the bundle digest against its pinned time-trust policy, and either retain the exact proof bytes or retain a deletion-resistant reference to an independently administered evidence archive.

### 3.3 Time request idempotency and recovery

RFC 3161 defines a nonce field for request/response correlation and a TSA-assigned unique token serial number. It does not define this project's application-level durable request journal or a GetTimestampRequest API keyed by a stable Root request ID. Optional transport polling is not a substitute for a durable exact-result lookup after arbitrary client or service restart.

The Time Authority contract therefore requires:

- a stable, globally scoped time-request ID, separate for intent and post-commit phases;
- exact canonical request digest and nonce persisted before transmission;
- a durable request ledger whose GetTimestampRequest returns the original exact token bytes and terminal result;
- one immutable response per request ID; reusing the ID with a different imprint, generation or nonce is rejected;
- token serial uniqueness that survives Time Authority crash and restore;
- an independently protected Time Authority epoch/high-water and backup/restore admission process.

After an unknown response, query the same request ID. Do not generate a new nonce, use a replacement timestamp request ID, or treat a later fresh token as the original token. The timestamp service must not claim idempotency unless its own token-generation and response-ledger crash window is proven.

## 4. Proof interval and operational age

Let the verified intent token contain UTC `genTime = g_i` and maximum accepted accuracy `a_i`; let the verified post-commit token contain `genTime = g_c` and accuracy `a_c`.

Because the Root is required to commit only after validating the intent token, and the post-commit token is requested only after Root CommitCAS is durable, the Root commit time is bounded by:

`commit_lower = g_i - a_i`

`commit_upper = g_c + a_c`

Thus `commit_time ∈ [commit_lower, commit_upper]`. This is an evidence interval, not an exact timestamp or a claim that the Root database clock is correct.

A monitor may calculate age only when it also has a valid current-time interval `[now_lower, now_upper]` with an independently measured uncertainty bound:

`age_lower = max(0, now_lower - commit_upper)`

`age_upper = max(0, now_upper - commit_lower)`

Classification against an approved threshold is three-valued:
- `DEFINITELY_OVERDUE` when `age_lower` exceeds the threshold;
- `DEFINITELY_WITHIN` when `age_upper` does not exceed it;
- `INDETERMINATE` when the interval overlaps the threshold or the current-time bound is unavailable.

No point estimate may replace this interval for an alert or SLA decision. If an RFC 3161 Accuracy field is absent, the verifier must have an explicit maximum error bound in the accepted, versioned TSA policy; without either bound, time-age calculation is unavailable. The two timestamp sources must be traceable to the same UTC time scale under their approved policies.

## 5. Strict-profile state machine and acknowledgement

The proposed state progression is:

`PREPARED → INTENT_TIME_PENDING → INTENT_TIME_VERIFIED → ENVELOPE_BOUND → ROOT_COMMITTED_PENDING_TIME_PROOF → ROOT_COMMITTED_PENDING_CONTINUITY → COMMITTED`

- No Root CommitCAS before a valid intent token has been durably bound.
- A committed Root record without its post-commit token remains `ROOT_COMMITTED_PENDING_TIME_PROOF`; it is not reported as COMMITTED and must not be committed again.
- A valid post-commit token and immutable bundle must be verified and made retrievable before Anchor append.
- The Anchor entry binds the time-bundle digest; Root and Anchor exact read-back is still required before acknowledgement.
- Only after the time evidence and Continuity evidence match can the client record COMMITTED.
- A time-authority outage or invalid proof pauses the strict profile. It never authorizes a new Root request, a replacement request ID, a skipped Anchor position or an unanchored acknowledgement.

This state machine is proposed. Existing local Root/Anchor code has not yet implemented it.

## 6. Trust and verification requirements

The selected Time Authority must be independently administered from Root and its normal backup domain. Its policy must identify the trustworthy UTC source, traceability, maximum error, leap-second handling, holdover behavior, timestamp serial durability, key ceremony, HSM protection, certificate lifecycle, revocation publication, retention and incident response.

Verifier requirements include:
- exact DER decode and accepted RFC 3161 token profile;
- allowed collision-resistant message-imprint algorithm and exact imprint match;
- exact echoed nonce and stable application request ID;
- unique TSA serial and no observed serial rollback;
- signature verification to a pinned TSA trust chain;
- a certificate restricted to timestamping purpose and correct TSA signer-certificate identifier;
- accepted timestamping EKU and a supported certificate-identifier profile (RFC 5816 updates RFC 3161 to allow ESSCertIDv2 with a hash other than SHA-1);
- TSA policy match and mandatory accuracy bound;
- token archival plus historical certificate and revocation evidence sufficient for later validation.

A normal certificate expiry or revocation must be evaluated under the applicable TSA policy and revocation reason. A suspected TSA signing-key compromise invalidates the trust assumptions for affected tokens and requires an incident decision; it must not be silently handled as routine key rotation.

NTS (RFC 8915) may be part of a monitored host clock-discipline design, but authenticated NTP packet exchange is not a durable signed token over a particular Root commit. It cannot replace either RFC 3161 proof.

## 7. Failure and recovery semantics

| Failure | Required behavior |
|---|---|
| Intent timestamp response lost | GetTimestampRequest using original ID/nonce; do not call with a new nonce |
| Intent TSA unavailable | Keep request before Root CommitCAS; do not create the Root commit |
| Intent imprint/nonce/policy/signature invalid | Quarantine request and preserve exact bytes; no Root CommitCAS |
| Root CommitCAS succeeds, post token unavailable | Keep ROOT_COMMITTED_PENDING_TIME_PROOF; no Anchor append and no COMMITTED acknowledgement |
| Post timestamp response lost | GetTimestampRequest with the original commit-time request ID; never repeat Root CommitCAS |
| TSA serial rollback, duplicate or request-ID reuse | Stop timestamp-dependent writes; treat Time Authority as compromised or rolled back |
| Token has no acceptable accuracy bound | Preserve token but mark time interval unavailable; strict time-attested profile does not advance |
| TSA cert revoked/compromised or trust policy changes | Revalidate under historical policy and revocation evidence; quarantine uncertain tokens |
| Evidence archive lost or token digest differs | Stop; no substitute token or reconstructed timestamp is accepted |
| Anchor append response lost | Replay the exact same Root proof and time-bundle digest; confirm exact entry by read-back |
| Current monitoring clock uncertainty unavailable | Keep commit proof valid, but age metric is UNKNOWN/INDETERMINATE |
| Root/Anchor bundle digest mismatch | Fail closed; preserve both chains and evidence archives |

The complete proposed fault cases are recorded in ASSET-000101. They are design scenarios only and remain NOT_RUN.

## 8. Decision boundaries and unresolved items

- RFC 3161 is the candidate signed-token format, not a selected vendor, service, legal trust provider or accuracy guarantee.
- A single TSA can attest its own statement; it cannot independently prove its clock truthful merely because the token signature is valid. Independent administration, traceable clock source and verifiable policy are required.
- Whether to require one approved TSA or multiple independent TSAs remains unresolved. No quorum threshold, accuracy limit, maximum interval width, latency budget or outage policy is chosen.
- The Time Authority's request ledger, serial/high-water recovery, immutable token retention and Root/Anchor integration need their own crash-window POC.
- This ADR does not implement timestamp-token parsing, cryptographic verification, a Time Authority, an evidence archive, Anchor schema changes or age alerts.

R111-11 remains BLOCKING for the strict time-attested profile and all age-based SLO claims. R111-03, R111-09 and R111-10 remain BLOCKING. ASSET-000093/000094/000095 remain PROPOSED_NOT_APPROVED / NOT_RUN.

## 9. Standards and official references

1. IETF [RFC 3161 — Internet X.509 Public Key Infrastructure Time-Stamp Protocol (TSP)](https://www.rfc-editor.org/rfc/rfc3161). Relevant clauses: TSA trustworthy time source and unique token serial (Section 2.1); request/response, imprint, nonce, signature and policy checks (Sections 2.2–2.4); UTC genTime and Accuracy interval semantics (Section 2.4.2); TSA key and operational trust considerations (Sections 2.3 and 4).
2. IETF [RFC 5816 — ESSCertIDv2 Update for RFC 3161](https://www.rfc-editor.org/rfc/rfc5816). Allows a hash other than SHA-1 for the TSA signer-certificate identifier.
3. IETF [RFC 8915 — Network Time Security for the Network Time Protocol](https://www.rfc-editor.org/rfc/rfc8915). Authenticates NTP client-server synchronization; it is not a commit-specific archival timestamp token.

## 10. Status

PROPOSED / NOT APPROVED. No TSA vendor, independent time service, trust policy or accuracy bound is selected. No live timestamp service or external network was contacted. No cloud resources, PKI, HSM/KMS, production data, migration, Restore, activation or Cutover were used.

### 10.1 Repository documentation validation

The ADR, task-plan and resource-index changes in main commit `d868ee655c02c31de97e205ef97037b87f35a42e` passed both required jobs in [Knowledge Quality run 46277392974](https://github.com/rexyll/cnc-knowledge/actions/runs/46277392974): 976 repository tests passed (40 environment-gated skips), CH12 numerical-resource tests 143 passed, strict knowledge validation 0 errors (204 Markdown files / 665 internal links), and CH17 offline simulation 30 scenarios / 0 failures with `business_test_status=NOT_RUN`, no external connections and no writes. This validates repository integrity and the documentation change only. It does not approve the proposed Time Authority, TSA profile, accuracy bounds, failure matrix or production protocol.


## 11. Provider-neutral Time Authority contract clarification (ADR-111-003)

The detailed API and recovery contract is maintained in [Time Authority interface and durable recovery model](./provider-grant-floor-witness-time-authority-interface-contract.md). The following points refine, rather than replace, this ADR:

1. **RFC 3161 nonce is correlation, not an idempotency key.** A request nonce must be echoed when supplied, but RFC 3161 does not require a second submission carrying the same nonce to return the same serial, genTime or DER token. A local TA journal therefore cannot prove recovery of a remote token lost before durable archival.
2. **A poll handle is not automatically a durable operation ID.** The optional RFC 3161 TCP polling flow does not satisfy this contract when the handle is only available in the response that may itself be lost. The provider must support lookup by a client-preselected stable ID, or an equivalent recoverable operation reference.
3. **Provider capability is a strict-profile gate.** C1 (native upstream idempotency) and C2 (durable lookup by client-preselected ID) are candidates for strict automated recovery. C3 (ordinary RFC 3161 request/response without durable lookup) must remain OUTCOME_UNKNOWN after an ambiguous submission and cannot automatically resend.
4. **Serial semantics must not be overstated.** RFC 3161 requires a unique serial for each token from a given TSA and requires that uniqueness to survive service interruption/crash. It does not require the serial integer to increase monotonically. Numeric serial high-water/rollback detection is an additional TSA-specific policy/control, not an RFC guarantee.
5. **Accuracy may be supplied outside the token.** RFC 3161 defines Accuracy as optional and says that, when absent, accuracy may be available through other means such as the TSA policy. The verifier must resolve a bounded value from the pinned policy or mark the time interval unavailable; it must not silently assume zero uncertainty.

ADR-111-003 remains PROPOSED / NOT APPROVED. The capability matrix ASSET-000102 is also PROPOSED_NOT_APPROVED / NOT_RUN. No live TSA, provider adapter, token verifier or Root/Anchor change is implemented by this design update.

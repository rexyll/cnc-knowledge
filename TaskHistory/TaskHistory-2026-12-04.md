# CNC Knowledge Base — Task History (2026-12-04)

## CH17 — D3D-B3 archive external floor: catch-up recovery and minimum-floor comparison

- **CI baseline:** D3D-B2 catch-up commit `48df87d` passed Knowledge Quality Run `47153191786`; both Knowledge structure/data quality and CH12 numerical resource tests succeeded.
- **Catch-up recovery tests:** commit `e3c312c2a7869bda25a4e962a14b5b84e710dcbf` adds restart-from-intermediate-floor coverage, wrong head/record nonce rejection, and rejection when the signed Root head is behind the caller's starting floor. Run `47154372798` completed successfully; both required jobs succeeded.
- **Minimum-floor comparator:** commit `4a61f7d06bc91523b4aec681d533b5590fa7ccde` adds `compare_archive_external_floor_to_minimum`. It distinguishes exact equality, rollback, same-sequence fork, and an observed floor above the minimum that still requires sequential chain verification.
- **Comparator tests:** commit `c596df5c1a280baa4b11243174f3ead1e79149da` adds four tests for equality, rollback, same-sequence fork and above-minimum semantics.
- **Documentation:** synchronized the integration design document under `docs/17-operation-maintenance-and-repair/` and its `resouces/` counterpart. The design explicitly states that minimum floor provenance is the caller's independent trust-domain responsibility and that a higher sequence alone is not continuity proof.
- **Latest CI:** Run `47155070001` for the comparator code commit was cancelled while the branch advanced; the latest documentation/resource commit `fea1a361d61fa3fafd910c32f0db5d246b00e34e` triggered Run `47155294126` (queued at recording time). Do not mark the new comparator/test increment CI-accepted until that run completes successfully.
- **Security limits:** the catch-up verifier is validation-only and does not persist/CAS. The minimum comparator cannot attest to the provenance of the supplied minimum; caller provisioning must place it in an independent trust domain. SQLite remains `rollback_resistant=false`, `cross_node_supported=false`; no production anti-rollback authority, cross-node linearizability, HSM/KMS, WORM, or independently administered failure domain is claimed.

## B3-C3 — minimum-bound observed-floor verification entrypoint

- **Implementation:** commit `eddbdb9812ed9fd1035e237471d03683988b1084` adds `verify_archive_floor_minimum_and_catch_up(...)`. It compares the locally observed floor with the caller-supplied out-of-band minimum, verifies every typed Root record from the minimum to the signed head, and requires any observed intermediate floor to match the exact six-field floor reconstructed from its corresponding verified record.
- **Tests:** commit `64946330500fc7dba655dd8d7f2d9610250c0309` adds positive intermediate-floor binding and negative same-sequence/altered-manifest rejection tests.
- **Documentation:** design doc and `resouces/` copy updated in commits `70d5e26c` and `689d834b`.
- **Latest CI:** Run `47156936622` for test commit `64946330` was pending when checked; do not mark this increment accepted until the final branch-head workflow succeeds.
- **Limits:** this remains validation-only. It does not read or mutate SQLite, persist state, or perform CAS. The caller must independently protect/provision the minimum floor; no anti-rollback or cross-node production claim is made.

## B3-C3 — signed local floor read integration and CAS boundary

- **Integration entrypoint:** commit 3bdb31b1 adds verify_signed_local_floor_and_minimum_catch_up(...). It verifies the SQLite Authority's signed GET_FLOOR receipt, request/mutation-receipt bindings, and six-field observed floor before delegating to the minimum-bound Root typed chain verifier.
- **Regression fix:** commit 84437610 fixes GET_FLOOR receipt construction to include the original normalized request in the signed receipt. The first integration CI run 47159649356 exposed the omission (1 error in 2049 tests); the corrected run 47160654259 completed successfully, with both required jobs successful.
- **Tests:** commit 86c2bc6f adds valid-read integration and tampered-read-receipt rejection coverage. Commit f57eb72f adds a concurrent advance-CAS race: two requests using the same expected floor produce exactly one COMMITTED and one CONFLICT, with record/journal/head counts and sequence remaining consistent.
- **CAS semantics:** SQLite BEGIN IMMEDIATE re-reads current floor inside the transaction and checks exact expected_floor before atomically appending record/request/journal and updating head. This is a single-database/single-host reference guarantee only; it does not imply multi-node linearizability or rollback resistance.
- **Verification boundary:** the new composition remains validation-only. It does not persist the caught-up floor, create a Root mutation, or execute CAS. The caller must independently provision the minimum floor and submit a correctly bound CAS request.
- **Capability limits:** rollback_resistant=false, cross_node_supported=false; no production anti-rollback root or production cross-node authority is claimed.
- **Latest test commit:** f57eb72f is followed by documentation/resource/history synchronization; wait for the final branch-head Knowledge Quality workflow before marking this increment accepted.

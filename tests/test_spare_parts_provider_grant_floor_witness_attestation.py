from __future__ import annotations
import base64,hashlib,unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    CLAIMS_FORMAT,ENVELOPE_FORMAT,WitnessAttestationError,WitnessAttestationTrustKey,
    sign_witness_attestation,verify_witness_attestation)

_WITNESS="witness-east-1"; _KEY="witness-signing-2026a"; _NS="/cnc/migration/isolated/round102-attest/"
def _pair(seed=b"round102-witness-key"):
    private=Ed25519PrivateKey.from_private_bytes(hashlib.sha256(seed).digest())
    public=private.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    trust=WitnessAttestationTrustKey(_WITNESS,_KEY,public,hashlib.sha256(public).hexdigest(),3)
    return private,trust
def _claims(phase="PREPARED",**overrides):
    prevroot,nxtroot="1"*64,"2"*64
    head={"PREPARED":(4,prevroot,"intent-102"),"COMMITTED":(5,nxtroot,"intent-102"),
          "ABORTED":(4,prevroot,None),"FINALIZED":(5,nxtroot,None)}[phase]
    value={"format":CLAIMS_FORMAT,"witness_id":_WITNESS,"namespace_id":_NS,
      "intent_id":"intent-102","intent_sha256":"a"*64,"phase":phase,
      "previous_sequence":4,"previous_root_sha256":prevroot,"next_sequence":5,"next_root_sha256":nxtroot,
      "operation_id":"operation-102","command_digest_sha256":"b"*64,"event_sha256":"c"*64,
      "witness_revision":{"PREPARED":8,"COMMITTED":9,"ABORTED":9,"FINALIZED":10}[phase],
      "head_sequence":head[0],"head_root_sha256":head[1],"pending_intent_id":head[2]}
    value.update(overrides); return value

class WitnessAttestationProtocolTests(unittest.TestCase):
    def setUp(self): self.private,self.trust=_pair()
    def signed(self,phase="PREPARED",**kw):
        return sign_witness_attestation(_claims(phase,**kw),key_id=_KEY,private_key=self.private)
    def test_valid_attestations_cover_all_four_witness_phases(self):
        for phase in ("PREPARED","COMMITTED","ABORTED","FINALIZED"):
            with self.subTest(phase=phase):
                v=verify_witness_attestation(self.signed(phase),trust_key=self.trust,
                    expected_witness_id=_WITNESS,expected_namespace=_NS,expected_intent_id="intent-102",
                    expected_phase=phase,minimum_witness_revision=8)
                self.assertEqual(v.phase,phase); self.assertEqual(v.trust_revision,3)
                self.assertEqual(len(v.attestation_digest),64); self.assertIsInstance(v.canonical_envelope,bytes)
    def test_attestation_supports_admin_events_without_operation_or_command(self):
        envelope=sign_witness_attestation(
            _claims(operation_id=None,command_digest_sha256=None),
            key_id=_KEY,private_key=self.private)
        verified=verify_witness_attestation(envelope,trust_key=self.trust)
        self.assertIsNone(verified.operation_id)
        self.assertIsNone(verified.command_digest_sha256)

    def test_claim_tamper_is_rejected(self):
        e=self.signed(); e["attestation"]["operation_id"]="forged"
        with self.assertRaisesRegex(WitnessAttestationError,"signature verification failed"):
            verify_witness_attestation(e,trust_key=self.trust)
    def test_signature_tamper_is_rejected(self):
        e=self.signed(); raw=bytearray(base64.b64decode(e["signature"]["value_base64"])); raw[0]^=1
        e["signature"]["value_base64"]=base64.b64encode(raw).decode()
        with self.assertRaisesRegex(WitnessAttestationError,"signature verification failed"):
            verify_witness_attestation(e,trust_key=self.trust)
    def test_unknown_or_wrong_signing_key_is_rejected(self):
        p,_=_pair(b"another-key")
        e=sign_witness_attestation(_claims(),key_id="other-key",private_key=p)
        with self.assertRaisesRegex(WitnessAttestationError,"signer identity"): verify_witness_attestation(e,trust_key=self.trust)
    def test_signature_is_bound_to_signing_key_id(self):
        envelope=self.signed()
        alias_trust=WitnessAttestationTrustKey(
            self.trust.witness_id,"witness-signing-alias",self.trust.public_key,
            self.trust.public_key_sha256,self.trust.trust_revision+1)
        envelope["signature"]["key_id"]="witness-signing-alias"
        with self.assertRaisesRegex(WitnessAttestationError,"signature verification failed"):
            verify_witness_attestation(envelope,trust_key=alias_trust)

    def test_trust_key_fingerprint_mismatch_is_rejected_at_registration(self):
        _,t=_pair()
        with self.assertRaisesRegex(WitnessAttestationError,"fingerprint"):
            WitnessAttestationTrustKey(t.witness_id,t.key_id,t.public_key,"0"*64,t.trust_revision)
    def test_signature_verified_but_wrong_external_context_is_rejected(self):
        e=self.signed()
        with self.assertRaisesRegex(WitnessAttestationError,"namespace"):
            verify_witness_attestation(e,trust_key=self.trust,expected_namespace="/cnc/migration/isolated/another/")
        with self.assertRaisesRegex(WitnessAttestationError,"intent"):
            verify_witness_attestation(e,trust_key=self.trust,expected_intent_id="other-intent")
    def test_minimum_witness_revision_rejects_old_record(self):
        with self.assertRaisesRegex(WitnessAttestationError,"below the trusted minimum"):
            verify_witness_attestation(self.signed(),trust_key=self.trust,minimum_witness_revision=9)
    def test_duplicate_json_keys_are_rejected_before_signature_verification(self):
        raw='{"format":"'+ENVELOPE_FORMAT+'","format":"'+ENVELOPE_FORMAT+'","attestation":{},"signature":{}}'
        with self.assertRaisesRegex(WitnessAttestationError,"duplicate JSON key"): verify_witness_attestation(raw,trust_key=self.trust)
    def test_unknown_envelope_and_claim_fields_are_rejected(self):
        e=self.signed(); e["unexpected"]=True
        with self.assertRaisesRegex(WitnessAttestationError,"envelope fields"): verify_witness_attestation(e,trust_key=self.trust)
        c=_claims(); c["unreviewed_field"]="value"
        with self.assertRaisesRegex(WitnessAttestationError,"claim fields"): sign_witness_attestation(c,key_id=_KEY,private_key=self.private)
    def test_boolean_and_float_values_are_not_accepted_as_sequence_integers(self):
        for bad in (True,4.0,"4"):
            with self.subTest(bad=bad):
                with self.assertRaises(WitnessAttestationError):
                    sign_witness_attestation(_claims(previous_sequence=bad),key_id=_KEY,private_key=self.private)
    def test_namespace_must_be_exactly_one_isolated_migration_prefix(self):
        for ns in ("/cnc/migration/isolated/","/cnc/migration/isolated/id/nested/",
                   "/cnc/production/provider-grant-floor/","/cnc/migration/isolated/../",
                   "/cnc/migration/isolated/valid/extra/"):
            with self.subTest(namespace=ns),self.assertRaises(WitnessAttestationError):
                sign_witness_attestation(_claims(namespace_id=ns),key_id=_KEY,private_key=self.private)
    def test_phase_must_match_head_and_pending_intent(self):
        cases=(("PREPARED",{"head_sequence":5}),("COMMITTED",{"pending_intent_id":None}),
               ("ABORTED",{"pending_intent_id":"intent-102"}),("FINALIZED",{"head_root_sha256":"1"*64}))
        for phase,kw in cases:
            with self.subTest(phase=phase),self.assertRaisesRegex(WitnessAttestationError,"phase does not match"):
                sign_witness_attestation(_claims(phase,**kw),key_id=_KEY,private_key=self.private)
    def test_sequence_must_advance_by_exactly_one(self):
        with self.assertRaisesRegex(WitnessAttestationError,"exactly previous_sequence"):
            sign_witness_attestation(_claims(next_sequence=6),key_id=_KEY,private_key=self.private)
    def test_trust_key_cannot_be_reused_across_witness_identities(self):
        e=sign_witness_attestation(_claims(witness_id="witness-west-2"),key_id=_KEY,private_key=self.private)
        with self.assertRaisesRegex(WitnessAttestationError,"signer identity"): verify_witness_attestation(e,trust_key=self.trust)
    def test_canonical_digest_is_stable_for_equivalent_json_object_order(self):
        e=self.signed("FINALIZED")
        r={"signature":dict(e["signature"]),"attestation":dict(reversed(list(e["attestation"].items()))),"format":e["format"]}
        a=verify_witness_attestation(e,trust_key=self.trust); b=verify_witness_attestation(r,trust_key=self.trust)
        self.assertEqual(a.attestation_digest,b.attestation_digest); self.assertEqual(a.canonical_envelope,b.canonical_envelope)

if __name__=="__main__": unittest.main()

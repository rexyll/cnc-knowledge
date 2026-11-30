from __future__ import annotations

import hashlib
import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID, ObjectIdentifier

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import TimeAuthorityIntegrityError
from scripts.spare_parts_provider_grant_floor_witness_time_authority_revocation import (
    CertificateStatus,
    TrustPolicySnapshot,
    select_trust_policy_snapshot,
    time_interval_from_token,
    verify_direct_complete_crl,
)

UTC = timezone.utc
GEN_TIME = datetime(2030, 1, 1, 12, 0, 0, tzinfo=UTC)
ACCURACY = Decimal("2")


@dataclass(frozen=True)
class TokenMetadata:
    gen_time: datetime = GEN_TIME
    accuracy_upper_bound_seconds: Decimal = ACCURACY


def _naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None)


def _key_usage(*, crl_sign=True):
    return x509.KeyUsage(
        digital_signature=False, content_commitment=False, key_encipherment=False,
        data_encipherment=False, key_agreement=False, key_cert_sign=True,
        crl_sign=crl_sign, encipher_only=False, decipher_only=False,
    )


class CRLHistoricalTrustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Test Root")])
        cls.ca_cert = cls._build_ca(cls.ca_key, cls.ca_name, crl_sign=True)
        cls.tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.tsa_cert = cls._build_tsa(cls.ca_key, cls.ca_cert, cls.tsa_key)
        cls.ca_der = cls.ca_cert.public_bytes(serialization.Encoding.DER)
        cls.tsa_der = cls.tsa_cert.public_bytes(serialization.Encoding.DER)
        cls.snapshot = cls._snapshot(cls.ca_der)

    @staticmethod
    def _build_ca(key, name, *, crl_sign=True):
        now = GEN_TIME
        return (
            x509.CertificateBuilder()
            .subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_naive(now-timedelta(days=365)))
            .not_valid_after(_naive(now+timedelta(days=365)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
            .add_extension(_key_usage(crl_sign=crl_sign), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256())
        )

    @staticmethod
    def _build_tsa(ca_key, ca_cert, tsa_key, *, eku=(ExtendedKeyUsageOID.TIME_STAMPING,), critical=True,
                   not_before=None, not_after=None):
        return (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TAI05 Test TSA")]))
            .issuer_name(ca_cert.subject).public_key(tsa_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(_naive(not_before or (GEN_TIME-timedelta(days=30))))
            .not_valid_after(_naive(not_after or (GEN_TIME+timedelta(days=30))))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ), critical=True)
            .add_extension(x509.ExtendedKeyUsage(list(eku)), critical=critical)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(tsa_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256())
        )

    @staticmethod
    def _snapshot(anchor_der, *, start=None, end=None, policy_id="test-policy", revision=1):
        return TrustPolicySnapshot(
            policy_id=policy_id, revision=revision,
            effective_from=start or (GEN_TIME-timedelta(days=2)),
            effective_until=end or (GEN_TIME+timedelta(days=2)),
            trust_anchor_certificates_der=(anchor_der,),
        )

    @classmethod
    def _crl(cls, *, entry=None, this_update=None, next_update=None, include_aki=True,
             include_number=True, delta=False, idp=None, unknown_critical=False,
             tamper_aki=None, signing_key=None):
        builder = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(cls.ca_cert.subject)
            .last_update(_naive(this_update or (GEN_TIME-timedelta(days=1))))
            .next_update(_naive(next_update or (GEN_TIME+timedelta(days=1))))
        )
        if include_aki:
            key_id = cls.ca_cert.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest
            if tamper_aki is not None:
                key_id = tamper_aki
            builder = builder.add_extension(x509.AuthorityKeyIdentifier(key_id, None, None), critical=False)
        if include_number:
            builder = builder.add_extension(x509.CRLNumber(17), critical=False)
        if delta:
            builder = builder.add_extension(x509.DeltaCRLIndicator(3), critical=True)
        if idp is not None:
            builder = builder.add_extension(idp, critical=True)
        if unknown_critical:
            builder = builder.add_extension(
                x509.UnrecognizedExtension(ObjectIdentifier("1.2.3.4.567"), b"\x05\x00"), critical=True
            )
        if entry is not None:
            builder = builder.add_revoked_certificate(entry)
        return builder.sign(signing_key or cls.ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    @staticmethod
    def _entry(serial, when, *, reason=x509.ReasonFlags.cessation_of_operation, invalidity=None):
        entry = (
            x509.RevokedCertificateBuilder().serial_number(serial)
            .revocation_date(_naive(when))
            .add_extension(x509.CRLReason(reason), critical=False)
        )
        if invalidity is not None:
            entry = entry.add_extension(x509.InvalidityDate(_naive(invalidity)), critical=False)
        return entry.build()

    def _verify(self, crl_der=None, *, token=None, tsa_der=None, issuer_der=None, snapshot=None):
        return verify_direct_complete_crl(
            token or TokenMetadata(), tsa_certificate_der=tsa_der or self.tsa_der,
            issuer_certificate_der=issuer_der or self.ca_der,
            crl_der=crl_der or self._crl(), trust_policy=snapshot or self.snapshot,
        )

    def test_valid_complete_direct_crl_produces_scoped_good_result(self):
        crl_der = self._crl()
        result = self._verify(crl_der)
        self.assertEqual(result.status, CertificateStatus.GOOD)
        self.assertEqual(result.crl_sha256, hashlib.sha256(crl_der).hexdigest())
        self.assertEqual(result.trust_policy_digest, self.snapshot.snapshot_digest)
        self.assertEqual(result.crl_number, 17)

    def test_token_accuracy_expands_to_closed_utc_interval(self):
        interval = time_interval_from_token(TokenMetadata())
        self.assertEqual(interval.lower, GEN_TIME-timedelta(seconds=2))
        self.assertEqual(interval.upper, GEN_TIME+timedelta(seconds=2))
        self.assertEqual(interval.lower.tzinfo, UTC)

    def test_revocation_before_interval_is_revoked(self):
        entry = self._entry(self.tsa_cert.serial_number, GEN_TIME-timedelta(seconds=5))
        self.assertEqual(self._verify(self._crl(entry=entry)).status, CertificateStatus.REVOKED)

    def test_revocation_after_interval_is_historically_good_for_non_compromise_reason(self):
        entry = self._entry(self.tsa_cert.serial_number, GEN_TIME+timedelta(seconds=10))
        self.assertEqual(self._verify(self._crl(entry=entry)).status, CertificateStatus.GOOD)

    def test_revocation_inside_accuracy_interval_is_indeterminate(self):
        entry = self._entry(self.tsa_cert.serial_number, GEN_TIME+timedelta(seconds=1))
        self.assertEqual(self._verify(self._crl(entry=entry)).status, CertificateStatus.INDETERMINATE)

    def test_invalidity_date_precedes_later_revocation_date(self):
        entry = self._entry(
            self.tsa_cert.serial_number, GEN_TIME+timedelta(days=1),
            reason=x509.ReasonFlags.key_compromise, invalidity=GEN_TIME-timedelta(seconds=10),
        )
        result = self._verify(self._crl(entry=entry))
        self.assertEqual(result.status, CertificateStatus.REVOKED)
        self.assertEqual(result.effective_revocation_time, GEN_TIME-timedelta(seconds=10))

    def test_key_compromise_without_invalidity_date_is_indeterminate_for_later_revocation(self):
        entry = self._entry(
            self.tsa_cert.serial_number, GEN_TIME+timedelta(seconds=20),
            reason=x509.ReasonFlags.key_compromise,
        )
        self.assertEqual(self._verify(self._crl(entry=entry)).status, CertificateStatus.INDETERMINATE)

    def test_certificate_not_listed_is_scoped_good_after_all_crl_checks(self):
        result = self._verify(self._crl())
        self.assertIsNone(result.revocation_date)
        self.assertIsNone(result.effective_revocation_time)

    def test_crl_this_update_must_precede_full_interval(self):
        crl = self._crl(this_update=GEN_TIME-timedelta(seconds=1))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            self._verify(crl)

    def test_crl_next_update_at_interval_end_is_not_full_coverage(self):
        crl = self._crl(next_update=GEN_TIME+timedelta(seconds=2))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            self._verify(crl)

    def test_crl_next_update_before_interval_is_rejected(self):
        crl = self._crl(next_update=GEN_TIME-timedelta(seconds=3))
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover"):
            self._verify(crl)

    def test_crl_issuer_name_must_match_pinned_issuer(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_ca = self._build_ca(
            other_key, x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Other Root")])
        )
        other_tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_tsa = self._build_tsa(other_key, other_ca, other_tsa_key)
        other_ca_der = other_ca.public_bytes(serialization.Encoding.DER)
        snapshot = TrustPolicySnapshot(
            policy_id="both-roots", revision=1,
            effective_from=GEN_TIME-timedelta(days=2), effective_until=GEN_TIME+timedelta(days=2),
            trust_anchor_certificates_der=(self.ca_der, other_ca_der),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CRL issuer name"):
            self._verify(
                self._crl(), tsa_der=other_tsa.public_bytes(serialization.Encoding.DER),
                issuer_der=other_ca_der, snapshot=snapshot,
            )

    def test_crl_issuer_must_be_pinned_by_snapshot(self):
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        other_ca = self._build_ca(
            other_key, x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Unpinned")])
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "not exactly one explicitly pinned"):
            self._verify(self._crl(), issuer_der=other_ca.public_bytes(serialization.Encoding.DER))

    def test_crl_issuer_requires_crl_sign_key_usage(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "No CRL Sign")])
        issuer = self._build_ca(key, name, crl_sign=False)
        tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        tsa = self._build_tsa(key, issuer, tsa_key)
        snap = self._snapshot(issuer.public_bytes(serialization.Encoding.DER))
        builder = (
            x509.CertificateRevocationListBuilder()
            .issuer_name(issuer.subject)
            .last_update(_naive(GEN_TIME-timedelta(days=1)))
            .next_update(_naive(GEN_TIME+timedelta(days=1)))
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), False)
            .add_extension(x509.CRLNumber(1), False)
        )
        crl = builder.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "cRLSign"):
            self._verify(
                crl, tsa_der=tsa.public_bytes(serialization.Encoding.DER),
                issuer_der=issuer.public_bytes(serialization.Encoding.DER), snapshot=snap,
            )

    def test_crl_requires_authority_key_identifier(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "missing required AuthorityKeyIdentifier"):
            self._verify(self._crl(include_aki=False))

    def test_crl_requires_crl_number(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "missing required CRLNumber"):
            self._verify(self._crl(include_number=False))

    def test_crl_authority_key_identifier_must_match_issuer(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not match pinned issuer SKI"):
            self._verify(self._crl(tamper_aki=b"x"*20))

    def test_delta_crl_is_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "delta CRLs are not supported"):
            self._verify(self._crl(delta=True))

    def test_indirect_crl_is_rejected(self):
        idp = x509.IssuingDistributionPoint(
            full_name=None, relative_name=None, only_contains_user_certs=False,
            only_contains_ca_certs=False, only_some_reasons=None, indirect_crl=True,
            only_contains_attribute_certs=False,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CRL scope is not a supported"):
            self._verify(self._crl(idp=idp))

    def test_partial_reason_scope_is_rejected(self):
        idp = x509.IssuingDistributionPoint(
            full_name=None, relative_name=None, only_contains_user_certs=False,
            only_contains_ca_certs=False,
            only_some_reasons=frozenset({x509.ReasonFlags.key_compromise}),
            indirect_crl=False, only_contains_attribute_certs=False,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "CRL scope is not a supported"):
            self._verify(self._crl(idp=idp))

    def test_unknown_critical_crl_extension_is_rejected(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "unsupported critical extension"):
            self._verify(self._crl(unknown_critical=True))

    def test_crl_signature_tampering_is_rejected(self):
        crl = bytearray(self._crl())
        crl[-1] ^= 0x01
        with self.assertRaisesRegex(
            TimeAuthorityIntegrityError,
            "CRL DER could not be parsed|signature verification failed|signature does not verify",
        ):
            self._verify(bytes(crl))

    def test_tsa_signer_certificate_must_have_critical_exclusive_timestamping_eku(self):
        bad_tsa = self._build_tsa(
            self.ca_key, self.ca_cert, self.tsa_key,
            eku=(ExtendedKeyUsageOID.TIME_STAMPING, ExtendedKeyUsageOID.SERVER_AUTH),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "EKU must be critical"):
            self._verify(self._crl(), tsa_der=bad_tsa.public_bytes(serialization.Encoding.DER))

    def test_tsa_signer_certificate_validity_must_cover_full_interval(self):
        bad_tsa = self._build_tsa(
            self.ca_key, self.ca_cert, self.tsa_key,
            not_before=GEN_TIME-timedelta(seconds=1),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "validity does not cover"):
            self._verify(self._crl(), tsa_der=bad_tsa.public_bytes(serialization.Encoding.DER))

    def test_historical_certificate_remains_valid_when_expired_now(self):
        historical_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Historical CA")])
        ca = (
            x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
            .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(_naive(historical_time-timedelta(days=365)))
            .not_valid_after(_naive(historical_time+timedelta(days=20)))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), True)
            .add_extension(_key_usage(), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
            .sign(ca_key, hashes.SHA256())
        )
        tsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        tsa = self._build_tsa(
            ca_key, ca, tsa_key,
            not_before=historical_time-timedelta(days=10),
            not_after=historical_time+timedelta(days=10),
        )
        meta = TokenMetadata(gen_time=historical_time, accuracy_upper_bound_seconds=Decimal("1"))
        snapshot = self._snapshot(
            ca.public_bytes(serialization.Encoding.DER),
            start=historical_time-timedelta(days=20), end=historical_time+timedelta(days=20),
        )
        crl = (
            x509.CertificateRevocationListBuilder().issuer_name(ca.subject)
            .last_update(_naive(historical_time-timedelta(days=1)))
            .next_update(_naive(historical_time+timedelta(days=1)))
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
            .add_extension(x509.CRLNumber(5), False)
            .sign(ca_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)
        )
        result = verify_direct_complete_crl(
            meta, tsa_certificate_der=tsa.public_bytes(serialization.Encoding.DER),
            issuer_certificate_der=ca.public_bytes(serialization.Encoding.DER),
            crl_der=crl, trust_policy=snapshot,
        )
        self.assertEqual(result.status, CertificateStatus.GOOD)
        self.assertLess(tsa.not_valid_after_utc, datetime.now(UTC))

    def test_trust_policy_must_cover_full_interval(self):
        too_short = self._snapshot(
            self.ca_der, start=GEN_TIME-timedelta(seconds=1), end=GEN_TIME+timedelta(seconds=1)
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "does not cover the full"):
            self._verify(self._crl(), snapshot=too_short)

    def test_trust_snapshot_anchor_digest_is_stable_and_revision_bound(self):
        first = self.snapshot.snapshot_digest
        revised = self._snapshot(self.ca_der, revision=2)
        self.assertEqual(first, self.snapshot.snapshot_digest)
        self.assertNotEqual(first, revised.snapshot_digest)

    def test_snapshot_selection_requires_exactly_one_full_interval_match(self):
        newer = self._snapshot(
            self.ca_der, start=GEN_TIME+timedelta(seconds=3), revision=2
        )
        selected = select_trust_policy_snapshot(
            [self.snapshot, newer], time_interval_from_token(TokenMetadata())
        )
        self.assertIs(selected, self.snapshot)
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "missing or ambiguous"):
            select_trust_policy_snapshot([newer], time_interval_from_token(TokenMetadata()))

    def test_historical_root_rollover_keeps_old_snapshot_selectable(self):
        new_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        new_ca = self._build_ca(
            new_key, x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Replacement Root")])
        )
        old = self._snapshot(
            self.ca_der, start=GEN_TIME-timedelta(days=20),
            end=GEN_TIME+timedelta(days=1), revision=7,
        )
        new = self._snapshot(
            new_ca.public_bytes(serialization.Encoding.DER),
            start=GEN_TIME+timedelta(days=1), end=GEN_TIME+timedelta(days=20), revision=8,
        )
        selected = select_trust_policy_snapshot([new, old], time_interval_from_token(TokenMetadata()))
        self.assertEqual(selected.revision, 7)
        self.assertEqual(selected.trust_anchor_sha256[0], old.trust_anchor_sha256[0])

    def test_signature_hash_must_be_allowed_by_snapshot(self):
        restricted = TrustPolicySnapshot(
            policy_id="sha384-only", revision=1,
            effective_from=GEN_TIME-timedelta(days=2), effective_until=GEN_TIME+timedelta(days=2),
            trust_anchor_certificates_der=(self.ca_der,), allowed_signature_hashes=("sha384",),
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "TSA certificate signature digest"):
            self._verify(self._crl(), snapshot=restricted)

    def test_invalid_trust_policy_object_fails_closed(self):
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "TrustPolicySnapshot is required"):
            verify_direct_complete_crl(
                TokenMetadata(), tsa_certificate_der=self.tsa_der,
                issuer_certificate_der=self.ca_der, crl_der=self._crl(), trust_policy=None,
            )

    def test_trust_snapshot_is_immutable(self):
        with self.assertRaises((AttributeError, TypeError)):
            self.snapshot.revision = 99

    def test_crl_size_limit_is_enforced(self):
        tiny = TrustPolicySnapshot(
            policy_id="tiny", revision=1,
            effective_from=GEN_TIME-timedelta(days=2), effective_until=GEN_TIME+timedelta(days=2),
            trust_anchor_certificates_der=(self.ca_der,), max_crl_bytes=10,
        )
        with self.assertRaisesRegex(TimeAuthorityIntegrityError, "size limit"):
            self._verify(self._crl(), snapshot=tiny)


if __name__ == "__main__":
    unittest.main()

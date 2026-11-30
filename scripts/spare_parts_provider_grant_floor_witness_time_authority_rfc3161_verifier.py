#!/usr/bin/env python3
"""Local-only RFC 3161 DER/CMS verifier prototype backed by OpenSSL.

The parser binds the token to the exact original TimeStampReq and extracts
TSTInfo metadata. OpenSSL verifies the signed token and certificate path using
an explicitly supplied CA bundle. This prototype does not validate CRL/OCSP,
historical revocation evidence, TSA clock traceability, or production policy.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from asn1crypto import cms, tsp

from scripts.spare_parts_provider_grant_floor_witness_time_authority_reference import (
    TimeAuthorityIntegrityError,
    TimeAuthorityRequestRecord,
)

TST_INFO_OID = "1.2.840.113549.1.9.16.1.4"
SHA256_OID = "2.16.840.1.101.3.4.2.1"
_MAX_REQUEST_BYTES = 64 * 1024
_MAX_TOKEN_BYTES = 4 * 1024 * 1024
_MAX_SERIAL_BITS = 4096


@dataclass(frozen=True)
class RFC3161TokenMetadata:
    """Bounded metadata extracted from a parsed token; not a trusted-time claim."""

    policy_oid: str
    imprint_algorithm_oid: str
    imprint_hex: str
    serial_number: int
    gen_time: datetime
    accuracy_upper_bound_seconds: Decimal
    accuracy_source: str
    nonce: int
    signer_certificate_id_attribute: str


def _reject(message: str) -> None:
    raise TimeAuthorityIntegrityError(message)


def _dotted_oid(value: Any) -> str:
    try:
        return value.dotted
    except Exception as exc:
        raise TimeAuthorityIntegrityError("invalid ASN.1 object identifier") from exc


def _accuracy_upper_bound(
    accuracy: Any, policy_bound: Decimal
) -> tuple[Decimal, str]:
    """Parse RFC 3161 Accuracy using decimal seconds without float rounding."""
    if accuracy.native is None:
        return policy_bound, "versioned-policy-bound"

    try:
        seconds_value = accuracy["seconds"].native
        millis_value = accuracy["millis"].native
        micros_value = accuracy["micros"].native
        seconds = 0 if seconds_value is None else seconds_value
        millis = 0 if millis_value is None else millis_value
        micros = 0 if micros_value is None else micros_value

        if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds < 0:
            _reject("RFC 3161 Accuracy seconds is invalid")
        for field, value in (("millis", millis), ("micros", micros)):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 999:
                _reject(f"RFC 3161 Accuracy {field} is invalid")
        if millis_value is not None and millis == 0:
            _reject("RFC 3161 Accuracy millis must be in the range 1..999")
        if micros_value is not None and micros == 0:
            _reject("RFC 3161 Accuracy micros must be in the range 1..999")

        if seconds_value is None and millis_value is None and micros_value is None:
            return policy_bound, "versioned-policy-bound-empty-accuracy"

        bound = (
            Decimal(seconds)
            + Decimal(millis) / Decimal(1000)
            + Decimal(micros) / Decimal(1000000)
        )
        return bound, "token-accuracy"
    except TimeAuthorityIntegrityError:
        raise
    except Exception as exc:
        raise TimeAuthorityIntegrityError("RFC 3161 Accuracy could not be parsed") from exc


def parse_rfc3161_token(
    record: TimeAuthorityRequestRecord,
    token_der: bytes,
    *,
    policy_accuracy_bound_seconds: Decimal,
) -> RFC3161TokenMetadata:
    """Parse and bind RFC 3161 request/token structures without changing bytes."""
    if not isinstance(token_der, bytes) or not token_der:
        _reject("RFC 3161 token must be non-empty DER bytes")
    if len(token_der) > _MAX_TOKEN_BYTES:
        _reject("RFC 3161 token exceeds the configured size limit")
    if not isinstance(record.request_der, bytes) or not record.request_der:
        _reject("original TimeStampReq must be non-empty DER bytes")
    if len(record.request_der) > _MAX_REQUEST_BYTES:
        _reject("TimeStampReq exceeds the configured size limit")

    try:
        request = tsp.TimeStampReq.load(record.request_der, strict=True)
        content_info = cms.ContentInfo.load(token_der, strict=True)
    except Exception as exc:
        raise TimeAuthorityIntegrityError("RFC 3161 DER decoding failed") from exc

    if request["version"].native != "v1":
        _reject("unsupported TimeStampReq version")
    if request["extensions"].native is not None:
        _reject("TimeStampReq extensions are not allowed by this strict local profile")
    if request["cert_req"].native is not True:
        _reject("TimeStampReq must request the TSA signer certificate")

    request_imprint = request["message_imprint"]
    request_algorithm_oid = _dotted_oid(request_imprint["hash_algorithm"]["algorithm"])
    if request_algorithm_oid != SHA256_OID:
        _reject("TimeStampReq message-imprint algorithm is not approved SHA-256")
    request_digest = bytes(request_imprint["hashed_message"].native)
    if len(request_digest) != hashlib.sha256().digest_size:
        _reject("TimeStampReq message-imprint length is invalid")
    if request_algorithm_oid != record.context.imprint_algorithm_oid:
        _reject("TimeStampReq algorithm OID differs from immutable TA context")
    if request_digest.hex() != record.context.imprint_hex:
        _reject("TimeStampReq imprint differs from immutable TA context")

    request_policy = request["req_policy"].native
    if request_policy is None or request_policy != record.context.tsa_policy_oid:
        _reject("TimeStampReq policy is absent or differs from immutable TA context")
    request_nonce = request["nonce"].native
    if request_nonce is None or request_nonce <= 0:
        _reject("TimeStampReq nonce is missing or invalid")
    context_nonce = record.context.nonce
    if not isinstance(context_nonce, str) or re.fullmatch(r"[0-9]+", context_nonce) is None:
        _reject("Time Authority nonce context must be a decimal RFC 3161 INTEGER")
    if int(context_nonce, 10) != request_nonce:
        _reject("TimeStampReq nonce differs from immutable TA context")

    if content_info["content_type"].native != "signed_data":
        _reject("TimeStampToken ContentInfo is not CMS SignedData")
    signed_data = content_info["content"]
    encapsulated = signed_data["encap_content_info"]
    if _dotted_oid(encapsulated["content_type"]) != TST_INFO_OID:
        _reject("CMS eContentType is not id-ct-TSTInfo")
    if encapsulated["content"].native is None:
        _reject("CMS TSTInfo eContent is absent")
    try:
        tst_info = encapsulated["content"].parsed
    except Exception as exc:
        raise TimeAuthorityIntegrityError("TSTInfo DER decoding failed") from exc

    signer_infos = signed_data["signer_infos"]
    if len(signer_infos) != 1:
        _reject("TimeStampToken must contain exactly one TSA signer")
    certificates = signed_data["certificates"]
    if certificates.native is None or len(certificates) < 1:
        _reject("TimeStampToken must include the TSA signer certificate")
    signer = signer_infos[0]
    if signer["signed_attrs"].native is None:
        _reject("TSA SignerInfo must contain signed attributes")
    attribute_types = [attribute["type"].native for attribute in signer["signed_attrs"]]
    ess_attributes = [
        name for name in attribute_types
        if name in ("signing_certificate", "signing_certificate_v2")
    ]
    if (
        not ess_attributes
        or len(ess_attributes) > 2
        or len(set(ess_attributes)) != len(ess_attributes)
    ):
        _reject("TSA SignerInfo lacks a unique ESSCertID/ESSCertIDv2 identifier")
    if (
        attribute_types.count("content_type") != 1
        or attribute_types.count("message_digest") != 1
    ):
        _reject("TSA SignerInfo signed attributes are incomplete or duplicated")

    if tst_info["version"].native != "v1":
        _reject("unsupported TSTInfo version")
    if tst_info["extensions"].native is not None:
        _reject("TSTInfo extensions are not allowed by this strict local profile")

    token_imprint = tst_info["message_imprint"]
    token_algorithm_oid = _dotted_oid(token_imprint["hash_algorithm"]["algorithm"])
    token_digest = bytes(token_imprint["hashed_message"].native)
    if token_algorithm_oid != request_algorithm_oid or token_digest != request_digest:
        _reject("TSTInfo messageImprint does not exactly match original TimeStampReq")
    token_policy = _dotted_oid(tst_info["policy"])
    if token_policy != request_policy:
        _reject("TSTInfo policy does not match original TimeStampReq")
    token_nonce = tst_info["nonce"].native
    if token_nonce is None or token_nonce != request_nonce:
        _reject("TSTInfo nonce does not exactly match original TimeStampReq")

    serial_number = tst_info["serial_number"].native
    if (
        isinstance(serial_number, bool)
        or not isinstance(serial_number, int)
        or serial_number <= 0
        or serial_number.bit_length() > _MAX_SERIAL_BITS
    ):
        _reject("TSTInfo serial number is invalid or exceeds the local resource limit")

    gen_time = tst_info["gen_time"].native
    if not isinstance(gen_time, datetime) or gen_time.tzinfo is None:
        _reject("TSTInfo genTime must be an absolute GeneralizedTime")
    gen_time = gen_time.astimezone(timezone.utc)

    accuracy, accuracy_source = _accuracy_upper_bound(
        tst_info["accuracy"], policy_accuracy_bound_seconds
    )
    if accuracy > policy_accuracy_bound_seconds:
        _reject("TSTInfo accuracy exceeds the configured policy bound")

    return RFC3161TokenMetadata(
        policy_oid=token_policy,
        imprint_algorithm_oid=token_algorithm_oid,
        imprint_hex=token_digest.hex(),
        serial_number=serial_number,
        gen_time=gen_time,
        accuracy_upper_bound_seconds=accuracy,
        accuracy_source=accuracy_source,
        nonce=token_nonce,
        signer_certificate_id_attribute=ess_attributes[0],
    )


class OpenSSLTimeStampTokenVerifier:
    """Local-only RFC 3161 verifier prototype backed by OpenSSL's ts command.

    It validates the token against the exact original request and an explicit
    trust bundle. It does not validate CRL/OCSP, historical revocation evidence,
    TSA clock traceability, holdover, or long-term production trust policy.
    """

    local_only = True

    def __init__(
        self,
        *,
        ca_file: str | Path,
        policy_accuracy_bound_seconds: Decimal | str,
        untrusted_file: str | Path | None = None,
        openssl_binary: str = "openssl",
        timeout_seconds: float = 10.0,
    ) -> None:
        self.ca_file = Path(ca_file)
        self.untrusted_file = Path(untrusted_file) if untrusted_file is not None else None
        try:
            self.policy_accuracy_bound_seconds = Decimal(policy_accuracy_bound_seconds)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise TimeAuthorityIntegrityError("invalid policy accuracy bound") from exc
        if (
            not self.policy_accuracy_bound_seconds.is_finite()
            or self.policy_accuracy_bound_seconds <= 0
        ):
            raise TimeAuthorityIntegrityError(
                "policy accuracy bound must be finite and positive"
            )
        if not self.ca_file.is_file() or self.ca_file.stat().st_size <= 0:
            raise TimeAuthorityIntegrityError(
                "explicit TSA trust anchor file is missing or empty"
            )
        if self.untrusted_file is not None and (
            not self.untrusted_file.is_file() or self.untrusted_file.stat().st_size <= 0
        ):
            raise TimeAuthorityIntegrityError("untrusted TSA chain file is missing or empty")
        if not isinstance(openssl_binary, str) or not openssl_binary:
            raise TimeAuthorityIntegrityError("OpenSSL executable path is required")
        if (
            not isinstance(timeout_seconds, (int, float))
            or isinstance(timeout_seconds, bool)
            or timeout_seconds <= 0
        ):
            raise TimeAuthorityIntegrityError("OpenSSL timeout must be positive")
        self.openssl_binary = openssl_binary
        self.timeout_seconds = float(timeout_seconds)

    def verify(self, record: TimeAuthorityRequestRecord, token_bytes: bytes) -> bool:
        metadata = parse_rfc3161_token(
            record,
            token_bytes,
            policy_accuracy_bound_seconds=self.policy_accuracy_bound_seconds,
        )
        with tempfile.TemporaryDirectory(prefix="cnc-rfc3161-verify-") as directory:
            temp_dir = Path(directory)
            request_path = temp_dir / "request.tsq"
            token_path = temp_dir / "token.der"
            request_path.write_bytes(record.request_der)
            token_path.write_bytes(token_bytes)
            command = [
                self.openssl_binary,
                "ts",
                "-verify",
                "-queryfile",
                str(request_path),
                "-token_in",
                "-in",
                str(token_path),
                "-CAfile",
                str(self.ca_file.resolve()),
                "-attime",
                str(int(metadata.gen_time.timestamp())),
            ]
            if self.untrusted_file is not None:
                command.extend(["-untrusted", str(self.untrusted_file.resolve())])
            try:
                result = subprocess.run(
                    command,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                    shell=False,
                )
            except FileNotFoundError as exc:
                raise TimeAuthorityIntegrityError(
                    "OpenSSL executable is unavailable"
                ) from exc
            except subprocess.TimeoutExpired as exc:
                raise TimeAuthorityIntegrityError(
                    "OpenSSL RFC 3161 verification timed out"
                ) from exc
            except OSError as exc:
                raise TimeAuthorityIntegrityError(
                    "OpenSSL RFC 3161 verification could not be executed"
                ) from exc

            if result.returncode != 0:
                detail = (result.stderr or result.stdout or "no diagnostic").strip().splitlines()
                summary = detail[-1][:240] if detail else "no diagnostic"
                raise TimeAuthorityIntegrityError(
                    f"OpenSSL RFC 3161 signature/trust verification failed: {summary}"
                )
        return True


__all__ = [
    "OpenSSLTimeStampTokenVerifier",
    "RFC3161TokenMetadata",
    "parse_rfc3161_token",
]

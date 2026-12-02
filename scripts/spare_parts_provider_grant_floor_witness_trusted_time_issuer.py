#!/usr/bin/env python3
"""Local-only durable issuer for challenge-bound signed trusted-time evidence.

The issuer never reads the host wall clock. A caller must inject a TrustedUtcSource
whose provenance and physical clock correctness are established outside this module.
This SQLite adapter demonstrates durable sequence allocation and replay handling;
it is not an independent time root, production quorum, HSM/KMS service or WORM store.
"""
from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any, Mapping, Protocol

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.spare_parts_provider_grant_floor_witness_trusted_time import (
    TrustedTimeAuthorityTrustPin,
    TrustedTimeChallenge,
    TrustedTimeEvidenceIntegrityError,
    TrustedTimeEvidenceVerifier,
    _parse_utc,
    _signature_input,
)
from scripts.spare_parts_provider_grant_floor_witness_trusted_utc_source_attestation import (
    TrustedUtcSourceAttestationError,
    TrustedUtcSourceChallenge,
    TrustedUtcSourceTrustPin,
    VerifiedTrustedUtcSourceEvidence,
    create_trusted_utc_source_challenge,
    verify_trusted_utc_source_attestation,
)


_TIME_DOMAIN = b"cnc-trusted-time-evidence-v1\x00"
_CHALLENGE_FORMAT = "cnc-trusted-time-challenge-v1"
_EVIDENCE_FORMAT = "cnc-trusted-time-evidence-v1"
_EVENT_DOMAIN = b"cnc-trusted-time-issuer-event-v1\x00"
_ZERO_DIGEST = "0" * 64
_CHALLENGE_FIELDS = {
    "format", "request_id", "nonce", "scope", "audience",
    "maximum_validity_seconds",
}
_ID_FIELDS = ("authority_id", "cluster_id", "key_id")


class TrustedTimeIssuerError(RuntimeError):
    """Base error for the durable Trusted Time Evidence Issuer."""


class TrustedTimeIssuerConflict(TrustedTimeIssuerError):
    """An issuer request/nonce has been reused with different input."""


class TrustedTimeIssuerIntegrityError(TrustedTimeIssuerError):
    """Issuer configuration, event-chain or persisted evidence is invalid."""


class TrustedTimeIssuerUnavailable(TrustedTimeIssuerError):
    """SQLite storage or the injected trusted UTC source is unavailable."""


class TrustedUtcSource(Protocol):
    """Externally managed source returning its own signed, challenge-bound attestation.

    Implementations must not derive trusted UTC from an untrusted caller timestamp.
    The issuer supplies a fresh source challenge binding its identity and the client
    request. A plain source metadata Mapping is not accepted as authenticated time.
    """

    def get_trusted_time(
        self, challenge: Mapping[str, Any]
    ) -> Mapping[str, Any]: ...


def _identity(value: Any, field: str) -> str:
    import re
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value
    ):
        raise TrustedTimeIssuerIntegrityError(f"{field} has invalid identity syntax")
    return value


def _integer(value: Any, field: str, minimum: int = 1, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedTimeIssuerIntegrityError(f"{field} must be an integer >= {minimum}")
    if maximum is not None and value > maximum:
        raise TrustedTimeIssuerIntegrityError(f"{field} must be <= {maximum}")
    return value


def _canonical(value: Mapping[str, Any]) -> bytes:
    return rfc8785.dumps(dict(value))


def _decode_canonical_object(raw: bytes, field: str) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TrustedTimeIssuerIntegrityError(f"{field} is not valid JSON") from exc
    if not isinstance(value, dict) or _canonical(value) != raw:
        raise TrustedTimeIssuerIntegrityError(f"{field} is not a canonical JSON object")
    return value


def _challenge_from_wire(value: Mapping[str, Any]) -> TrustedTimeChallenge:
    if not isinstance(value, Mapping) or set(value) != _CHALLENGE_FIELDS:
        raise TrustedTimeIssuerIntegrityError("trusted-time challenge fields mismatch")
    if value["format"] != _CHALLENGE_FORMAT:
        raise TrustedTimeIssuerIntegrityError("unsupported trusted-time challenge format")
    scope = value["scope"]
    if not isinstance(scope, Mapping) or set(scope) != {"system_id", "environment"}:
        raise TrustedTimeIssuerIntegrityError("trusted-time challenge scope fields mismatch")
    try:
        return TrustedTimeChallenge(
            request_id=value["request_id"],
            nonce=value["nonce"],
            system_id=scope["system_id"],
            environment=scope["environment"],
            audience=value["audience"],
            maximum_validity_seconds=value["maximum_validity_seconds"],
        )
    except TrustedTimeEvidenceIntegrityError as exc:
        raise TrustedTimeIssuerIntegrityError("trusted-time challenge is invalid") from exc


def _request_digest(challenge: TrustedTimeChallenge) -> str:
    return hashlib.sha256(
        b"cnc-trusted-time-issuer-request-v1\x00" + _canonical(challenge.to_wire())
    ).hexdigest()


def _database_path(value: str | Path) -> str:
    raw = str(value)
    if not raw or raw == ":memory:" or raw.startswith("file:"):
        raise TrustedTimeIssuerIntegrityError("PERSISTENT_DATABASE_REQUIRED")
    path = str(Path(raw).expanduser().resolve())
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return path


class SQLiteTrustedTimeEvidenceIssuer:
    """File-backed local-only issuer implementing TrustedTimeEvidenceProvider.

    Sequence allocation, idempotency request, source evidence and signed response
    are committed as one BEGIN IMMEDIATE transaction. The sequence/event history
    is re-verified on startup and before every read/mutation.
    """

    local_only = True

    def __init__(
        self,
        database: str | Path,
        *,
        authority_id: str,
        authority_epoch: int,
        cluster_id: str,
        key_id: str,
        trust_revision: int,
        signing_key: Ed25519PrivateKey,
        trusted_utc_source: TrustedUtcSource,
        source_trust_pin: TrustedUtcSourceTrustPin,
        allowed_source_ids: set[str] | frozenset[str],
        allowed_quality_levels: set[str] | frozenset[str] = frozenset({"SYNCHRONIZED"}),
        maximum_validity_seconds: int = 30,
        timeout: float = 15.0,
    ) -> None:
        if not isinstance(signing_key, Ed25519PrivateKey):
            raise TrustedTimeIssuerIntegrityError("Ed25519_PRIVATE_KEY_REQUIRED")
        if not callable(getattr(trusted_utc_source, "get_trusted_time", None)):
            raise TrustedTimeIssuerIntegrityError("TRUSTED_UTC_SOURCE_REQUIRED")
        if not isinstance(source_trust_pin, TrustedUtcSourceTrustPin):
            raise TrustedTimeIssuerIntegrityError("TRUSTED_UTC_SOURCE_TRUST_PIN_REQUIRED")
        if not isinstance(allowed_source_ids, (set, frozenset)) or not allowed_source_ids:
            raise TrustedTimeIssuerIntegrityError("ALLOWED_SOURCE_IDS_REQUIRED")
        if not isinstance(allowed_quality_levels, (set, frozenset)) or not allowed_quality_levels:
            raise TrustedTimeIssuerIntegrityError("ALLOWED_QUALITY_LEVELS_REQUIRED")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 300
        ):
            raise TrustedTimeIssuerIntegrityError("SQLITE_TIMEOUT_INVALID")

        self.database = _database_path(database)
        self.timeout = float(timeout)
        self.authority_id = _identity(authority_id, "authority_id")
        self.authority_epoch = _integer(authority_epoch, "authority_epoch")
        self.cluster_id = _identity(cluster_id, "cluster_id")
        self.key_id = _identity(key_id, "key_id")
        self.trust_revision = _integer(trust_revision, "trust_revision")
        self.signing_key = signing_key
        self.trusted_utc_source = trusted_utc_source
        self.source_trust_pin = source_trust_pin
        self.allowed_source_ids = frozenset(
            _identity(item, "allowed_source_id") for item in allowed_source_ids
        )
        self.allowed_quality_levels = frozenset(
            _identity(item, "allowed_quality_level") for item in allowed_quality_levels
        )
        self.maximum_validity_seconds = _integer(
            maximum_validity_seconds, "maximum_validity_seconds", 1, 300
        )
        self._lock = threading.RLock()
        self._initialize_database()
        self._initialize_configuration_and_validate()

    @property
    def trust_pin(self) -> TrustedTimeAuthorityTrustPin:
        public_key = self.signing_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        return TrustedTimeAuthorityTrustPin(
            authority_id=self.authority_id,
            authority_epoch=self.authority_epoch,
            cluster_id=self.cluster_id,
            key_id=self.key_id,
            trust_revision=self.trust_revision,
            public_key=public_key,
        )

    def trust_pin_for_test_only(self) -> TrustedTimeAuthorityTrustPin:
        """Return the configured pin for tests; production pin provisioning is out of band."""
        return self.trust_pin

    def _configuration(self) -> tuple[Any, ...]:
        public_key_sha256 = hashlib.sha256(self.trust_pin.public_key).hexdigest()
        return (
            self.authority_id,
            self.authority_epoch,
            self.cluster_id,
            self.key_id,
            self.trust_revision,
            public_key_sha256,
            _canonical({"source_ids": sorted(self.allowed_source_ids)}),
            _canonical({"quality_levels": sorted(self.allowed_quality_levels)}),
            self.maximum_validity_seconds,
            self.source_trust_pin.pin_digest,
        )

    def _connect(self) -> sqlite3.Connection:
        try:
            db = sqlite3.connect(
                self.database,
                timeout=self.timeout,
                isolation_level=None,
            )
            db.row_factory = sqlite3.Row
            db.execute(f"PRAGMA busy_timeout={max(1, int(self.timeout * 1000))}")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            return db
        except sqlite3.Error as exc:
            raise TrustedTimeIssuerUnavailable("TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE") from exc

    def _initialize_database(self) -> None:
        db = self._connect()
        try:
            mode = str(db.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
            if mode != "wal":
                raise TrustedTimeIssuerUnavailable("TRUSTED_TIME_ISSUER_WAL_REQUIRED")
            db.execute("BEGIN IMMEDIATE")
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            if version == 1:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_LEGACY_SCHEMA_V1_REQUIRES_EXPLICIT_REBOOTSTRAP"
                )
            if version not in (0, 2):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_SCHEMA_VERSION_UNSUPPORTED"
                )
            db.execute(
                """CREATE TABLE IF NOT EXISTS trusted_time_issuer_config(
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    authority_id TEXT NOT NULL,
                    authority_epoch INTEGER NOT NULL,
                    cluster_id TEXT NOT NULL,
                    key_id TEXT NOT NULL,
                    trust_revision INTEGER NOT NULL,
                    public_key_sha256 TEXT NOT NULL,
                    allowed_source_ids_json BLOB NOT NULL,
                    allowed_quality_levels_json BLOB NOT NULL,
                    maximum_validity_seconds INTEGER NOT NULL,
                    source_trust_pin_sha256 TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS trusted_time_issuer_events(
                    sequence INTEGER PRIMARY KEY CHECK(sequence>=1),
                    request_id TEXT NOT NULL UNIQUE,
                    nonce TEXT NOT NULL UNIQUE,
                    request_digest TEXT NOT NULL,
                    event_json BLOB NOT NULL,
                    event_digest TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS trusted_time_issuer_head(
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    sequence INTEGER NOT NULL CHECK(sequence>=0),
                    event_digest TEXT NOT NULL,
                    source_sequence INTEGER NOT NULL CHECK(source_sequence>=0),
                    source_attestation_digest TEXT NOT NULL
                )"""
            )
            db.execute(
                """INSERT OR IGNORE INTO trusted_time_issuer_head
                (singleton,sequence,event_digest,source_sequence,source_attestation_digest)
                VALUES(1,0,?,?,?)""",
                (_ZERO_DIGEST, 0, _ZERO_DIGEST),
            )
            if version == 0:
                db.execute("PRAGMA user_version=2")
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustedTimeIssuerUnavailable("TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _assert_configuration(self, db: sqlite3.Connection) -> None:
        row = db.execute(
            "SELECT * FROM trusted_time_issuer_config WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise TrustedTimeIssuerIntegrityError("TRUSTED_TIME_ISSUER_CONFIG_MISSING")
        actual = (
            str(row["authority_id"]),
            int(row["authority_epoch"]),
            str(row["cluster_id"]),
            str(row["key_id"]),
            int(row["trust_revision"]),
            str(row["public_key_sha256"]),
            bytes(row["allowed_source_ids_json"]),
            bytes(row["allowed_quality_levels_json"]),
            int(row["maximum_validity_seconds"]),
            str(row["source_trust_pin_sha256"]),
        )
        if actual != self._configuration():
            raise TrustedTimeIssuerIntegrityError("TRUSTED_TIME_ISSUER_CONFIG_PIN_MISMATCH")

    def _initialize_configuration_and_validate(self) -> None:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM trusted_time_issuer_config WHERE singleton=1"
            ).fetchone()
            if row is None:
                event_count = int(
                    db.execute("SELECT COUNT(*) FROM trusted_time_issuer_events").fetchone()[0]
                )
                head = db.execute(
                    "SELECT sequence,event_digest,source_sequence,source_attestation_digest FROM trusted_time_issuer_head WHERE singleton=1"
                ).fetchone()
                if (
                    event_count or head is None or int(head["sequence"]) != 0
                    or int(head["source_sequence"]) != 0
                    or str(head["source_attestation_digest"]) != _ZERO_DIGEST
                ):
                    raise TrustedTimeIssuerIntegrityError(
                        "TRUSTED_TIME_ISSUER_CONFIG_MISSING_WITH_EXISTING_STATE"
                    )
                db.execute(
                    """INSERT INTO trusted_time_issuer_config(
                        singleton,authority_id,authority_epoch,cluster_id,key_id,
                        trust_revision,public_key_sha256,allowed_source_ids_json,
                        allowed_quality_levels_json,maximum_validity_seconds,
                        source_trust_pin_sha256
                    ) VALUES(1,?,?,?,?,?,?,?,?,?,?)""",
                    self._configuration(),
                )
            else:
                self._assert_configuration(db)
            self._refresh_and_validate_history(db)
            db.execute("COMMIT")
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustedTimeIssuerUnavailable("TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def _make_source_challenge(
        self, challenge: TrustedTimeChallenge
    ) -> TrustedUtcSourceChallenge:
        return create_trusted_utc_source_challenge(
            trust_pin=self.source_trust_pin,
            issuer_id=self.authority_id,
            issuer_epoch=self.authority_epoch,
            issuer_cluster_id=self.cluster_id,
            issuer_key_id=self.key_id,
            issuer_trust_revision=self.trust_revision,
            client_request_id=challenge.request_id,
            client_nonce=challenge.nonce,
            system_id=challenge.system_id,
            environment=challenge.environment,
            audience=challenge.audience,
            maximum_validity_seconds=challenge.maximum_validity_seconds,
        )

    def _normalise_source_evidence(
        self,
        value: Mapping[str, Any],
        challenge: TrustedTimeChallenge,
        source_challenge: TrustedUtcSourceChallenge,
    ) -> VerifiedTrustedUtcSourceEvidence:
        if not isinstance(value, Mapping):
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_SIGNED_ATTESTATION_REQUIRED"
            )
        if source_challenge.source_id != self.source_trust_pin.source_id:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_CHALLENGE_SOURCE_ID_MISMATCH"
            )
        if (
            source_challenge.issuer_id,
            source_challenge.issuer_epoch,
            source_challenge.issuer_cluster_id,
            source_challenge.issuer_key_id,
            source_challenge.issuer_trust_revision,
            source_challenge.client_request_id,
            source_challenge.client_nonce,
            source_challenge.system_id,
            source_challenge.environment,
            source_challenge.audience,
            source_challenge.maximum_validity_seconds,
        ) != (
            self.authority_id,
            self.authority_epoch,
            self.cluster_id,
            self.key_id,
            self.trust_revision,
            challenge.request_id,
            challenge.nonce,
            challenge.system_id,
            challenge.environment,
            challenge.audience,
            challenge.maximum_validity_seconds,
        ):
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_CHALLENGE_CLIENT_BINDING_INVALID"
            )
        try:
            verified = verify_trusted_utc_source_attestation(
                value,
                self.source_trust_pin,
                source_challenge,
                allowed_quality_levels=self.allowed_quality_levels,
            )
        except TrustedUtcSourceAttestationError as exc:
            raise TrustedTimeIssuerIntegrityError(
                f"TRUSTED_UTC_SOURCE_ATTESTATION_INVALID:{exc}"
            ) from exc
        if verified.source_id not in self.allowed_source_ids:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_NOT_ALLOWLISTED"
            )
        return verified

    def _effective_source_valid_until(
        self,
        source: VerifiedTrustedUtcSourceEvidence,
        challenge: TrustedTimeChallenge,
    ) -> str:
        trusted = _parse_utc(source.trusted_now_utc, "trusted_now_utc")
        source_valid_until = _parse_utc(source.valid_until_utc, "valid_until_utc")
        maximum_window = min(
            self.maximum_validity_seconds,
            challenge.maximum_validity_seconds,
        )
        if source_valid_until <= trusted:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_EVIDENCE_EXPIRED"
            )
        effective = min(
            source_valid_until,
            trusted + timedelta(seconds=maximum_window),
        )
        if effective <= trusted:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_UTC_SOURCE_VALIDITY_WINDOW_INVALID"
            )
        return effective.strftime("%Y-%m-%dT%H:%M:%SZ")

    def _verify_persisted_source_and_response(
        self,
        challenge: TrustedTimeChallenge,
        source_challenge_value: Mapping[str, Any],
        source_attestation: Mapping[str, Any],
        response: Mapping[str, Any],
        expected_sequence: int,
    ) -> VerifiedTrustedUtcSourceEvidence:
        try:
            source_challenge = TrustedUtcSourceChallenge.from_wire(
                source_challenge_value
            )
        except TrustedUtcSourceAttestationError as exc:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_TIME_ISSUER_PERSISTED_SOURCE_CHALLENGE_INVALID"
            ) from exc
        source_evidence = self._normalise_source_evidence(
            source_attestation, challenge, source_challenge
        )
        expected_valid_until = self._effective_source_valid_until(
            source_evidence, challenge
        )
        if (
            response.get("trusted_now_utc") != source_evidence.trusted_now_utc
            or response.get("valid_until_utc") != expected_valid_until
        ):
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_TIME_ISSUER_RESPONSE_SOURCE_BINDING_INVALID"
            )
        verifier = TrustedTimeEvidenceVerifier(
            self.trust_pin,
            expected_scope={
                "system_id": challenge.system_id,
                "environment": challenge.environment,
            },
            maximum_validity_seconds=self.maximum_validity_seconds,
        )
        try:
            verified = verifier.verify(response, challenge)
        except TrustedTimeEvidenceIntegrityError as exc:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_TIME_ISSUER_PERSISTED_RESPONSE_INVALID"
            ) from exc
        if verified.sequence != expected_sequence:
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_TIME_ISSUER_SEQUENCE_BINDING_INVALID"
            )
        return source_evidence

    def _refresh_and_validate_history(
        self, db: sqlite3.Connection
    ) -> tuple[int, str]:
        rows = db.execute(
            "SELECT * FROM trusted_time_issuer_events ORDER BY sequence"
        ).fetchall()
        previous_event_digest = _ZERO_DIGEST
        previous_source_sequence = 0
        previous_source_attestation_digest = _ZERO_DIGEST
        requests: set[str] = set()
        client_nonces: set[str] = set()
        source_request_ids: set[str] = set()
        source_nonces: set[str] = set()

        for expected_sequence, row in enumerate(rows, 1):
            event_raw = bytes(row["event_json"])
            event = _decode_canonical_object(
                event_raw, "trusted time issuer event"
            )
            expected_fields = {
                "sequence", "request_id", "nonce", "request_digest",
                "challenge", "source_challenge", "source_sequence",
                "source_attestation", "source_attestation_digest", "response",
                "previous_source_attestation_digest", "previous_event_digest",
            }
            if set(event) != expected_fields:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_EVENT_FIELDS_MISMATCH"
                )
            if (
                int(row["sequence"]) != expected_sequence
                or event["sequence"] != expected_sequence
                or str(row["request_id"]) != event["request_id"]
                or str(row["nonce"]) != event["nonce"]
                or str(row["request_digest"]) != event["request_digest"]
                or event["previous_event_digest"] != previous_event_digest
                or event["previous_source_attestation_digest"]
                    != previous_source_attestation_digest
            ):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_EVENT_CHAIN_INVALID"
                )

            event_digest = hashlib.sha256(
                _EVENT_DOMAIN + _canonical(event)
            ).hexdigest()
            if str(row["event_digest"]) != event_digest:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_EVENT_DIGEST_MISMATCH"
                )

            challenge = _challenge_from_wire(event["challenge"])
            request_digest = _request_digest(challenge)
            if (
                event["request_id"] != challenge.request_id
                or event["nonce"] != challenge.nonce
                or event["request_digest"] != request_digest
                or challenge.request_id in requests
                or challenge.nonce in client_nonces
            ):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_EVENT_REQUEST_BINDING_INVALID"
                )
            if (
                not isinstance(event["source_challenge"], Mapping)
                or not isinstance(event["source_attestation"], Mapping)
                or not isinstance(event["response"], Mapping)
            ):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_EVENT_EVIDENCE_INVALID"
                )
            try:
                source_challenge = TrustedUtcSourceChallenge.from_wire(
                    event["source_challenge"]
                )
            except TrustedUtcSourceAttestationError as exc:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_PERSISTED_SOURCE_CHALLENGE_INVALID"
                ) from exc
            if (
                source_challenge.source_request_id in source_request_ids
                or source_challenge.source_nonce in source_nonces
            ):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_SOURCE_CHALLENGE_REUSED"
                )

            verified_source = self._verify_persisted_source_and_response(
                challenge,
                event["source_challenge"],
                event["source_attestation"],
                event["response"],
                expected_sequence,
            )
            if (
                event["source_sequence"] != verified_source.source_sequence
                or verified_source.source_sequence <= previous_source_sequence
            ):
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_SOURCE_SEQUENCE_NOT_MONOTONIC"
                )
            if event["source_attestation_digest"] != verified_source.evidence_digest:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_SOURCE_ATTESTATION_DIGEST_MISMATCH"
                )

            requests.add(challenge.request_id)
            client_nonces.add(challenge.nonce)
            source_request_ids.add(source_challenge.source_request_id)
            source_nonces.add(source_challenge.source_nonce)
            previous_event_digest = event_digest
            previous_source_sequence = verified_source.source_sequence
            previous_source_attestation_digest = verified_source.evidence_digest

        head = db.execute(
            """SELECT sequence,event_digest,source_sequence,source_attestation_digest
            FROM trusted_time_issuer_head WHERE singleton=1"""
        ).fetchone()
        if (
            head is None
            or int(head["sequence"]) != len(rows)
            or str(head["event_digest"]) != previous_event_digest
            or int(head["source_sequence"]) != previous_source_sequence
            or str(head["source_attestation_digest"])
                != previous_source_attestation_digest
        ):
            raise TrustedTimeIssuerIntegrityError(
                "TRUSTED_TIME_ISSUER_HEAD_OR_SOURCE_SEQUENCE_MISMATCH"
            )
        return previous_source_sequence, previous_source_attestation_digest

    def _existing_response(
        self,
        db: sqlite3.Connection,
        challenge: TrustedTimeChallenge,
        request_digest: str,
    ) -> dict[str, Any] | None:
        request = db.execute(
            "SELECT request_digest,event_json FROM trusted_time_issuer_events WHERE request_id=?",
            (challenge.request_id,),
        ).fetchone()
        if request is not None:
            if str(request["request_digest"]) != request_digest:
                raise TrustedTimeIssuerConflict("TRUSTED_TIME_ISSUER_REQUEST_ID_REUSE")
            event = _decode_canonical_object(
                bytes(request["event_json"]), "trusted time issuer event"
            )
            return dict(event["response"])
        nonce = db.execute(
            "SELECT request_id FROM trusted_time_issuer_events WHERE nonce=?",
            (challenge.nonce,),
        ).fetchone()
        if nonce is not None:
            raise TrustedTimeIssuerConflict("TRUSTED_TIME_ISSUER_NONCE_REUSE")
        return None

    def get_time_evidence(self, challenge_value: Mapping[str, Any]) -> dict[str, Any]:
        """Issue or exactly replay a response backed by a pinned source attestation."""
        challenge = _challenge_from_wire(challenge_value)
        challenge_wire = challenge.to_wire()
        request_digest = _request_digest(challenge)

        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN IMMEDIATE")
                self._assert_configuration(db)
                self._refresh_and_validate_history(db)
                existing = self._existing_response(db, challenge, request_digest)
                db.execute("COMMIT")
                if existing is not None:
                    return existing
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise TrustedTimeIssuerUnavailable(
                    "TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE"
                ) from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()

        source_challenge = self._make_source_challenge(challenge)
        source_challenge_wire = source_challenge.to_wire()
        try:
            raw_source_attestation = self.trusted_utc_source.get_trusted_time(
                source_challenge_wire
            )
        except Exception as exc:
            raise TrustedTimeIssuerUnavailable(
                "TRUSTED_UTC_SOURCE_UNAVAILABLE"
            ) from exc
        source_evidence = self._normalise_source_evidence(
            raw_source_attestation, challenge, source_challenge
        )
        source_valid_until = self._effective_source_valid_until(
            source_evidence, challenge
        )

        with self._lock:
            db = self._connect()
            try:
                db.execute("BEGIN IMMEDIATE")
                self._assert_configuration(db)
                previous_source_sequence, previous_source_attestation_digest = (
                    self._refresh_and_validate_history(db)
                )
                existing = self._existing_response(db, challenge, request_digest)
                if existing is not None:
                    db.execute("COMMIT")
                    return existing

                if source_evidence.source_sequence <= previous_source_sequence:
                    raise TrustedTimeIssuerConflict(
                        "TRUSTED_UTC_SOURCE_SEQUENCE_DUPLICATE_OR_REGRESSED"
                    )

                head = db.execute(
                    """SELECT sequence,event_digest,source_sequence,source_attestation_digest
                    FROM trusted_time_issuer_head WHERE singleton=1"""
                ).fetchone()
                if head is None:
                    raise TrustedTimeIssuerIntegrityError(
                        "TRUSTED_TIME_ISSUER_HEAD_MISSING"
                    )
                sequence = int(head["sequence"]) + 1
                body = {
                    "format": _EVIDENCE_FORMAT,
                    "authority_id": self.authority_id,
                    "authority_epoch": self.authority_epoch,
                    "cluster_id": self.cluster_id,
                    "key_id": self.key_id,
                    "trust_revision": self.trust_revision,
                    "request_id": challenge.request_id,
                    "nonce": challenge.nonce,
                    "system_id": challenge.system_id,
                    "environment": challenge.environment,
                    "audience": challenge.audience,
                    "trusted_now_utc": source_evidence.trusted_now_utc,
                    "valid_until_utc": source_valid_until,
                    "sequence": sequence,
                }
                signature = self.signing_key.sign(_signature_input(body))
                response = {
                    **body,
                    "signature_base64": base64.b64encode(signature).decode("ascii"),
                }

                verified_source = self._verify_persisted_source_and_response(
                    challenge,
                    source_challenge_wire,
                    raw_source_attestation,
                    response,
                    sequence,
                )
                source_attestation_digest = verified_source.evidence_digest
                event = {
                    "sequence": sequence,
                    "request_id": challenge.request_id,
                    "nonce": challenge.nonce,
                    "request_digest": request_digest,
                    "challenge": challenge_wire,
                    "source_challenge": source_challenge_wire,
                    "source_sequence": verified_source.source_sequence,
                    "source_attestation": dict(raw_source_attestation),
                    "source_attestation_digest": source_attestation_digest,
                    "response": response,
                    "previous_source_attestation_digest": previous_source_attestation_digest,
                    "previous_event_digest": str(head["event_digest"]),
                }
                event_digest = hashlib.sha256(
                    _EVENT_DOMAIN + _canonical(event)
                ).hexdigest()
                db.execute(
                    """INSERT INTO trusted_time_issuer_events(
                        sequence,request_id,nonce,request_digest,event_json,event_digest
                    ) VALUES(?,?,?,?,?,?)""",
                    (
                        sequence,
                        challenge.request_id,
                        challenge.nonce,
                        request_digest,
                        _canonical(event),
                        event_digest,
                    ),
                )
                db.execute(
                    """UPDATE trusted_time_issuer_head
                    SET sequence=?,event_digest=?,source_sequence=?,source_attestation_digest=?
                    WHERE singleton=1""",
                    (
                        sequence,
                        event_digest,
                        verified_source.source_sequence,
                        source_attestation_digest,
                    ),
                )
                db.execute("COMMIT")
                return response
            except sqlite3.IntegrityError as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise TrustedTimeIssuerConflict(
                    "TRUSTED_TIME_ISSUER_REQUEST_OR_NONCE_CONFLICT"
                ) from exc
            except sqlite3.Error as exc:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise TrustedTimeIssuerUnavailable(
                    "TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE"
                ) from exc
            except Exception:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
            finally:
                db.close()

    def get_sequence_for_test_only(self) -> int:
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            self._refresh_and_validate_history(db)
            row = db.execute(
                "SELECT sequence FROM trusted_time_issuer_head WHERE singleton=1"
            ).fetchone()
            db.execute("COMMIT")
            return int(row["sequence"])
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustedTimeIssuerUnavailable("TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE") from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()


    def get_source_sequence_for_test_only(self) -> int:
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            self._refresh_and_validate_history(db)
            row = db.execute(
                "SELECT source_sequence FROM trusted_time_issuer_head WHERE singleton=1"
            ).fetchone()
            db.execute("COMMIT")
            return int(row["source_sequence"])
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustedTimeIssuerUnavailable(
                "TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE"
            ) from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()


    def get_authenticated_checkpoint(self) -> dict[str, Any]:
        """Return the fully re-verified issuer/source head for an external checkpoint witness.

        Digests and identity fields are derived from the pinned configuration and
        the latest persisted event after the complete history has been validated.
        No private signing material or unverified database head is exposed.
        """
        db = self._connect()
        try:
            db.execute("BEGIN")
            self._assert_configuration(db)
            self._refresh_and_validate_history(db)
            head = db.execute(
                """SELECT sequence,event_digest,source_sequence,source_attestation_digest
                FROM trusted_time_issuer_head WHERE singleton=1"""
            ).fetchone()
            if head is None:
                raise TrustedTimeIssuerIntegrityError(
                    "TRUSTED_TIME_ISSUER_HEAD_MISSING"
                )
            issuer_sequence = int(head["sequence"])
            if issuer_sequence:
                latest = db.execute(
                    "SELECT event_json FROM trusted_time_issuer_events WHERE sequence=?",
                    (issuer_sequence,),
                ).fetchone()
                if latest is None:
                    raise TrustedTimeIssuerIntegrityError(
                        "TRUSTED_TIME_ISSUER_LATEST_EVENT_MISSING"
                    )
                event = _decode_canonical_object(
                    bytes(latest["event_json"]), "trusted time issuer event"
                )
                issuer_previous_event_digest = str(event["previous_event_digest"])
                source_previous_attestation_digest = str(
                    event["previous_source_attestation_digest"]
                )
            else:
                issuer_previous_event_digest = _ZERO_DIGEST
                source_previous_attestation_digest = _ZERO_DIGEST
            result = {
                "authority_id": self.authority_id,
                "authority_epoch": self.authority_epoch,
                "cluster_id": self.cluster_id,
                "key_id": self.key_id,
                "trust_revision": self.trust_revision,
                "issuer_public_key_sha256": hashlib.sha256(
                    self.trust_pin.public_key
                ).hexdigest(),
                "source_id": self.source_trust_pin.source_id,
                "source_authority_id": self.source_trust_pin.authority_id,
                "source_authority_epoch": self.source_trust_pin.authority_epoch,
                "source_cluster_id": self.source_trust_pin.cluster_id,
                "source_key_id": self.source_trust_pin.key_id,
                "source_trust_revision": self.source_trust_pin.trust_revision,
                "source_public_key_sha256": self.source_trust_pin.public_key_sha256,
                "source_pin_sha256": self.source_trust_pin.pin_digest,
                "issuer_sequence": issuer_sequence,
                "issuer_event_digest": str(head["event_digest"]),
                "issuer_previous_event_digest": issuer_previous_event_digest,
                "source_sequence": int(head["source_sequence"]),
                "source_attestation_digest": str(
                    head["source_attestation_digest"]
                ),
                "source_previous_attestation_digest": (
                    source_previous_attestation_digest
                ),
            }
            db.execute("COMMIT")
            return result
        except sqlite3.Error as exc:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise TrustedTimeIssuerUnavailable(
                "TRUSTED_TIME_ISSUER_SQLITE_UNAVAILABLE"
            ) from exc
        except Exception:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()


__all__ = [
    "SQLiteTrustedTimeEvidenceIssuer",
    "TrustedTimeIssuerConflict",
    "TrustedTimeIssuerError",
    "TrustedTimeIssuerIntegrityError",
    "TrustedTimeIssuerUnavailable",
    "TrustedUtcSource",
    "VerifiedTrustedUtcSourceEvidence",
    "TrustedUtcSourceTrustPin",
    "TrustedUtcSourceChallenge",
]

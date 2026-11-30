#!/usr/bin/env python3
"""Etcd-native Provider Grant Floor reference state machine.

This module is intentionally limited to an isolated migration namespace and a
single-process Etcd contract fake in tests. It is not the production Unified
schema-v2 authority, a production witness, or evidence of Raft/quorum behavior.
Every business mutation writes scope/operation/trust/meta/event in one KV Txn.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass
from typing import Any, Mapping

from scripts.spare_parts_provider_authority_store import (
    AuthorityStoreCompare,
    AuthorityStoreEntry,
    AuthorityStoreGet,
    AuthorityStoreOutcomeUnknownError,
    AuthorityStorePut,
    CoordinatorAuthorityStore,
)
from scripts.spare_parts_provider_grant_floor import (
    MAX_SQLITE_INTEGER,
    ProviderGrantFloorConflict,
    ProviderGrantFloorError,
    ProviderGrantFloorOperation,
    ProviderGrantFloorReservation,
    ProviderGrantFloorRevisionRegression,
    ProviderGrantFloorSnapshot,
    ProviderGrantScopeKey,
    SQLiteProviderGrantFloorAuthority,
    _DIGEST_RE,
    _ID_RE,
)
from scripts.spare_parts_provider_grant_floor_witness_attestation import (
    WitnessAttestationTrustKey,
)
from scripts.spare_parts_provider_grant_receipt import (
    ProviderGrantReceiptError,
    ProviderReceiptTrustKey,
    canonical_receipt_json,
    parse_receipt_envelope,
    verify_provider_grant_receipt,
)

_SCHEMA_VERSION = 1
_ZERO_ROOT = "0" * 64
_EVENT_DOMAIN = b"cnc-provider-grant-floor-event-v1\x00"
_KEY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_MAX_VALUE_BYTES = 256 * 1024


class EtcdProviderGrantFloorError(ProviderGrantFloorError):
    """Base error for the isolated Etcd-native Floor reference."""


class EtcdProviderGrantFloorCorruption(EtcdProviderGrantFloorError):
    """An identity, canonical encoding, meta, or event-chain invariant failed."""


class EtcdProviderGrantFloorConflict(ProviderGrantFloorConflict):
    """A scope revision, identity, trust-key or operation CAS conflict."""


@dataclass(frozen=True)
class EtcdProviderGrantFloorEvent:
    sequence: int
    event_type: str
    authority_revision: int
    trust_revision: int
    operation_id: str | None
    scope_key_sha256: str | None
    subject_key_sha256: str | None
    previous_root_sha256: str
    root_sha256: str
    payload_sha256: str


class _Row(dict):
    """Small sqlite.Row-compatible mapping used only by the command verifier."""

    def fetchone(self):
        return self


class _CoordinatorTrustLookup:
    """Supplies the exact trust record whose value will be compared at commit."""

    def __init__(self, trust_row: Mapping[str, Any]):
        self.trust_row = dict(trust_row)

    def execute(self, sql: str, params: tuple[str, str]):
        if "provider_grant_floor_coordinator_keys" not in sql:
            raise EtcdProviderGrantFloorError("unsupported verifier trust lookup")
        issuer_id, key_id = params
        if (
            self.trust_row.get("issuer_id") != issuer_id
            or self.trust_row.get("key_id") != key_id
        ):
            raise EtcdProviderGrantFloorCorruption(
                "Coordinator trust value identity does not match its hashed key path"
            )
        return _Row(dict(self.trust_row))


class EtcdProviderGrantFloorAuthority:
    """Strict signed-command / signed-receipt Floor over an Etcd KV/Txn port.

    Args:
        store: EtcdV3CoordinatorAuthorityStore or another CoordinatorAuthorityStore
            implementation that provides linearizable_get and atomic transact.
        coordinator_namespace: one isolated migration namespace of the form
            /cnc/migration/isolated/{single-id}/.
        bootstrap: explicit authorization to initialize an empty Floor prefix.
            Existing prefixes are never automatically adopted.
    """

    def __init__(
        self,
        store: CoordinatorAuthorityStore,
        *,
        coordinator_namespace: str,
        bootstrap: bool = False,
        max_transaction_operations: int = 24,
        max_transaction_bytes: int = 192 * 1024,
        witness_store: Any | None = None,
        require_witness: bool = False,
        bootstrap_witness: bool = False,
        require_signed_witness_attestations: bool = False,
        witness_attestation_trust_key: WitnessAttestationTrustKey | None = None,
    ) -> None:
        if not callable(getattr(store, "linearizable_get", None)) or not callable(
            getattr(store, "transact", None)
        ):
            raise EtcdProviderGrantFloorError(
                "store must implement linearizable_get and atomic transact"
            )
        try:
            SQLiteProviderGrantFloorAuthority._namespace(coordinator_namespace)
        except ProviderGrantFloorError as exc:
            raise EtcdProviderGrantFloorError(str(exc)) from exc
        self.store = store
        self.coordinator_namespace = coordinator_namespace
        self.prefix = (
            coordinator_namespace.rstrip("/")
            + "/provider-grant-floor/v1/"
        ).encode("ascii")
        if (
            not isinstance(max_transaction_operations, int)
            or isinstance(max_transaction_operations, bool)
            or max_transaction_operations < 6
        ):
            raise EtcdProviderGrantFloorError("transaction operation budget must be >= 6")
        if (
            not isinstance(max_transaction_bytes, int)
            or isinstance(max_transaction_bytes, bool)
            or max_transaction_bytes < 4096
        ):
            raise EtcdProviderGrantFloorError("transaction byte budget must be >= 4096")
        self.max_transaction_operations = max_transaction_operations
        self.max_transaction_bytes = max_transaction_bytes
        self.meta_key = self.prefix + b"meta/state"
        if bootstrap:
            self._bootstrap_empty_prefix()
        initial_meta, _ = self._read_meta()
        if require_witness and witness_store is None:
            raise EtcdProviderGrantFloorError(
                "require_witness=True requires an independent Witness authority"
            )
        if not isinstance(require_signed_witness_attestations, bool):
            raise EtcdProviderGrantFloorError("require_signed_witness_attestations must be boolean")
        if require_signed_witness_attestations:
            if not require_witness or witness_store is None:
                raise EtcdProviderGrantFloorError(
                    "signed Witness attestations require strict Witness mode"
                )
            if not isinstance(witness_attestation_trust_key, WitnessAttestationTrustKey):
                raise EtcdProviderGrantFloorError(
                    "signed Witness mode requires an out-of-band WitnessAttestationTrustKey"
                )
            if not getattr(witness_store, "attestation_signer_enabled", False):
                raise EtcdProviderGrantFloorError(
                    "strict signed Witness mode refuses an unsigned local Witness authority"
                )
            signer_identity = witness_store.attestation_signer_identity
            if signer_identity is None or (
                signer_identity["witness_id"] != witness_attestation_trust_key.witness_id
                or signer_identity["key_id"] != witness_attestation_trust_key.key_id
                or signer_identity["public_key_sha256"] != witness_attestation_trust_key.public_key_sha256
                or signer_identity["trust_revision"] != witness_attestation_trust_key.trust_revision
            ):
                raise EtcdProviderGrantFloorError(
                    "out-of-band Witness trust key does not match the SQLite-pinned signer identity"
                )
        if bootstrap_witness:
            if witness_store is None:
                raise EtcdProviderGrantFloorError(
                    "bootstrap_witness requires an explicitly supplied Witness authority"
                )
            if (
                initial_meta.get("event_sequence") != 0
                or initial_meta.get("state_root_sha256") != _ZERO_ROOT
                or initial_meta.get("pending_witness_intent") is not None
            ):
                raise EtcdProviderGrantFloorConflict(
                    "Witness bootstrap is allowed only alongside a brand-new empty Etcd Floor"
                )
            witness_store.bootstrap_namespace(coordinator_namespace)
        self.witness_protocol = None
        if witness_store is not None:
            from scripts.spare_parts_provider_grant_floor_witness import (
                EtcdProviderGrantFloorWitnessProtocol,
            )
            head = witness_store.get_head(coordinator_namespace)
            descriptor = initial_meta.get("pending_witness_intent")
            if descriptor is None:
                if head.pending_intent_id is None:
                    if (
                        head.head_sequence != initial_meta["event_sequence"]
                        or head.head_root_sha256 != initial_meta["state_root_sha256"]
                        or initial_meta["last_witnessed_sequence"] != initial_meta["event_sequence"]
                        or initial_meta["last_witnessed_root_sha256"] != initial_meta["state_root_sha256"]
                    ):
                        raise EtcdProviderGrantFloorConflict(
                            "Etcd Floor and durable Witness heads do not match; automatic adoption is forbidden"
                        )
                else:
                    pending_record = witness_store.get_intent(
                        coordinator_namespace, head.pending_intent_id
                    )
                    if pending_record is None:
                        raise EtcdProviderGrantFloorConflict(
                            "Witness namespace head references a missing intent record"
                        )
                    pending_intent = pending_record.intent
                    if pending_record.status == "PREPARED":
                        if (
                            head.head_sequence != pending_intent.previous_sequence
                            or head.head_root_sha256 != pending_intent.previous_root_sha256
                            or initial_meta["event_sequence"] != pending_intent.previous_sequence
                            or initial_meta["state_root_sha256"] != pending_intent.previous_root_sha256
                            or initial_meta["last_witnessed_sequence"] != pending_intent.previous_sequence
                            or initial_meta["last_witnessed_root_sha256"] != pending_intent.previous_root_sha256
                        ):
                            raise EtcdProviderGrantFloorConflict(
                                "PREPARED Witness intent does not match Etcd's unchanged previous head"
                            )
                    elif pending_record.status == "COMMITTED":
                        if (
                            head.head_sequence != pending_intent.next_sequence
                            or head.head_root_sha256 != pending_intent.next_root_sha256
                            or initial_meta["event_sequence"] != pending_intent.next_sequence
                            or initial_meta["state_root_sha256"] != pending_intent.next_root_sha256
                            or initial_meta["last_witnessed_sequence"] != pending_intent.next_sequence
                            or initial_meta["last_witnessed_root_sha256"] != pending_intent.next_root_sha256
                        ):
                            raise EtcdProviderGrantFloorConflict(
                                "COMMITTED Witness cleanup state does not match Etcd FINALIZE head"
                            )
                    else:
                        raise EtcdProviderGrantFloorConflict(
                            "Witness pending head has an invalid lifecycle state"
                        )
            else:
                if not isinstance(descriptor, dict) or not isinstance(descriptor.get("intent_id"), str):
                    raise EtcdProviderGrantFloorConflict("Etcd pending Witness descriptor is malformed")
                pending_record = witness_store.get_intent(
                    coordinator_namespace, descriptor["intent_id"]
                )
                if pending_record is None:
                    raise EtcdProviderGrantFloorConflict(
                        "Etcd pending intent has no durable Witness record"
                    )
                pending_intent = pending_record.intent
                expected_descriptor = {
                    "intent_id": pending_intent.intent_id,
                    "intent_sha256": pending_intent.intent_sha256,
                    "previous_sequence": pending_intent.previous_sequence,
                    "previous_root_sha256": pending_intent.previous_root_sha256,
                    "next_sequence": pending_intent.next_sequence,
                    "next_root_sha256": pending_intent.next_root_sha256,
                    "operation_id": pending_intent.operation_id,
                    "command_digest_sha256": pending_intent.command_digest_sha256,
                    "event_sha256": pending_intent.event_sha256,
                    "protocol_version": pending_intent.protocol_version,
                }
                if descriptor != expected_descriptor or head.pending_intent_id != pending_intent.intent_id:
                    raise EtcdProviderGrantFloorConflict(
                        "Etcd pending intent descriptor and Witness record do not match"
                    )
                if pending_record.status == "PREPARED":
                    if (
                        head.head_sequence != pending_intent.previous_sequence
                        or head.head_root_sha256 != pending_intent.previous_root_sha256
                        or initial_meta["event_sequence"] not in {
                            pending_intent.previous_sequence, pending_intent.next_sequence
                        }
                        or initial_meta["state_root_sha256"] not in {
                            pending_intent.previous_root_sha256, pending_intent.next_root_sha256
                        }
                    ):
                        raise EtcdProviderGrantFloorConflict(
                            "PREPARED Witness record does not match Etcd pending/committed head"
                        )
                elif pending_record.status == "COMMITTED":
                    if (
                        head.head_sequence != pending_intent.next_sequence
                        or head.head_root_sha256 != pending_intent.next_root_sha256
                        or initial_meta["event_sequence"] != pending_intent.next_sequence
                        or initial_meta["state_root_sha256"] != pending_intent.next_root_sha256
                    ):
                        raise EtcdProviderGrantFloorConflict(
                            "COMMITTED Witness record does not match Etcd business COMMIT"
                        )
                else:
                    raise EtcdProviderGrantFloorConflict(
                        "Etcd pending intent references a non-pending Witness lifecycle state"
                    )
            self.witness_protocol = EtcdProviderGrantFloorWitnessProtocol(
                store,
                witness_store,
                namespace_id=coordinator_namespace,
                prefix=self.prefix,
                meta_key=self.meta_key,
                max_transaction_operations=max_transaction_operations,
                max_transaction_bytes=max_transaction_bytes,
                attestation_trust_key=witness_attestation_trust_key,
                require_signed_attestations=require_signed_witness_attestations,
            )
            if require_signed_witness_attestations:
                self.witness_protocol.verify_attestation_history()
        elif bootstrap_witness:
            raise EtcdProviderGrantFloorError("Witness bootstrap requested without a Witness store")

    @staticmethod
    def _canonical(value: Mapping[str, Any]) -> bytes:
        try:
            encoded = json.dumps(
                value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise EtcdProviderGrantFloorError("Etcd Floor value is not canonical JSON") from exc
        if len(encoded) > _MAX_VALUE_BYTES:
            raise EtcdProviderGrantFloorError("Etcd Floor value exceeds application byte budget")
        return encoded

    @staticmethod
    def _decode(value: bytes) -> dict[str, Any]:
        if not isinstance(value, bytes) or len(value) > _MAX_VALUE_BYTES:
            raise EtcdProviderGrantFloorCorruption("Etcd Floor value has invalid byte length")
        def unique_object(pairs):
            result = {}
            for name, item in pairs:
                if name in result:
                    raise ValueError("duplicate JSON key")
                result[name] = item
            return result
        def reject_constant(item):
            raise ValueError("non-finite JSON number")
        try:
            decoded = json.loads(
                value.decode("utf-8", errors="strict"),
                object_pairs_hook=unique_object,
                parse_constant=reject_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise EtcdProviderGrantFloorCorruption("Etcd Floor value is invalid JSON") from exc
        if not isinstance(decoded, dict) or EtcdProviderGrantFloorAuthority._canonical(decoded) != value:
            raise EtcdProviderGrantFloorCorruption("Etcd Floor value is not canonical JSON object")
        return decoded

    @staticmethod
    def _id(value: str, field: str) -> str:
        return SQLiteProviderGrantFloorAuthority._identifier(value, field)

    @staticmethod
    def _key_identity(key: ProviderGrantScopeKey) -> dict[str, str]:
        SQLiteProviderGrantFloorAuthority._key_tuple(key)
        return {
            "provider_id": key.provider_id,
            "tenant_id": key.tenant_id,
            "scope": key.scope,
        }

    @classmethod
    def _hash_identity(cls, value: Mapping[str, Any]) -> str:
        return hashlib.sha256(cls._canonical(value)).hexdigest()

    @classmethod
    def _scope_hash(cls, key: ProviderGrantScopeKey) -> str:
        return cls._hash_identity(cls._key_identity(key))

    def _key(self, *parts: str) -> bytes:
        return self.prefix + "/".join(parts).encode("ascii")

    def _scope_key(self, key: ProviderGrantScopeKey) -> bytes:
        return self._key("scopes", self._scope_hash(key))

    def _operation_key(self, operation_id: str) -> bytes:
        self._id(operation_id, "operation_id")
        digest = hashlib.sha256(operation_id.encode("utf-8")).hexdigest()
        return self._key("operations", digest)

    def _provider_key(self, provider_id: str, key_id: str) -> bytes:
        self._id(provider_id, "provider_id")
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            raise EtcdProviderGrantFloorError("Provider receipt key ID is invalid")
        provider_hash = hashlib.sha256(provider_id.encode("utf-8")).hexdigest()
        key_hash = hashlib.sha256(key_id.encode("utf-8")).hexdigest()
        return self._key("provider-keys", provider_hash, key_hash)

    def _coordinator_key(self, issuer_id: str, key_id: str) -> bytes:
        self._id(issuer_id, "Coordinator issuer_id")
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            raise EtcdProviderGrantFloorError("Coordinator command key ID is invalid")
        issuer_hash = hashlib.sha256(issuer_id.encode("utf-8")).hexdigest()
        key_hash = hashlib.sha256(key_id.encode("utf-8")).hexdigest()
        return self._key("coordinator-keys", issuer_hash, key_hash)

    def _event_key(self, sequence: int) -> bytes:
        return self._key("events", f"{sequence:020d}")

    def _get(self, key: bytes) -> tuple[AuthorityStoreEntry | None, int]:
        try:
            return self.store.linearizable_get(key)
        except Exception:
            raise

    def _bootstrap_empty_prefix(self) -> None:
        range_method = getattr(self.store, "linearizable_range", None)
        if not callable(range_method):
            raise EtcdProviderGrantFloorError(
                "explicit bootstrap requires linearizable_range to reject orphan prefix data"
            )
        current = range_method(self.prefix, range_end=self.prefix + b"\xff")
        if current.entries:
            raise EtcdProviderGrantFloorConflict(
                "Etcd Floor bootstrap requires a completely empty isolated prefix"
            )
        meta = {
            "schema_version": _SCHEMA_VERSION,
            "namespace_id": self.coordinator_namespace,
            "coordinator_command_auth_required": True,
            "authority_revision": 0,
            "trust_revision": 0,
            "event_sequence": 0,
            "state_root_sha256": _ZERO_ROOT,
            "pending_witness_intent": None,
            "last_witnessed_sequence": 0,
            "last_witnessed_root_sha256": _ZERO_ROOT,
        }
        result = self.store.transact(
            [AuthorityStoreCompare(self.meta_key, "VERSION", "EQUAL", 0)],
            [AuthorityStorePut(self.meta_key, self._canonical(meta))],
        )
        if not result.succeeded:
            entry, _ = self._get(self.meta_key)
            if entry is None or entry.value != self._canonical(meta):
                raise ProviderGrantFloorConflict("Etcd Floor bootstrap lost a concurrent race")
        else:
            entry, _ = self._get(self.meta_key)
            if entry is None or entry.value != self._canonical(meta):
                raise EtcdProviderGrantFloorCorruption("Etcd Floor bootstrap read-back mismatch")

    def _transactional_get(self, *keys: bytes) -> tuple[AuthorityStoreEntry | None, ...]:
        """Read exact keys from one linearizable Etcd transaction revision."""
        if not keys:
            return ()
        result = self.store.transact((), [AuthorityStoreGet(key) for key in keys])
        if not result.succeeded or len(result.reads) != len(keys):
            raise EtcdProviderGrantFloorCorruption(
                "Etcd transactional read returned an incomplete result"
            )
        return result.reads

    def _parse_meta_entry(
        self, entry: AuthorityStoreEntry | None
    ) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        if entry is None:
            raise EtcdProviderGrantFloorConflict(
                "Etcd Floor namespace is not bootstrapped; explicit empty-prefix bootstrap required"
            )
        meta = self._decode(entry.value)
        required = {
            "schema_version", "namespace_id", "coordinator_command_auth_required",
            "authority_revision", "trust_revision", "event_sequence",
            "state_root_sha256", "pending_witness_intent",
            "last_witnessed_sequence", "last_witnessed_root_sha256",
        }
        if set(meta) != required:
            raise EtcdProviderGrantFloorCorruption("Etcd Floor meta schema is not exact")
        if (
            meta["schema_version"] != _SCHEMA_VERSION
            or meta["namespace_id"] != self.coordinator_namespace
            or meta["coordinator_command_auth_required"] is not True
            or not isinstance(meta["authority_revision"], int)
            or isinstance(meta["authority_revision"], bool)
            or meta["authority_revision"] < 0
            or not isinstance(meta["trust_revision"], int)
            or isinstance(meta["trust_revision"], bool)
            or meta["trust_revision"] < 0
            or not isinstance(meta["event_sequence"], int)
            or isinstance(meta["event_sequence"], bool)
            or meta["event_sequence"] < 0
            or not isinstance(meta["state_root_sha256"], str)
            or not _DIGEST_RE.fullmatch(meta["state_root_sha256"])
            or not isinstance(meta["last_witnessed_sequence"], int)
            or not isinstance(meta["last_witnessed_root_sha256"], str)
        ):
            raise EtcdProviderGrantFloorCorruption("Etcd Floor meta identity or counters are invalid")
        return meta, entry

    def _read_meta(self) -> tuple[dict[str, Any], AuthorityStoreEntry]:
        entry, _ = self._get(self.meta_key)
        return self._parse_meta_entry(entry)

    def _validate_event_head(self, meta: Mapping[str, Any]) -> None:
        # Validate the full append-only chain before any new mutation. Checking
        # only the head would allow a tampered earlier event to be buried by a
        # later, otherwise well-formed event.
        sequence_limit = int(meta["event_sequence"])
        expected_root = _ZERO_ROOT
        for sequence in range(1, sequence_limit + 1):
            entry, _ = self._get(self._event_key(sequence))
            if entry is None:
                raise EtcdProviderGrantFloorCorruption(
                    f"Etcd Floor meta references missing event {sequence}"
                )
            event = self._decode(entry.value)
            stored_root = event.pop("root_sha256", None)
            if (
                event.get("sequence") != sequence
                or event.get("previous_root_sha256") != expected_root
                or stored_root != self._event_root(event)
            ):
                raise EtcdProviderGrantFloorCorruption(
                    f"Etcd Floor event chain failed at sequence {sequence}"
                )
            expected_root = stored_root
        if expected_root != meta["state_root_sha256"]:
            raise EtcdProviderGrantFloorCorruption(
                "Etcd Floor event-chain root does not match meta root"
            )

    @classmethod
    def _event_root(cls, event_without_root: Mapping[str, Any]) -> str:
        return hashlib.sha256(
            _EVENT_DOMAIN
            + bytes.fromhex(str(event_without_root["previous_root_sha256"]))
            + cls._canonical(event_without_root)
        ).hexdigest()

    def _commit(
        self,
        *,
        expected_meta_entry: AuthorityStoreEntry | None = None,
        event_type: str,
        puts: list[tuple[bytes, dict[str, Any]]],
        expected: list[tuple[bytes, AuthorityStoreEntry | None]],
        operation_id: str | None = None,
        key: ProviderGrantScopeKey | None = None,
        subject_key_sha256: str | None = None,
        trust_change: bool = False,
    ) -> dict[str, Any]:
        meta, meta_entry = self._read_meta()
        if expected_meta_entry is not None and meta_entry.value != expected_meta_entry.value:
            if self.witness_protocol is None or meta.get("pending_witness_intent") is None:
                raise ProviderGrantFloorConflict(
                    "Etcd Floor namespace meta changed during validation; reread and revalidate"
                )
        if meta.get("pending_witness_intent") is not None and self.witness_protocol is None:
            raise ProviderGrantFloorConflict(
                "Etcd Floor has a pending Witness intent; ordinary writes are blocked"
            )
        self._validate_event_head(meta)
        expected_map: dict[bytes, AuthorityStoreEntry | None] = {self.meta_key: meta_entry}
        for key_path, entry in expected:
            if key_path in expected_map:
                raise EtcdProviderGrantFloorError("duplicate transaction compare key")
            expected_map[key_path] = entry
        next_authority = int(meta["authority_revision"]) + 1
        next_trust = int(meta["trust_revision"]) + (1 if trust_change else 0)
        sequence = int(meta["event_sequence"]) + 1
        payload_hash = hashlib.sha256(
            b"".join(path + self._canonical(value) for path, value in sorted(puts))
        ).hexdigest()
        event = {
            "schema_version": _SCHEMA_VERSION,
            "sequence": sequence,
            "event_type": event_type,
            "authority_revision": next_authority,
            "trust_revision": next_trust,
            "operation_id": operation_id,
            "scope_key_sha256": self._scope_hash(key) if key is not None else None,
            "subject_key_sha256": subject_key_sha256,
            "previous_root_sha256": meta["state_root_sha256"],
            "payload_sha256": payload_hash,
        }
        next_root = self._event_root(event)
        event_value = dict(event)
        event_value["root_sha256"] = next_root
        next_meta = dict(meta)
        next_meta.update({
            "authority_revision": next_authority,
            "trust_revision": next_trust,
            "event_sequence": sequence,
            "state_root_sha256": next_root,
        })
        all_puts = list(puts) + [
            (self._event_key(sequence), event_value),
            (self.meta_key, next_meta),
        ]
        compare_list = []
        for path, old_entry in expected_map.items():
            if old_entry is None:
                compare_list.append(AuthorityStoreCompare(path, "VERSION", "EQUAL", 0))
            else:
                compare_list.append(
                    AuthorityStoreCompare(path, "VALUE", "EQUAL", old_entry.value)
                )
        compare_list.append(
            AuthorityStoreCompare(self._event_key(sequence), "VERSION", "EQUAL", 0)
        )
        success_puts = [
            AuthorityStorePut(path, self._canonical(value))
            for path, value in all_puts
        ]
        operation_count = len(compare_list) + len(success_puts)
        request_bytes = sum(len(c.key) + len(c.expected) if isinstance(c.expected, bytes) else len(c.key) + 16 for c in compare_list)
        request_bytes += sum(len(item.key) + len(item.value) for item in success_puts)
        if operation_count > self.max_transaction_operations or request_bytes > self.max_transaction_bytes:
            raise EtcdProviderGrantFloorError(
                "atomic Floor transaction exceeds configured compare/op/byte budget; refusing to split"
            )
        if self.witness_protocol is not None:
            from scripts.spare_parts_provider_grant_floor_witness import (
                ProviderGrantFloorWitnessIntent,
            )
            event_json = self._canonical(event).decode("utf-8")
            intent_id_material = {
                "namespace_id": self.coordinator_namespace,
                "sequence": sequence,
                "event_type": event_type,
                "operation_id": operation_id,
                "event_sha256": hashlib.sha256(event_json.encode("utf-8")).hexdigest(),
            }
            intent_id = "wi-" + hashlib.sha256(self._canonical(intent_id_material)).hexdigest()
            intent = ProviderGrantFloorWitnessIntent(
                namespace_id=self.coordinator_namespace,
                intent_id=intent_id,
                previous_sequence=int(meta["event_sequence"]),
                previous_root_sha256=meta["state_root_sha256"],
                next_sequence=sequence,
                next_root_sha256=next_root,
                operation_id=operation_id,
                command_digest_sha256=(
                    puts[1][1].get("command_digest")
                    if operation_id is not None and len(puts) > 1
                    else None
                ),
                event_json=event_json,
            )
            business_compares = [
                item for item in compare_list
                if item.key not in {self.meta_key, self._event_key(sequence)}
            ]
            business_puts = [
                AuthorityStorePut(path, self._canonical(value))
                for path, value in puts
            ]
            committed_meta = self.witness_protocol.commit_floor_transition(
                intent,
                previous_meta_entry=meta_entry,
                next_meta=next_meta,
                business_compares=business_compares,
                business_puts=business_puts,
                event_key=self._event_key(sequence),
                event_value=event_value,
            )
            return committed_meta
        try:
            result = self.store.transact(compare_list, success_puts)
        except AuthorityStoreOutcomeUnknownError as unknown:
            try:
                if self._exact_write_set(all_puts):
                    return next_meta
            except Exception as readback_error:
                # Preserve OUTCOME_UNKNOWN when exact reconciliation is unavailable.
                raise unknown from readback_error
            raise
        if not result.succeeded:
            raise ProviderGrantFloorConflict(
                "Etcd Floor transaction Compare failed; reread meta/scope/operation/trust and revalidate"
            )
        if not self._exact_write_set(all_puts):
            raise EtcdProviderGrantFloorCorruption(
                "successful Etcd Floor transaction failed exact read-back"
            )
        return next_meta

    def _exact_write_set(self, puts: list[tuple[bytes, dict[str, Any]]]) -> bool:
        for key_path, expected_value in puts:
            entry, _ = self._get(key_path)
            if entry is None or entry.value != self._canonical(expected_value):
                return False
        return True

    @staticmethod
    def _empty_scope(key: ProviderGrantScopeKey) -> dict[str, Any]:
        return {
            "provider_id": key.provider_id,
            "tenant_id": key.tenant_id,
            "scope": key.scope,
            "provider_generation_floor": 0,
            "coordinator_epoch_floor": 0,
            "coordinator_namespace": None,
            "leader_id": None,
            "native_lease_id": None,
            "lease_expires_at_unix": None,
            "state": "IDLE",
            "current_grant_id": None,
            "pending_operation_id": None,
            "pending_action": None,
            "pending_command_digest": None,
            "pending_generation": None,
            "pending_fence_command_digest": None,
            "last_fence_command_digest": None,
            "last_fence_receipt_digest": None,
            "last_activation_command_digest": None,
            "last_activation_receipt_digest": None,
            "revision": 0,
            "last_fence_operation_id": None,
        }

    def _scope_from_entry(
        self, key: ProviderGrantScopeKey, entry: AuthorityStoreEntry | None
    ) -> dict[str, Any]:
        if entry is None:
            return self._empty_scope(key)
        record = self._decode(entry.value)
        if any(record.get(field) != value for field, value in self._key_identity(key).items()):
            raise EtcdProviderGrantFloorCorruption("scope value identity does not match hashed path")
        required = set(self._empty_scope(key))
        if set(record) != required:
            raise EtcdProviderGrantFloorCorruption("scope value schema is not exact")
        return record

    def _read_scope(
        self, key: ProviderGrantScopeKey
    ) -> tuple[dict[str, Any], AuthorityStoreEntry | None]:
        path = self._scope_key(key)
        entry, _ = self._get(path)
        return self._scope_from_entry(key, entry), entry

    def _reconcile_witness_before_read(self) -> None:
        if self.witness_protocol is not None:
            self.reconcile_witness_pending()

    @staticmethod
    def _snapshot(key: ProviderGrantScopeKey, row: Mapping[str, Any], authority_revision: int):
        return ProviderGrantFloorSnapshot(
            key=key,
            provider_generation_floor=int(row["provider_generation_floor"]),
            coordinator_epoch_floor=int(row["coordinator_epoch_floor"]),
            coordinator_namespace=row["coordinator_namespace"],
            leader_id=row["leader_id"],
            native_lease_id=row["native_lease_id"],
            lease_expires_at_unix=row["lease_expires_at_unix"],
            state=row["state"],
            current_grant_id=row["current_grant_id"],
            pending_operation_id=row["pending_operation_id"],
            pending_action=row["pending_action"],
            pending_command_digest=row["pending_command_digest"],
            pending_generation=row["pending_generation"],
            pending_fence_command_digest=row["pending_fence_command_digest"],
            last_fence_command_digest=row["last_fence_command_digest"],
            last_fence_receipt_digest=row["last_fence_receipt_digest"],
            last_activation_command_digest=row["last_activation_command_digest"],
            last_activation_receipt_digest=row["last_activation_receipt_digest"],
            revision=int(row["revision"]),
            authority_revision=authority_revision,
        )

    def snapshot(
        self, key: ProviderGrantScopeKey, *, minimum_revision: int | None = None
    ) -> ProviderGrantFloorSnapshot:
        SQLiteProviderGrantFloorAuthority._key_tuple(key)
        self._reconcile_witness_before_read()
        if minimum_revision is not None:
            SQLiteProviderGrantFloorAuthority._integer(
                minimum_revision, "minimum_revision", minimum=0
            )
        meta_entry, scope_entry = self._transactional_get(
            self.meta_key, self._scope_key(key)
        )
        meta, _ = self._parse_meta_entry(meta_entry)
        if meta.get("pending_witness_intent") is not None:
            raise ProviderGrantFloorConflict(
                "Etcd Floor state is in a pending Witness commit; snapshot is temporarily unavailable"
            )
        self._validate_event_head(meta)
        row = self._scope_from_entry(key, scope_entry)
        result = self._snapshot(key, row, int(meta["authority_revision"]))
        if minimum_revision is not None and result.revision < minimum_revision:
            raise ProviderGrantFloorRevisionRegression(
                "external Grant floor scope revision is below the trusted minimum"
            )
        return result

    def _read_operation(
        self, operation_id: str
    ) -> tuple[dict[str, Any] | None, AuthorityStoreEntry | None]:
        path = self._operation_key(operation_id)
        entry, _ = self._get(path)
        if entry is None:
            return None, None
        record = self._decode(entry.value)
        if record.get("operation_id") != operation_id:
            raise EtcdProviderGrantFloorCorruption("operation value identity does not match hashed path")
        return record, entry

    @staticmethod
    def _operation_object(record: Mapping[str, Any]) -> ProviderGrantFloorOperation:
        key = ProviderGrantScopeKey(
            record["provider_id"], record["tenant_id"], record["scope"]
        )
        return ProviderGrantFloorOperation(
            operation_id=record["operation_id"],
            action=record["action"],
            key=key,
            grant_id=record["grant_id"],
            generation=int(record["generation"]),
            command_digest=record["command_digest"],
            fence_command_digest=record["fence_command_digest"],
            state=record["state"],
            provider_receipt_digest=record["provider_receipt_digest"],
            reserved_scope_revision=int(record["reserved_scope_revision"]),
            confirmed_scope_revision=record["confirmed_scope_revision"],
            authority_revision=int(record["authority_revision"]),
            command_issued_at_unix=record["command_issued_at_unix"],
            command_expires_at_unix=record["command_expires_at_unix"],
            receipt_signer_key_id=record["receipt_signer_key_id"],
            receipt_key_fingerprint=record["receipt_key_fingerprint"],
            receipt_trust_revision=record["receipt_trust_revision"],
            provider_applied_at_unix=record["provider_applied_at_unix"],
            coordinator_signer_key_id=record["coordinator_signer_key_id"],
            coordinator_key_fingerprint=record["coordinator_key_fingerprint"],
            coordinator_trust_revision=record["coordinator_trust_revision"],
        )

    def operation_status(self, operation_id: str) -> ProviderGrantFloorOperation | None:
        self._reconcile_witness_before_read()
        meta, _ = self._read_meta()
        self._validate_event_head(meta)
        record, _ = self._read_operation(operation_id)
        return None if record is None else self._operation_object(record)

    def _parse_command(self, envelope: dict | bytes | str) -> dict[str, Any]:
        return SQLiteProviderGrantFloorAuthority._parse_coordinator_command_envelope(envelope)

    def reserve_fence_from_command(
        self, *, operation_id: str, key: ProviderGrantScopeKey,
        command_envelope: dict | bytes | str, expected_revision: int,
    ) -> ProviderGrantFloorReservation:
        envelope = self._parse_command(command_envelope)
        try:
            claims = envelope["command"]
            if claims["action"] != "FENCE" or claims["fence_command_sha256"] is not None:
                raise EtcdProviderGrantFloorError(
                    "FENCE requires a signed FENCE command without a previous FENCE digest"
                )
            digest = hashlib.sha256(json.dumps(envelope, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
            return self._reserve(
                "FENCE", operation_id=operation_id, key=key, command_envelope=envelope,
                grant_id=claims["grant_id"], command_digest=digest,
                fence_command_digest=None, coordinator_namespace=claims["coordinator_namespace"],
                leader_id=claims["leader_id"], leader_epoch=claims["leader_epoch"],
                native_lease_id=claims["leader_lease_id"],
                lease_expires_at_unix=claims["leader_lease_expires_at_unix"],
                command_issued_at_unix=claims["issued_at_unix"],
                command_expires_at_unix=claims["expires_at_unix"],
                expected_revision=expected_revision,
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ProviderGrantFloorError):
                raise
            raise EtcdProviderGrantFloorError("signed FENCE command claims are malformed") from exc

    def reserve_activate_from_command(
        self, *, operation_id: str, key: ProviderGrantScopeKey,
        command_envelope: dict | bytes | str, expected_revision: int,
    ) -> ProviderGrantFloorReservation:
        envelope = self._parse_command(command_envelope)
        try:
            claims = envelope["command"]
            if claims["action"] != "ACTIVATE":
                raise EtcdProviderGrantFloorError("ACTIVATE requires a signed ACTIVATE command")
            digest = hashlib.sha256(self._canonical(envelope)).hexdigest()
            return self._reserve(
                "ACTIVATE", operation_id=operation_id, key=key, command_envelope=envelope,
                grant_id=claims["grant_id"], command_digest=digest,
                fence_command_digest=claims["fence_command_sha256"],
                coordinator_namespace=claims["coordinator_namespace"],
                leader_id=claims["leader_id"], leader_epoch=claims["leader_epoch"],
                native_lease_id=claims["leader_lease_id"],
                lease_expires_at_unix=claims["leader_lease_expires_at_unix"],
                command_issued_at_unix=claims["issued_at_unix"],
                command_expires_at_unix=claims["expires_at_unix"],
                expected_revision=expected_revision,
            )
        except (KeyError, TypeError, ValueError) as exc:
            if isinstance(exc, ProviderGrantFloorError):
                raise
            raise EtcdProviderGrantFloorError("signed ACTIVATE command claims are malformed") from exc

    def reserve_fence(self, **kwargs):
        raise EtcdProviderGrantFloorConflict(
            "Etcd-native Floor requires a Coordinator signed FENCE command envelope"
        )

    def reserve_activate(self, **kwargs):
        raise EtcdProviderGrantFloorConflict(
            "Etcd-native Floor requires a Coordinator signed ACTIVATE command envelope"
        )

    def _reserve(
        self, action: str, *, operation_id: str, key: ProviderGrantScopeKey,
        command_envelope: dict, grant_id: str, command_digest: str,
        fence_command_digest: str | None, coordinator_namespace: str,
        leader_id: str, leader_epoch: int, native_lease_id: int,
        lease_expires_at_unix: float, command_issued_at_unix: float,
        command_expires_at_unix: float, expected_revision: int,
    ) -> ProviderGrantFloorReservation:
        self._id(operation_id, "operation_id")
        self._id(grant_id, "grant_id")
        SQLiteProviderGrantFloorAuthority._key_tuple(key)
        SQLiteProviderGrantFloorAuthority._digest(command_digest, "command_digest")
        if fence_command_digest is not None:
            SQLiteProviderGrantFloorAuthority._digest(fence_command_digest, "fence_command_digest")
        SQLiteProviderGrantFloorAuthority._namespace(coordinator_namespace)
        self._id(leader_id, "leader_id")
        SQLiteProviderGrantFloorAuthority._integer(leader_epoch, "leader_epoch")
        SQLiteProviderGrantFloorAuthority._integer(native_lease_id, "native_lease_id")
        lease_expires_at_unix = SQLiteProviderGrantFloorAuthority._lease_expiry(lease_expires_at_unix)
        command_issued_at_unix = SQLiteProviderGrantFloorAuthority._lease_expiry(command_issued_at_unix)
        command_expires_at_unix = SQLiteProviderGrantFloorAuthority._lease_expiry(command_expires_at_unix)
        expected_revision = SQLiteProviderGrantFloorAuthority._integer(
            expected_revision, "expected_revision", minimum=0
        )
        if coordinator_namespace != self.coordinator_namespace:
            raise ProviderGrantFloorConflict(
                "Coordinator signed command namespace does not match this isolated Etcd Floor prefix"
            )
        if (
            command_expires_at_unix <= command_issued_at_unix
            or command_expires_at_unix > lease_expires_at_unix
        ):
            raise EtcdProviderGrantFloorError("command validity must be positive and bounded by native Lease")
        if (action == "FENCE" and fence_command_digest is not None) or (
            action == "ACTIVATE" and fence_command_digest is None
        ):
            raise EtcdProviderGrantFloorError("FENCE/ACTIVATE previous-FENCE digest relation is invalid")

        existing, _ = self._read_operation(operation_id)
        if existing is not None:
            supplied = (
                action, key.provider_id, key.tenant_id, key.scope, grant_id,
                command_digest, fence_command_digest, coordinator_namespace, leader_id,
                leader_epoch, native_lease_id, lease_expires_at_unix,
                command_issued_at_unix, command_expires_at_unix,
            )
            stored = (
                existing["action"], existing["provider_id"], existing["tenant_id"],
                existing["scope"], existing["grant_id"], existing["command_digest"],
                existing["fence_command_digest"], existing["coordinator_namespace"],
                existing["leader_id"], existing["leader_epoch"], existing["native_lease_id"],
                existing["lease_expires_at_unix"], existing["command_issued_at_unix"],
                existing["command_expires_at_unix"],
            )
            if stored != supplied:
                raise ProviderGrantFloorConflict(
                    "operation ID was already used for a different signed Floor reservation"
                )
            if self.witness_protocol is not None:
                self.reconcile_witness_pending()
            return ProviderGrantFloorReservation(
                operation_id=operation_id, action=action, key=key, grant_id=grant_id,
                generation=int(existing["generation"]), command_digest=command_digest,
                fence_command_digest=fence_command_digest,
                coordinator_namespace=coordinator_namespace, leader_id=leader_id,
                leader_epoch=leader_epoch, native_lease_id=native_lease_id,
                lease_expires_at_unix=lease_expires_at_unix,
                command_issued_at_unix=command_issued_at_unix,
                command_expires_at_unix=command_expires_at_unix,
                reserved_scope_revision=int(existing["reserved_scope_revision"]),
                authority_revision=int(existing["authority_revision"]),
            )

        meta, meta_entry = self._read_meta()
        row, scope_entry = self._read_scope(key)
        if int(row["revision"]) != expected_revision:
            raise ProviderGrantFloorConflict(
                f"scope revision CAS failed: expected {expected_revision}, actual {row['revision']}"
            )
        if row["state"] in {"FENCE_PENDING", "ACTIVATE_PENDING", "RECOVERY_REQUIRED"}:
            raise ProviderGrantFloorConflict("scope has a pending or recovery-required operation")
        same_identity = (
            row["coordinator_namespace"] == coordinator_namespace
            and row["leader_id"] == leader_id
            and row["native_lease_id"] == native_lease_id
        )
        if row["coordinator_namespace"] is not None and row["coordinator_namespace"] != coordinator_namespace:
            raise ProviderGrantFloorConflict("Coordinator namespace is immutable for an established scope")
        current_epoch = int(row["coordinator_epoch_floor"])
        if action == "FENCE":
            if row["state"] == "FENCED":
                raise ProviderGrantFloorConflict("scope is already FENCED")
            if leader_epoch < current_epoch:
                raise ProviderGrantFloorConflict("Coordinator Leader epoch is below the external floor")
            if current_epoch > 0 and leader_epoch == current_epoch and not same_identity:
                raise ProviderGrantFloorConflict("same Leader epoch cannot change namespace/leader/lease identity")
            if current_epoch > 0 and leader_epoch == current_epoch and lease_expires_at_unix < float(row["lease_expires_at_unix"]):
                raise ProviderGrantFloorConflict("same-Leader native Lease expiry cannot regress")
            if row["current_grant_id"] is not None and row["current_grant_id"] != grant_id:
                raise ProviderGrantFloorConflict("FENCE grant ID does not match current scope Grant")
            generation = int(row["provider_generation_floor"]) + 1
            next_state = "FENCE_PENDING"
            next_fence = None
        else:
            if row["state"] != "FENCED":
                raise ProviderGrantFloorConflict("ACTIVATE requires a confirmed FENCED scope")
            if leader_epoch != current_epoch or not same_identity:
                raise ProviderGrantFloorConflict("ACTIVATE Coordinator Leader/native Lease identity mismatch")
            if lease_expires_at_unix < float(row["lease_expires_at_unix"]):
                raise ProviderGrantFloorConflict("ACTIVATE native Lease expiry cannot regress")
            if grant_id != row["current_grant_id"]:
                raise ProviderGrantFloorConflict("ACTIVATE grant ID does not match FENCED grant")
            if fence_command_digest != row["last_fence_command_digest"]:
                raise ProviderGrantFloorConflict("ACTIVATE does not bind latest confirmed FENCE command")
            generation = int(row["provider_generation_floor"]) + 1
            next_state = "ACTIVATE_PENDING"
            next_fence = fence_command_digest
        if generation > MAX_SQLITE_INTEGER:
            raise EtcdProviderGrantFloorError("Provider generation floor overflow")

        try:
            claims = command_envelope["command"]
            issuer_id = claims["issuer_id"]
            key_id = command_envelope["signature"]["key_id"]
        except (KeyError, TypeError) as exc:
            raise ProviderGrantFloorConflict("Coordinator signed command schema is incomplete") from exc
        trust_path = self._coordinator_key(issuer_id, key_id)
        trust_entry, _ = self._get(trust_path)
        if trust_entry is None:
            raise ProviderGrantFloorConflict("Coordinator command signer key is not trusted")
        trust_row = self._decode(trust_entry.value)
        if trust_row.get("issuer_id") != issuer_id or trust_row.get("key_id") != key_id:
            raise EtcdProviderGrantFloorCorruption(
                "Coordinator trust value identity does not match its hashed key path"
            )
        verifier = object.__new__(SQLiteProviderGrantFloorAuthority)
        verified = SQLiteProviderGrantFloorAuthority._verify_coordinator_command(
            verifier, _CoordinatorTrustLookup(trust_row), command_envelope,
            key=key, action=action, grant_id=grant_id, generation=generation,
            command_digest=command_digest, fence_command_digest=fence_command_digest,
            coordinator_namespace=coordinator_namespace, leader_id=leader_id,
            leader_epoch=leader_epoch, native_lease_id=native_lease_id,
            lease_expires_at_unix=lease_expires_at_unix,
            command_issued_at_unix=command_issued_at_unix,
            command_expires_at_unix=command_expires_at_unix,
            now_unix=time.time(),
        )
        next_revision = int(row["revision"]) + 1
        next_scope = dict(row)
        next_scope.update({
            "provider_generation_floor": generation,
            "coordinator_epoch_floor": leader_epoch,
            "coordinator_namespace": coordinator_namespace,
            "leader_id": leader_id,
            "native_lease_id": native_lease_id,
            "lease_expires_at_unix": lease_expires_at_unix,
            "state": next_state,
            "current_grant_id": grant_id,
            "pending_operation_id": operation_id,
            "pending_action": action,
            "pending_command_digest": command_digest,
            "pending_generation": generation,
            "pending_fence_command_digest": next_fence,
            "revision": next_revision,
        })
        next_operation = {
            "operation_id": operation_id,
            "action": action,
            "provider_id": key.provider_id,
            "tenant_id": key.tenant_id,
            "scope": key.scope,
            "grant_id": grant_id,
            "generation": generation,
            "command_digest": command_digest,
            "fence_command_digest": fence_command_digest,
            "state": "PENDING",
            "provider_receipt_digest": None,
            "reserved_scope_revision": next_revision,
            "confirmed_scope_revision": None,
            "authority_revision": int(meta["authority_revision"]) + 1,
            "command_issued_at_unix": command_issued_at_unix,
            "command_expires_at_unix": command_expires_at_unix,
            "receipt_signer_key_id": None,
            "receipt_key_fingerprint": None,
            "receipt_trust_revision": None,
            "provider_applied_at_unix": None,
            "coordinator_namespace": coordinator_namespace,
            "leader_id": leader_id,
            "leader_epoch": leader_epoch,
            "native_lease_id": native_lease_id,
            "lease_expires_at_unix": lease_expires_at_unix,
            "coordinator_signer_key_id": verified["key_id"],
            "coordinator_key_fingerprint": verified["fingerprint"],
            "coordinator_trust_revision": verified["trust_revision"],
            "coordinator_issuer_id": issuer_id,
        }
        self._commit(
            expected_meta_entry=meta_entry,
            event_type=f"{action}_RESERVED",
            puts=[
                (self._scope_key(key), next_scope),
                (self._operation_key(operation_id), next_operation),
            ],
            expected=[
                (self._scope_key(key), scope_entry),
                (self._operation_key(operation_id), None),
                (trust_path, trust_entry),
            ],
            operation_id=operation_id,
            key=key,
            subject_key_sha256=hashlib.sha256(trust_path).hexdigest(),
        )
        return ProviderGrantFloorReservation(
            operation_id=operation_id, action=action, key=key, grant_id=grant_id,
            generation=generation, command_digest=command_digest,
            fence_command_digest=fence_command_digest,
            coordinator_namespace=coordinator_namespace, leader_id=leader_id,
            leader_epoch=leader_epoch, native_lease_id=native_lease_id,
            lease_expires_at_unix=lease_expires_at_unix,
            command_issued_at_unix=command_issued_at_unix,
            command_expires_at_unix=command_expires_at_unix,
            reserved_scope_revision=next_revision,
            authority_revision=int(meta["authority_revision"]) + 1,
        )

    @staticmethod
    def _validate_key_material(key_id: str, public_key: bytes, not_before: float, not_after: float | None):
        if not isinstance(key_id, str) or not _KEY_ID_RE.fullmatch(key_id):
            raise EtcdProviderGrantFloorError("trust key ID is invalid")
        if not isinstance(public_key, bytes) or len(public_key) != 32:
            raise EtcdProviderGrantFloorError("Ed25519 public key must contain 32 bytes")
        before = SQLiteProviderGrantFloorAuthority._lease_expiry(not_before)
        after = SQLiteProviderGrantFloorAuthority._lease_expiry(not_after) if not_after is not None else None
        if after is not None and after <= before:
            raise EtcdProviderGrantFloorError("trust key validity interval is invalid")
        return before, after

    def admin_register_coordinator_command_key(
        self, *, issuer_id: str, key_id: str, public_key: bytes,
        not_before: float, not_after: float | None = None,
    ) -> dict[str, object]:
        self._id(issuer_id, "Coordinator issuer_id")
        before, after = self._validate_key_material(key_id, public_key, not_before, not_after)
        fingerprint = hashlib.sha256(public_key).hexdigest()
        encoded = base64.b64encode(public_key).decode("ascii")
        path = self._coordinator_key(issuer_id, key_id)
        existing, _ = self._get(path)
        if existing is not None:
            row = self._decode(existing.value)
            if (
                row.get("public_key_sha256") != fingerprint
                or row.get("public_key_base64") != encoded
                or row.get("not_before") != before
                or row.get("not_after") != after
                or row.get("issuer_id") != issuer_id
                or row.get("key_id") != key_id
            ):
                raise ProviderGrantFloorConflict("Coordinator key ID is already bound to different key material")
            self._reconcile_witness_before_read()
            return dict(row)
        meta, meta_entry = self._read_meta()
        row = {
            "issuer_id": issuer_id, "key_id": key_id, "algorithm": "ED25519",
            "public_key_base64": encoded, "public_key_sha256": fingerprint,
            "status": "ACTIVE", "not_before": before, "not_after": after,
            "retiring_effective_at": None, "revocation_effective_at": None,
            "revocation_reason": None, "trust_revision": int(meta["trust_revision"]) + 1,
            "created_at": time.time(),
        }
        self._commit(
            expected_meta_entry=meta_entry,
            event_type="COORDINATOR_KEY_REGISTERED",
            puts=[(path, row)], expected=[(path, None)],
            subject_key_sha256=hashlib.sha256(path).hexdigest(), trust_change=True,
        )
        return row

    def admin_register_provider_receipt_key(
        self, *, provider_id: str, key_id: str, public_key: bytes,
        not_before: float, not_after: float | None = None,
    ) -> dict[str, object]:
        self._id(provider_id, "provider_id")
        before, after = self._validate_key_material(key_id, public_key, not_before, not_after)
        fingerprint = hashlib.sha256(public_key).hexdigest()
        encoded = base64.b64encode(public_key).decode("ascii")
        path = self._provider_key(provider_id, key_id)
        existing, _ = self._get(path)
        if existing is not None:
            row = self._decode(existing.value)
            if (
                row.get("public_key_sha256") != fingerprint
                or row.get("public_key_base64") != encoded
                or row.get("not_before") != before
                or row.get("not_after") != after
                or row.get("provider_id") != provider_id
                or row.get("key_id") != key_id
            ):
                raise ProviderGrantFloorConflict("Provider receipt key ID is already bound to different key material")
            self._reconcile_witness_before_read()
            return dict(row)
        meta, meta_entry = self._read_meta()
        row = {
            "provider_id": provider_id, "key_id": key_id, "algorithm": "ED25519",
            "public_key_base64": encoded, "public_key_sha256": fingerprint,
            "status": "ACTIVE", "not_before": before, "not_after": after,
            "retiring_effective_at": None, "revocation_effective_at": None,
            "revocation_reason": None, "trust_revision": int(meta["trust_revision"]) + 1,
            "created_at": time.time(),
        }
        self._commit(
            expected_meta_entry=meta_entry,
            event_type="PROVIDER_RECEIPT_KEY_REGISTERED",
            puts=[(path, row)], expected=[(path, None)],
            subject_key_sha256=hashlib.sha256(path).hexdigest(), trust_change=True,
        )
        return row

    def _set_key_status(
        self, *, provider: bool, identity: str, key_id: str, status: str,
        retiring_effective_at: float | None = None,
        revocation_effective_at: float | None = None,
        revocation_reason: str | None = None,
    ) -> dict[str, object]:
        path = self._provider_key(identity, key_id) if provider else self._coordinator_key(identity, key_id)
        entry, _ = self._get(path)
        if entry is None:
            raise ProviderGrantFloorConflict("unknown trust key")
        old = self._decode(entry.value)
        identity_field = "provider_id" if provider else "issuer_id"
        if old.get(identity_field) != identity or old.get("key_id") != key_id:
            raise EtcdProviderGrantFloorCorruption(
                "trust key value identity does not match its hashed key path"
            )
        if status not in {"RETIRING", "REVOKED"}:
            raise EtcdProviderGrantFloorError("trust key may only transition to RETIRING or REVOKED")
        now = time.time()
        if provider:
            retiring = None
            revoked = (
                SQLiteProviderGrantFloorAuthority._lease_expiry(revocation_effective_at)
                if revocation_effective_at is not None else None
            )
            if status == "REVOKED":
                if revoked is None or not isinstance(revocation_reason, str) or not revocation_reason.strip() or len(revocation_reason) > 256:
                    raise EtcdProviderGrantFloorError("Provider key revocation metadata is invalid")
                reason = revocation_reason.strip()
            else:
                if revocation_effective_at is not None or revocation_reason is not None:
                    raise EtcdProviderGrantFloorError("RETIRING Provider key must not carry revocation metadata")
                reason = None
        else:
            retiring = (
                SQLiteProviderGrantFloorAuthority._lease_expiry(retiring_effective_at)
                if retiring_effective_at is not None else None
            )
            revoked = (
                SQLiteProviderGrantFloorAuthority._lease_expiry(revocation_effective_at)
                if revocation_effective_at is not None else None
            )
            if status == "RETIRING":
                if revoked is not None or revocation_reason is not None:
                    raise EtcdProviderGrantFloorError("RETIRING Coordinator key must not carry revocation metadata")
                retiring = retiring if retiring is not None else now
                reason = None
            else:
                if revoked is None or not isinstance(revocation_reason, str) or not revocation_reason.strip() or len(revocation_reason) > 256:
                    raise EtcdProviderGrantFloorError("Coordinator key revocation metadata is invalid")
                reason = revocation_reason.strip()
        if (
            provider and status == "RETIRING"
            and old.get("retiring_effective_at") is not None
        ):
            retiring = float(old["retiring_effective_at"])
        if (
            not provider and status == "RETIRING"
            and retiring_effective_at is None
            and old.get("retiring_effective_at") is not None
        ):
            retiring = float(old["retiring_effective_at"])
        if old["status"] == status:
            if (
                old.get("retiring_effective_at") == retiring
                and old.get("revocation_effective_at") == revoked
                and old.get("revocation_reason") == reason
            ):
                self._reconcile_witness_before_read()
                return dict(old)
        if old["status"] not in {"ACTIVE", "RETIRING"}:
            raise ProviderGrantFloorConflict("trust key lifecycle transition is invalid")
        if old["status"] == "RETIRING" and status != "REVOKED":
            raise ProviderGrantFloorConflict("RETIRING trust key can only advance to REVOKED")
        if provider and status == "REVOKED" and old["status"] == "RETIRING":
            old_retiring = old.get("retiring_effective_at")
            if old_retiring is not None and revoked < float(old_retiring):
                raise EtcdProviderGrantFloorError("Provider revocation predates retirement")
        if not provider and status == "REVOKED":
            effective_retiring = (
                float(old["retiring_effective_at"])
                if old.get("retiring_effective_at") is not None
                else (retiring if retiring is not None else now)
            )
            if revoked < effective_retiring:
                raise EtcdProviderGrantFloorError("Coordinator revocation predates retirement")
            retiring = effective_retiring
        next_row = dict(old)
        next_row.update({
            "status": status,
            "retiring_effective_at": (
                old.get("retiring_effective_at") if old.get("retiring_effective_at") is not None
                else (retiring if retiring is not None else now if status == "RETIRING" else None)
            ),
            "revocation_effective_at": revoked,
            "revocation_reason": reason,
        })
        meta, meta_entry = self._read_meta()
        next_row["trust_revision"] = int(meta["trust_revision"]) + 1
        self._commit(
            expected_meta_entry=meta_entry,
            event_type=("PROVIDER_RECEIPT_KEY_" if provider else "COORDINATOR_KEY_") + status,
            puts=[(path, next_row)], expected=[(path, entry)],
            subject_key_sha256=hashlib.sha256(path).hexdigest(), trust_change=True,
        )
        return next_row

    def admin_set_provider_receipt_key_status(
        self, *, provider_id: str, key_id: str, status: str,
        revocation_effective_at: float | None = None, revocation_reason: str | None = None,
    ) -> dict[str, object]:
        return self._set_key_status(
            provider=True, identity=provider_id, key_id=key_id, status=status,
            revocation_effective_at=revocation_effective_at,
            revocation_reason=revocation_reason,
        )

    def admin_set_coordinator_command_key_status(
        self, *, issuer_id: str, key_id: str, status: str,
        retiring_effective_at: float | None = None,
        revocation_effective_at: float | None = None,
        revocation_reason: str | None = None,
    ) -> dict[str, object]:
        return self._set_key_status(
            provider=False, identity=issuer_id, key_id=key_id, status=status,
            retiring_effective_at=retiring_effective_at,
            revocation_effective_at=revocation_effective_at,
            revocation_reason=revocation_reason,
        )

    def confirm_provider_receipt(
        self, *, operation_id: str, receipt_envelope: dict | bytes | str,
        expected_revision: int,
    ) -> ProviderGrantFloorSnapshot:
        self._id(operation_id, "operation_id")
        expected_revision = SQLiteProviderGrantFloorAuthority._integer(
            expected_revision, "expected_revision", minimum=0
        )
        try:
            parsed = parse_receipt_envelope(receipt_envelope)
            canonical_envelope = canonical_receipt_json(parsed)
            receipt_digest = hashlib.sha256(canonical_envelope).hexdigest()
        except ProviderGrantReceiptError as exc:
            raise EtcdProviderGrantFloorError(str(exc)) from exc
        operation, operation_entry = self._read_operation(operation_id)
        if operation is None or operation_entry is None:
            raise ProviderGrantFloorConflict("unknown Etcd-native Grant Floor operation ID")
        key = ProviderGrantScopeKey(operation["provider_id"], operation["tenant_id"], operation["scope"])
        if operation["state"] == "CONFIRMED":
            if operation["provider_receipt_digest"] != receipt_digest:
                raise ProviderGrantFloorConflict("confirmed Provider receipt digest cannot be replaced")
            return self.snapshot(key)
        if (
            operation["coordinator_signer_key_id"] is None
            or operation["coordinator_key_fingerprint"] is None
            or operation["coordinator_trust_revision"] is None
            or operation["command_issued_at_unix"] is None
            or operation["command_expires_at_unix"] is None
        ):
            raise ProviderGrantFloorConflict("operation lacks verified Coordinator signed command metadata")
        signature_key_id = parsed["signature"]["key_id"]
        trust_path = self._provider_key(operation["provider_id"], signature_key_id)
        trust_entry, _ = self._get(trust_path)
        if trust_entry is None:
            raise ProviderGrantFloorConflict("Provider receipt signer key is not trusted")
        trust_row = self._decode(trust_entry.value)
        if (
            trust_row.get("provider_id") != operation["provider_id"]
            or trust_row.get("key_id") != signature_key_id
        ):
            raise EtcdProviderGrantFloorCorruption(
                "Provider receipt trust value identity does not match its hashed key path"
            )
        try:
            public_key = base64.b64decode(trust_row["public_key_base64"], validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise EtcdProviderGrantFloorCorruption("Provider trust registry key material is invalid") from exc
        if hashlib.sha256(public_key).hexdigest() != trust_row["public_key_sha256"]:
            raise EtcdProviderGrantFloorCorruption("Provider trust registry fingerprint mismatch")
        trust_key = ProviderReceiptTrustKey(
            provider_id=trust_row["provider_id"],
            key_id=trust_row["key_id"],
            public_key=public_key,
            public_key_sha256=trust_row["public_key_sha256"],
            status=trust_row["status"],
            not_before=float(trust_row["not_before"]),
            not_after=float(trust_row["not_after"]) if trust_row["not_after"] is not None else None,
            retiring_effective_at=float(trust_row["retiring_effective_at"]) if trust_row["retiring_effective_at"] is not None else None,
            revocation_effective_at=float(trust_row["revocation_effective_at"]) if trust_row["revocation_effective_at"] is not None else None,
            trust_revision=int(trust_row["trust_revision"]),
        )
        expected_claims = {
            "provider_id": operation["provider_id"],
            "tenant_id": operation["tenant_id"],
            "scope": operation["scope"],
            "action": operation["action"],
            "grant_id": operation["grant_id"],
            "generation": int(operation["generation"]),
            "command_sha256": operation["command_digest"],
            "fence_command_sha256": operation["fence_command_digest"],
            "coordinator_namespace": operation["coordinator_namespace"],
            "leader_id": operation["leader_id"],
            "leader_epoch": int(operation["leader_epoch"]),
            "native_lease_id": int(operation["native_lease_id"]),
            "native_lease_expires_at_unix": float(operation["lease_expires_at_unix"]),
            "command_issued_at_unix": float(operation["command_issued_at_unix"]),
            "command_expires_at_unix": float(operation["command_expires_at_unix"]),
        }
        try:
            verified = verify_provider_grant_receipt(
                parsed, trust_key, expected_claims=expected_claims
            )
        except ProviderGrantReceiptError as exc:
            raise ProviderGrantFloorConflict(str(exc)) from exc

        scope, scope_entry = self._read_scope(key)
        if scope_entry is None or int(scope["revision"]) != expected_revision:
            actual = int(scope["revision"])
            raise ProviderGrantFloorConflict(
                f"scope revision CAS failed: expected {expected_revision}, actual {actual}"
            )
        if (
            scope["pending_operation_id"] != operation_id
            or scope["pending_command_digest"] != operation["command_digest"]
            or int(scope["pending_generation"]) != int(operation["generation"])
            or scope["pending_action"] != operation["action"]
        ):
            raise ProviderGrantFloorConflict("Provider receipt does not match pending scope operation")
        if operation["action"] == "ACTIVATE":
            if scope["last_fence_command_digest"] != operation["fence_command_digest"]:
                raise ProviderGrantFloorConflict("ACTIVATE receipt does not match latest confirmed FENCE")
            fence_operation_id = scope.get("last_fence_operation_id")
            fence_operation, _ = self._read_operation(fence_operation_id) if fence_operation_id else (None, None)
            if (
                fence_operation is None or fence_operation["state"] != "CONFIRMED"
                or fence_operation["provider_applied_at_unix"] is None
                or verified.applied_at_unix < float(fence_operation["provider_applied_at_unix"])
            ):
                raise ProviderGrantFloorConflict("ACTIVATE receipt applied time precedes confirmed FENCE receipt")
        next_scope = dict(scope)
        next_revision = int(scope["revision"]) + 1
        next_scope.update({
            "state": "FENCED" if operation["action"] == "FENCE" else "ACTIVE",
            "pending_operation_id": None, "pending_action": None,
            "pending_command_digest": None, "pending_generation": None,
            "pending_fence_command_digest": None,
            "revision": next_revision,
        })
        if operation["action"] == "FENCE":
            next_scope.update({
                "last_fence_command_digest": operation["command_digest"],
                "last_fence_receipt_digest": verified.receipt_digest,
                "last_fence_operation_id": operation_id,
            })
        else:
            next_scope.update({
                "last_activation_command_digest": operation["command_digest"],
                "last_activation_receipt_digest": verified.receipt_digest,
            })
        meta, meta_entry = self._read_meta()
        next_operation = dict(operation)
        next_operation.update({
            "state": "CONFIRMED",
            "provider_receipt_digest": verified.receipt_digest,
            "receipt_signer_key_id": verified.signer_key_id,
            "receipt_key_fingerprint": verified.signer_public_key_sha256,
            "receipt_trust_revision": verified.trust_revision,
            "provider_applied_at_unix": verified.applied_at_unix,
            "confirmed_scope_revision": next_revision,
            "authority_revision": int(meta["authority_revision"]) + 1,
        })
        self._commit(
            expected_meta_entry=meta_entry,
            event_type=f"{operation['action']}_RECEIPT_CONFIRMED",
            puts=[
                (self._scope_key(key), next_scope),
                (self._operation_key(operation_id), next_operation),
            ],
            expected=[
                (self._scope_key(key), scope_entry),
                (self._operation_key(operation_id), operation_entry),
                (trust_path, trust_entry),
            ],
            operation_id=operation_id,
            key=key,
            subject_key_sha256=hashlib.sha256(trust_path).hexdigest(),
        )
        return self.snapshot(key)

    def reconcile_witness_pending(self) -> dict[str, Any] | None:
        """Recover the post-Etcd-COMMIT window after process restart.

        If only Etcd PREPARE is present, the original signed command/plan must be
        replayed by its caller; this method deliberately does not invent business
        data or synthesize a replacement operation.
        """
        if self.witness_protocol is None:
            raise EtcdProviderGrantFloorError("durable Witness mode is not configured")
        return self.witness_protocol.reconcile_committed_head()

    def verify_event_chain(self) -> dict[str, Any]:
        meta, _ = self._read_meta()
        previous_root = _ZERO_ROOT
        for sequence in range(1, int(meta["event_sequence"]) + 1):
            entry, _ = self._get(self._event_key(sequence))
            if entry is None:
                raise EtcdProviderGrantFloorCorruption(
                    f"Etcd Floor event sequence {sequence} is missing"
                )
            event = self._decode(entry.value)
            root = event.pop("root_sha256", None)
            if (
                event.get("sequence") != sequence
                or event.get("previous_root_sha256") != previous_root
                or root != self._event_root(event)
            ):
                raise EtcdProviderGrantFloorCorruption(
                    f"Etcd Floor event chain failed at sequence {sequence}"
                )
            previous_root = root
        if previous_root != meta["state_root_sha256"]:
            raise EtcdProviderGrantFloorCorruption("Etcd Floor event-chain root does not match meta")
        return {
            "event_sequence": int(meta["event_sequence"]),
            "authority_revision": int(meta["authority_revision"]),
            "trust_revision": int(meta["trust_revision"]),
            "state_root_sha256": previous_root,
            "events_verified": int(meta["event_sequence"]),
        }


__all__ = [
    "EtcdProviderGrantFloorAuthority",
    "EtcdProviderGrantFloorConflict",
    "EtcdProviderGrantFloorCorruption",
    "EtcdProviderGrantFloorError",
    "EtcdProviderGrantFloorEvent",
]

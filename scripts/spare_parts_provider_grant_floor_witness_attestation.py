#!/usr/bin/env python3
"""Signed Witness state attestations for CH17 local reference protocols."""
from __future__ import annotations
import base64, binascii, hashlib, json, re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping
import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ENVELOPE_FORMAT="cnc-provider-grant-floor-witness-attestation-envelope-v1"
CLAIMS_FORMAT="cnc-provider-grant-floor-witness-attestation-v1"
SIGNING_DOMAIN=b"cnc-provider-grant-floor-witness-attestation-v1\x00"
MAX_SQLITE_INTEGER=(1<<63)-1
MAX_ENVELOPE_BYTES=64*1024
_ID_RE=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_KEY_RE=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_HEX_RE=re.compile(r"[0-9a-f]{64}\Z")
_NS_RE=re.compile(r"/cnc/migration/isolated/[A-Za-z0-9][A-Za-z0-9._-]{0,63}/\Z")
_CLAIMS_FIELDS={"format","witness_id","namespace_id","intent_id","intent_sha256","phase","previous_sequence","previous_root_sha256","next_sequence","next_root_sha256","operation_id","command_digest_sha256","event_sha256","witness_revision","head_sequence","head_root_sha256","pending_intent_id"}
_ENVELOPE_FIELDS={"format","attestation","signature"}
_SIGNATURE_FIELDS={"algorithm","key_id","value_base64"}
_PHASES={"PREPARED","COMMITTED","ABORTED","FINALIZED"}

class WitnessAttestationError(ValueError):
    """Malformed, unauthenticated or internally inconsistent Witness attestation."""

def _text(value:Any,field:str,max_length:int=256)->str:
    if not isinstance(value,str) or not value or len(value)>max_length:
        raise WitnessAttestationError(f"{field} must be a non-empty string")
    if value.strip()!=value or any(ord(c)<0x20 for c in value):
        raise WitnessAttestationError(f"{field} contains whitespace or control characters")
    return value

def _identity(value:Any,field:str)->str:
    result=_text(value,field,128)
    if not _ID_RE.fullmatch(result): raise WitnessAttestationError(f"{field} has invalid syntax")
    return result

def _key_id(value:Any)->str:
    result=_text(value,"key_id",64)
    if not _KEY_RE.fullmatch(result): raise WitnessAttestationError("key_id has invalid syntax")
    return result

def _namespace(value:Any)->str:
    result=_text(value,"namespace_id",192)
    if not _NS_RE.fullmatch(result): raise WitnessAttestationError("namespace_id must be one isolated migration namespace")
    return result

def _integer(value:Any,field:str,minimum:int=0)->int:
    if isinstance(value,bool) or not isinstance(value,int):
        raise WitnessAttestationError(f"{field} must be an integer")
    if value<minimum or value>MAX_SQLITE_INTEGER:
        raise WitnessAttestationError(f"{field} is outside the supported integer range")
    return value

def _digest(value:Any,field:str)->str:
    result=_text(value,field,64)
    if not _HEX_RE.fullmatch(result): raise WitnessAttestationError(f"{field} must be lowercase SHA-256 hex")
    return result

@dataclass(frozen=True)
class WitnessAttestationTrustKey:
    """Public key record supplied by an out-of-band trust configuration."""
    witness_id:str
    key_id:str
    public_key:bytes
    public_key_sha256:str
    trust_revision:int
    def __post_init__(self)->None:
        _identity(self.witness_id,"witness_id"); _key_id(self.key_id)
        if not isinstance(self.public_key,bytes) or len(self.public_key)!=32:
            raise WitnessAttestationError("public_key must be 32 raw Ed25519 bytes")
        if _digest(self.public_key_sha256,"public_key_sha256")!=hashlib.sha256(self.public_key).hexdigest():
            raise WitnessAttestationError("public-key fingerprint does not match key material")
        _integer(self.trust_revision,"trust_revision",1)

@dataclass(frozen=True)
class VerifiedWitnessAttestation:
    witness_id:str
    namespace_id:str
    intent_id:str
    intent_sha256:str
    phase:str
    previous_sequence:int
    previous_root_sha256:str
    next_sequence:int
    next_root_sha256:str
    operation_id:str|None
    command_digest_sha256:str|None
    event_sha256:str
    witness_revision:int
    head_sequence:int
    head_root_sha256:str
    pending_intent_id:str|None
    signer_key_id:str
    signer_public_key_sha256:str
    trust_revision:int
    attestation_digest:str
    canonical_envelope:bytes
    claims:Mapping[str,Any]

def canonical_witness_attestation_json(value:Mapping[str,Any])->bytes:
    if not isinstance(value,Mapping): raise WitnessAttestationError("canonical value must be a mapping")
    try: return rfc8785.dumps(dict(value))
    except (TypeError,ValueError,UnicodeError) as exc:
        raise WitnessAttestationError("value is not RFC 8785 canonicalizable") from exc

def _signing_input(key_id:str,claims:Mapping[str,Any])->bytes:
    return SIGNING_DOMAIN+key_id.encode("ascii")+b"."+canonical_witness_attestation_json(claims)

def _validate_claims(value:Any)->dict[str,Any]:
    if not isinstance(value,Mapping): raise WitnessAttestationError("attestation claims must be an object")
    claims=dict(value)
    if set(claims)!=_CLAIMS_FIELDS:
        raise WitnessAttestationError(f"attestation claim fields mismatch; missing={sorted(_CLAIMS_FIELDS-set(claims))}, extra={sorted(set(claims)-_CLAIMS_FIELDS)}")
    if claims["format"]!=CLAIMS_FORMAT: raise WitnessAttestationError("unsupported attestation claims format")
    _identity(claims["witness_id"],"witness_id"); _namespace(claims["namespace_id"])
    _identity(claims["intent_id"],"intent_id"); _digest(claims["intent_sha256"],"intent_sha256")
    if claims["operation_id"] is not None:
        _identity(claims["operation_id"],"operation_id")
    if claims["command_digest_sha256"] is not None:
        _digest(claims["command_digest_sha256"],"command_digest_sha256")
    for f in ("event_sha256","previous_root_sha256","next_root_sha256","head_root_sha256"):
        _digest(claims[f],f)
    phase=_text(claims["phase"],"phase",16)
    if phase not in _PHASES: raise WitnessAttestationError("unsupported Witness phase")
    prev=_integer(claims["previous_sequence"],"previous_sequence")
    nxt=_integer(claims["next_sequence"],"next_sequence",1)
    if prev>=MAX_SQLITE_INTEGER or nxt!=prev+1:
        raise WitnessAttestationError("next_sequence must be exactly previous_sequence + 1")
    _integer(claims["witness_revision"],"witness_revision",1)
    head=_integer(claims["head_sequence"],"head_sequence")
    pending=claims["pending_intent_id"]
    if pending is not None: _identity(pending,"pending_intent_id")
    if phase=="PREPARED": expected=(prev,claims["previous_root_sha256"],claims["intent_id"])
    elif phase=="COMMITTED": expected=(nxt,claims["next_root_sha256"],claims["intent_id"])
    elif phase=="ABORTED": expected=(prev,claims["previous_root_sha256"],None)
    else: expected=(nxt,claims["next_root_sha256"],None)
    if (head,claims["head_root_sha256"],pending)!=expected:
        raise WitnessAttestationError("phase does not match the attested Witness head")
    return {field:claims[field] for field in _CLAIMS_FIELDS}

def _reject_duplicate_pairs(pairs:list[tuple[str,Any]])->dict[str,Any]:
    result={}
    for k,v in pairs:
        if k in result: raise WitnessAttestationError(f"duplicate JSON key: {k}")
        result[k]=v
    return result

def parse_witness_attestation_envelope(envelope:Mapping[str,Any]|bytes|str)->dict[str,Any]:
    if isinstance(envelope,Mapping): value=dict(envelope)
    elif isinstance(envelope,(bytes,str)):
        encoded=envelope.encode("utf-8") if isinstance(envelope,str) else envelope
        if len(encoded)>MAX_ENVELOPE_BYTES: raise WitnessAttestationError("attestation envelope exceeds size limit")
        try: value=json.loads(encoded.decode("utf-8"),object_pairs_hook=_reject_duplicate_pairs)
        except (UnicodeError,json.JSONDecodeError) as exc:
            raise WitnessAttestationError("attestation envelope is not valid JSON") from exc
    else: raise WitnessAttestationError("attestation envelope must be an object, bytes or string")
    if not isinstance(value,dict) or set(value)!=_ENVELOPE_FIELDS:
        raise WitnessAttestationError("attestation envelope fields mismatch")
    if value["format"]!=ENVELOPE_FORMAT: raise WitnessAttestationError("unsupported attestation envelope format")
    claims=_validate_claims(value["attestation"]); sig=value["signature"]
    if not isinstance(sig,Mapping) or set(sig)!=_SIGNATURE_FIELDS:
        raise WitnessAttestationError("attestation signature fields mismatch")
    if sig["algorithm"]!="Ed25519": raise WitnessAttestationError("unsupported attestation signature algorithm")
    kid=_key_id(sig["key_id"]); encoded_sig=_text(sig["value_base64"],"signature.value_base64",128)
    try: raw=base64.b64decode(encoded_sig,validate=True)
    except (ValueError,binascii.Error) as exc: raise WitnessAttestationError("signature is not valid base64") from exc
    if len(raw)!=64 or base64.b64encode(raw).decode("ascii")!=encoded_sig:
        raise WitnessAttestationError("signature must be canonical 64-byte Ed25519 base64")
    return {"format":ENVELOPE_FORMAT,"attestation":claims,"signature":{"algorithm":"Ed25519","key_id":kid,"value_base64":encoded_sig}}

def _private_key(value:Ed25519PrivateKey|bytes)->Ed25519PrivateKey:
    if isinstance(value,Ed25519PrivateKey): return value
    if isinstance(value,bytes) and len(value)==32: return Ed25519PrivateKey.from_private_bytes(value)
    raise WitnessAttestationError("private_key must be an Ed25519 key or 32 raw private-key bytes")

def sign_witness_attestation(claims:Mapping[str,Any],*,key_id:str,private_key:Ed25519PrivateKey|bytes)->dict[str,Any]:
    normalized=dict(claims); normalized.setdefault("format",CLAIMS_FORMAT)
    validated=_validate_claims(normalized); kid=_key_id(key_id)
    signature=_private_key(private_key).sign(_signing_input(kid,validated))
    return {"format":ENVELOPE_FORMAT,"attestation":validated,"signature":{"algorithm":"Ed25519","key_id":kid,"value_base64":base64.b64encode(signature).decode("ascii")}}

def verify_witness_attestation(envelope:Mapping[str,Any]|bytes|str,*,trust_key:WitnessAttestationTrustKey,expected_witness_id:str|None=None,expected_namespace:str|None=None,expected_intent_id:str|None=None,expected_phase:str|None=None,minimum_witness_revision:int|None=None)->VerifiedWitnessAttestation:
    parsed=parse_witness_attestation_envelope(envelope); claims=parsed["attestation"]; sig=parsed["signature"]
    if claims["witness_id"]!=trust_key.witness_id or sig["key_id"]!=trust_key.key_id:
        raise WitnessAttestationError("attestation signer identity is not the configured trust key")
    fingerprint=hashlib.sha256(trust_key.public_key).hexdigest()
    if fingerprint!=trust_key.public_key_sha256: raise WitnessAttestationError("configured Witness public-key fingerprint mismatch")
    try:
        Ed25519PublicKey.from_public_bytes(trust_key.public_key).verify(
            base64.b64decode(sig["value_base64"],validate=True),
            _signing_input(sig["key_id"],claims))
    except (InvalidSignature,ValueError) as exc:
        raise WitnessAttestationError("Witness attestation signature verification failed") from exc
    if expected_witness_id is not None and claims["witness_id"]!=_identity(expected_witness_id,"expected_witness_id"):
        raise WitnessAttestationError("attestation Witness identity does not match expected context")
    if expected_namespace is not None and claims["namespace_id"]!=_namespace(expected_namespace):
        raise WitnessAttestationError("attestation namespace does not match expected context")
    if expected_intent_id is not None and claims["intent_id"]!=_identity(expected_intent_id,"expected_intent_id"):
        raise WitnessAttestationError("attestation intent does not match expected context")
    if expected_phase is not None:
        p=_text(expected_phase,"expected_phase",16)
        if p not in _PHASES or claims["phase"]!=p: raise WitnessAttestationError("attestation phase does not match expected context")
    if minimum_witness_revision is not None and claims["witness_revision"]<_integer(minimum_witness_revision,"minimum_witness_revision"):
        raise WitnessAttestationError("attestation Witness revision is below the trusted minimum")
    canonical=canonical_witness_attestation_json(parsed)
    return VerifiedWitnessAttestation(
        witness_id=claims["witness_id"],namespace_id=claims["namespace_id"],intent_id=claims["intent_id"],
        intent_sha256=claims["intent_sha256"],phase=claims["phase"],previous_sequence=claims["previous_sequence"],
        previous_root_sha256=claims["previous_root_sha256"],next_sequence=claims["next_sequence"],
        next_root_sha256=claims["next_root_sha256"],operation_id=claims["operation_id"],
        command_digest_sha256=claims["command_digest_sha256"],event_sha256=claims["event_sha256"],
        witness_revision=claims["witness_revision"],head_sequence=claims["head_sequence"],
        head_root_sha256=claims["head_root_sha256"],pending_intent_id=claims["pending_intent_id"],
        signer_key_id=sig["key_id"],signer_public_key_sha256=fingerprint,trust_revision=trust_key.trust_revision,
        attestation_digest=hashlib.sha256(canonical).hexdigest(),canonical_envelope=canonical,
        claims=MappingProxyType(dict(claims)))

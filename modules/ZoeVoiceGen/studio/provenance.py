"""Versioned, unsigned local provenance. Hash integrity is not authenticity.

A sidecar's own digest detects accidental changes, not an attacker able to
rewrite both record and digest. An independently trusted record digest can be
supplied to verify_record. No signatures, C2PA or watermark detection are implied.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
import re

from .store import digest, identifier

SCHEMA = 'zoevoicegen.provenance.v1'
HASH = re.compile(r'^[0-9a-f]{64}$')
BACKEND_KEYS = {'content_backend', 'pitch_backend', 'vocoder_backend'}


def _hash(value):
    if not isinstance(value, str) or not HASH.fullmatch(value):
        raise ValueError('invalid_sha256')
    return value


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode('utf-8')


def _record_digest(record):
    body = {k:v for k,v in record.items() if k != 'record_sha256'}
    return hashlib.sha256(b'ZoeVoiceGen.provenance.v1\x00' + _canonical(body)).hexdigest()


def build_conversion_record(*, artifact_id, profile_id, checkpoint_sha256, source_sha256,
                            output_sha256, backend_config, audio, authorisation_record_id=None,
                            postprocessing=None):
    """Keep legacy conversion fields while making evidence limitations explicit."""
    if not isinstance(artifact_id, str) or not artifact_id.startswith('voice_'):
        raise ValueError('invalid_artifact_id')
    identifier(artifact_id[6:]); identifier(profile_id)
    for value in (checkpoint_sha256, source_sha256, output_sha256): _hash(value)
    if (not isinstance(backend_config, dict) or set(backend_config) != BACKEND_KEYS or
            any(not isinstance(v, str) or not v or len(v) > 128 for v in backend_config.values())):
        raise ValueError('explicit_backend_config_required')
    if not isinstance(audio, dict): raise ValueError('audio_metadata_required')
    if postprocessing is not None and postprocessing != 'source_envelope_attenuation_v1':
        raise ValueError('invalid_postprocessing_method')
    if authorisation_record_id is not None: identifier(authorisation_record_id)
    record = {
        'schema':SCHEMA, 'project':'ZoeVoiceGen', 'project_version':'1.3',
        'operation':'voice_conversion', 'artifact_id':artifact_id, 'profile_id':profile_id,
        'checkpoint_sha256':checkpoint_sha256, 'source_sha256':source_sha256,
        'output_sha256':output_sha256, 'quality_tier':'engineering',
        'synthetic_marking_applied':False, 'input_preprocessing':'voice_isolation_pipeline_cleanup_only',
        'audio':audio,
        'backend':{'name':'ConditionalMelVC', 'family':'engineering_mel_vc', 'config':backend_config},
        'authorisation':{'record_id':authorisation_record_id,
                         'status':'attested' if authorisation_record_id else 'not_recorded', 'verified':False},
        'marking':{'applied':False, 'backend':None, 'detection':'not_run'},
        'evidence':{'signed':False, 'c2pa_embedded':False, 'authenticity':'not_assessed',
                    'speaker_identity':'not_verified', 'binding':'sha256_unsigned_sidecar'},
    }
    if postprocessing is not None:
        record['postprocessing'] = {'method': postprocessing, 'purpose': 'speech_dynamics_only',
                                    'phoneme_alignment': False}
    # Round-trip rejects NaN, non-JSON objects, and mutable aliases into profile state.
    record = json.loads(_canonical(record))
    record['record_sha256'] = _record_digest(record)
    return record


def verify_record(record, output: Path, *, expected_record_sha256=None):
    """Check current-schema bytes and optional externally trusted record digest.

Does not upgrade legacy or unknown schemas, authenticate a speaker, validate
consent, inspect the audio watermark, or verify a signature.
"""
    result = {'ok':False, 'authenticity_verified':False, 'signature_verified':False,
              'speaker_identity_verified':False, 'watermark_detection':'not_run'}
    try:
        if not isinstance(record, dict) or record.get('schema') != SCHEMA:
            raise ValueError('unsupported_provenance_schema')
        stored = _hash(record.get('record_sha256'))
        if not hmac.compare_digest(stored, _record_digest(record)):
            raise ValueError('record_hash_mismatch')
        if expected_record_sha256 is not None and not hmac.compare_digest(stored, _hash(expected_record_sha256)):
            raise ValueError('trusted_record_hash_mismatch')
        # Rebuild from explicit fields to reject rehashed contradictory evidence.
        processing = record.get('postprocessing')
        if processing is not None and not isinstance(processing, dict):
            raise ValueError('invalid_postprocessing')
        expected = build_conversion_record(
            artifact_id=record['artifact_id'], profile_id=record['profile_id'],
            checkpoint_sha256=record['checkpoint_sha256'], source_sha256=record['source_sha256'],
            output_sha256=record['output_sha256'], backend_config=record['backend']['config'],
            audio=record['audio'], authorisation_record_id=record['authorisation']['record_id'],
            postprocessing=processing.get('method') if processing is not None else None)
        if record != expected: raise ValueError('inconsistent_provenance_record')
        if not hmac.compare_digest(record['output_sha256'], digest(Path(output))):
            raise ValueError('output_hash_mismatch')
        return {**result, 'ok':True, 'reason':'hashes_match',
                'trusted_record_bound':expected_record_sha256 is not None}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        return {**result, 'reason':str(exc)[:160]}

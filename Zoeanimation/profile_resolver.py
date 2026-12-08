"""Private approved profile recipes; never supplied by an HTTP caller."""
from contextlib import closing
from dataclasses import asdict
import json

from .checkpoint_selection import CheckpointSelection
from .reviewed_job import encode_reviewed_job, decode_reviewed_job
from .resource_budget import Budget, Configuration
from .runtime_selection import RuntimeSelection


def store_recipe(db, profile, digest):
    payload = dict(profile_id=profile.profile_id, preset=profile.preset, fps=profile.fps,
                   steps=profile.steps, checkpoint=asdict(profile.checkpoint),
                   reviewed=encode_reviewed_job(profile.checkpoint, dict(profile.external), profile.review),
                   runtime=asdict(profile.runtime), budget=asdict(profile.budget))
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if len(raw.encode()) > 65536:
        raise ValueError('Profile recipe too large')
    db.execute('''CREATE TABLE IF NOT EXISTS approved_profile_recipe (
        profile_id TEXT PRIMARY KEY REFERENCES approved_generation_profile(profile_id),
        digest TEXT NOT NULL, recipe TEXT NOT NULL)''')
    existing = db.execute('SELECT digest,recipe FROM approved_profile_recipe WHERE profile_id=?', (profile.profile_id,)).fetchone()
    if existing is None:
        db.execute('INSERT INTO approved_profile_recipe VALUES(?,?,?)', (profile.profile_id,digest,raw))
    elif existing['digest'] != digest or existing['recipe'] != raw:
        raise ValueError('Existing profile recipe changed')


def resolve_profile(queue, profile_id, expected_digest):
    from .generation_profiles import GenerationProfile, profile_digest
    with closing(queue._connect()) as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='approved_profile_recipe'").fetchone()
        row = db.execute('''SELECT r.recipe FROM approved_profile_recipe r JOIN approved_generation_profile p
            ON p.profile_id=r.profile_id AND p.digest=r.digest WHERE r.profile_id=? AND r.digest=?''', (profile_id,expected_digest)).fetchone() if table else None
    if row is None or not isinstance(row['recipe'], str) or len(row['recipe'].encode()) > 65536:
        raise ValueError('No matching approved profile recipe')
    value = json.loads(row['recipe'])
    checkpoint = CheckpointSelection(**value['checkpoint'])
    external, review = decode_reviewed_job(checkpoint, value['reviewed'])
    budget = dict(value['budget'])
    budget['configuration'] = Configuration(**budget['configuration'])
    profile = GenerationProfile(value['profile_id'], value['preset'], value['fps'], value['steps'], checkpoint,
                                tuple(sorted(external.items())), review, RuntimeSelection(**value['runtime']), Budget(**budget))
    if profile.profile_id != profile_id or profile_digest(profile) != expected_digest:
        raise ValueError('Approved profile recipe changed')
    return profile

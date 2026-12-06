"""Additive review of the physics-core cut, independent of the live Git index."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from io import BytesIO
import json
from pathlib import PurePosixPath
import zipfile

MANIFEST = 'tests/fixtures/physics_core_current_v2.json'
ARCHIVE = 'tests/fixtures/physics_core_prior_v1.zip'
MANIFEST_SHA256 = 'cabd977ceef2fbd73e131588621d01720a22fd9f1d56dc61d3154fb289bb98f1'
BASE = 'd3d35302a247beab166ab1fe4da40c9bac61fe15'
_prior = ContextVar('reviewed_physics_core_prior', default=None)


@contextmanager
def prior_sources(entries):
    """Supply exact historical bytes only while traversing the old scope."""
    key = _prior.set(entries)
    try:
        yield
    finally:
        _prior.reset(key)


def read_version(target, name):
    prior = _prior.get()
    if prior is not None and name in prior:
        return prior[name]
    return target.read_bytes()


@lru_cache(maxsize=2)
def _parse(raw, archive):
    from mdff_usability_source_scope import digest, safe_name, unique

    scope = json.loads(raw, object_pairs_hook=unique)
    assert set(scope) == {'schema', 'parent', 'reviewed_commit', 'changes', 'files', 'prior_sha256'}, (
        'Unsupported physics-core registration schema')
    assert type(scope['schema']) is int and scope['schema'] == 1
    assert scope['parent'] == BASE
    assert _hex(scope['reviewed_commit'], 40)
    assert digest(archive, 'raw') == scope['prior_sha256'], 'Unreviewed physics-core prior archive: '+ARCHIVE
    for path, entry in scope['files'].items():
        safe_name(path)
        assert set(entry) == {'mode', 'sha256'} and entry['mode'] in {'canonical', 'raw'}
        assert _hex(entry['sha256'], 64), 'Malformed current identity: '+path
    for path, successor in scope['changes'].items():
        safe_name(path)
        if successor is not None:
            assert safe_name(successor) in scope['files'], 'Unregistered successor: '+path
    with zipfile.ZipFile(BytesIO(archive)) as z:
        paths = z.namelist()
        assert len(paths) == len(set(paths)) and set(paths) == set(scope['changes']), (
            'Unauthorized/missing physics-core prior files')
        return scope, {path:z.read(path) for path in paths}


def _hex(value, size):
    return isinstance(value, str) and len(value) == size and all(x in '0123456789abcdef' for x in value)


def load(root, overrides=None):
    from mdff_usability_source_scope import digest, read

    raw = read(root, MANIFEST, overrides)
    assert digest(raw) == MANIFEST_SHA256, 'Unreviewed physics-core registration: '+MANIFEST
    archive = read(root, ARCHIVE, overrides)
    return _parse(raw, archive)


def live_paths(scope, legacy_paths):
    changes = scope['changes']
    return ({changes.get(path, path) for path in legacy_paths} - {None}) | set(scope['files']) | {MANIFEST, ARCHIVE}


def current_path(root, path):
    """The live owner of a reviewed slot, or None for deliberately retired code."""
    from mdff_usability_source_scope import READABILITY_RENAMES

    path = str(PurePosixPath(path))
    path = READABILITY_RENAMES.get(path, path)
    scope, _ = load(root)
    return scope['changes'].get(path, path)

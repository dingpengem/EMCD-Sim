"""Prove the registration came from reviewed Git revisions, not disk bytes."""
from io import BytesIO
from pathlib import Path
import subprocess

from mdff_usability_source_scope import digest
from physics_core_scope import BASE, load

ROOT = Path(__file__).resolve().parents[1]


def test_registered_refactor_bytes_are_from_the_reviewed_git_revisions():
    scope, prior = load(ROOT)
    names = [(BASE, path) for path in prior]
    names.extend((scope['reviewed_commit'], path) for path in scope['files'])
    stream = BytesIO(subprocess.check_output(
        ['git', '--no-optional-locks', 'cat-file', '--batch'], cwd=ROOT,
        input=''.join(f'{revision}:{path}\n' for revision, path in names).encode('utf-8')))
    for revision, path in names:
        header = stream.readline().split()
        assert len(header) == 3 and header[1] == b'blob', path
        raw = stream.read(int(header[2]))
        assert stream.read(1) == b'\n'
        if revision == BASE:
            assert raw == prior[path], path
        else:
            entry = scope['files'][path]
            assert digest(raw, entry['mode']) == entry['sha256'], path
    assert not stream.read()

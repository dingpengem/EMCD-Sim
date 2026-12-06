"""Verify the beta.3 document identities without freezing the live guides."""
import subprocess

import pytest

from mdff_usability_source_scope import RELEASE_DOCUMENTS, ROOT, digest, readability_scope


@pytest.mark.parametrize('path', sorted(RELEASE_DOCUMENTS))
def test_registered_release_document_matches_its_git_revision(path):
    scope, _ = readability_scope()
    entry = scope['files'][path]
    revision = 'd3d35302a247beab166ab1fe4da40c9bac61fe15'
    historical = subprocess.check_output(['git', 'show', f'{revision}:{path}'], cwd=ROOT)
    assert digest(historical, entry['mode']) == entry['sha256']

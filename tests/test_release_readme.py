"""Check the frozen beta.3 release README without freezing the live guide."""
import subprocess

from mdff_usability_source_scope import RELEASE_README, ROOT, digest, readability_scope


def test_registered_release_readme_matches_its_git_revision():
    scope, _ = readability_scope()
    entry = scope['files'][RELEASE_README]
    revision = 'd3d35302a247beab166ab1fe4da40c9bac61fe15'
    historical = subprocess.check_output(['git', 'show', f'{revision}:{RELEASE_README}'], cwd=ROOT)
    assert digest(historical, entry['mode']) == entry['sha256']

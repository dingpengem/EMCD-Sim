"""Saved replay exercises the actual calculation and project writer without Qt."""
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
import pytest

from emcd_sim.cli import main
from emcd_sim.crystal_geometry.structure import Structure
from emcd_sim.forward_pipeline import calculate
from emcd_sim.forward_settings import NiForwardSettings
from emcd_sim.gui import project_io as io
from emcd_sim.provenance import reference_source
from emcd_sim.study_presets import nickel_geometry_settings


@pytest.fixture
def calculation(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    source = data / 'Ni_fm.xmcd'
    shutil.copyfile(reference_source(), source)
    config = NiForwardSettings(source=str(source), source_sha256=io.sha256(source), axis_declared=True,
                               grid=9, depth=9, angular_maps=False, energy_scope='edges')
    settings = nickel_geometry_settings(thickness=1., beam_cutoff=.9, potential_cutoff=1.8)
    result = calculate(Structure.nickel(), settings, config)
    relative = '../data/Ni_fm.xmcd'
    for entry in (result, *result['methods'].values()):
        entry['config'] = replace(entry['config'], source=relative)
        entry['metadata']['mdff']['source'] = relative
    manifest = io.save_project(result, tmp_path / 'saved') / 'project.json'
    return result, manifest, source


def test_headless_replay_resolves_saved_relative_source(calculation, tmp_path):
    result, manifest, _ = calculation
    manifest = manifest.rename(manifest.with_name('saved-calculation.json'))
    original = manifest.read_bytes()
    output = tmp_path / 'rerun'
    other_directory = tmp_path / 'unrelated'
    other_directory.mkdir()
    env = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1] / 'src'),
           'QT_QPA_PLATFORM': 'no-qt-platform', 'OPENBLAS_NUM_THREADS': '1'}
    guard = """
import sys
class NoQt:
    def find_spec(self, name, *args):
        if name == "PySide6" or name.startswith("PySide6."):
            raise AssertionError("headless replay imported Qt")
sys.meta_path.insert(0, NoQt())
from emcd_sim.cli import main
raise SystemExit(main())
"""
    run = subprocess.run([sys.executable, '-B', '-c', guard, 'run', str(manifest),
                          '--output', str(output)], cwd=other_directory, env=env,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    assert str(output) in run.stdout
    assert manifest.read_bytes() == original
    fresh = io.load_project(output)
    assert not io.rerun_reason(fresh)
    assert fresh['settings'] == result['settings']
    for key in ('energy_ev', 'I_A_plus', 'I_B_plus', 'I_A_minus', 'I_B_minus'):
        np.testing.assert_allclose(fresh['spectra'][key], result['spectra'][key], rtol=1e-12, atol=1e-14)


def test_collection_tells_user_to_select_one_calculation(tmp_path, capsys):
    manifest = tmp_path / 'project.json'
    manifest.write_text(json.dumps({'kind': 'configuration', 'calculations': [{'id': 'example'}]}))
    output = tmp_path / 'new'
    assert main(['run', str(manifest), '--output', str(output)]) != 0
    assert 'calculations/<id>/project.json' in capsys.readouterr().err
    assert not output.exists()


def test_replay_refuses_existing_output(calculation, tmp_path, capsys):
    _, manifest, _ = calculation
    output = tmp_path / 'existing'
    output.mkdir()
    assert main(['run', str(manifest), '--output', str(output)]) != 0
    assert 'Output already exists' in capsys.readouterr().err
    assert not list(output.iterdir())


def test_project_writer_refuses_output_created_during_save(calculation, tmp_path):
    result, _, _ = calculation
    output = tmp_path / 'new'

    def progress(stage):
        if stage == 'Finalizing complete project':
            output.mkdir()
            (output / 'keep.txt').write_text('existing work')

    with pytest.raises(FileExistsError, match='appeared during Save As'):
        io.save_project(result, output, progress=progress)
    assert (output / 'keep.txt').read_text() == 'existing work'
    assert not (output / 'project.json').exists()


def test_missing_source_reports_resolved_path(calculation, tmp_path, capsys):
    _, manifest, source = calculation
    source.unlink()
    output = tmp_path / 'new'
    assert main(['run', str(manifest), '--output', str(output)]) != 0
    error = capsys.readouterr().err
    assert 'locate the original source' in error and str(source) in error
    assert not output.exists()


def test_retired_processing_is_not_silently_replaced(calculation, tmp_path, capsys):
    _, manifest, _ = calculation
    meta = manifest.with_name('metadata.json')
    metadata = json.loads(meta.read_text(encoding='utf-8'))
    metadata['mdff']['correction'] = True
    meta.write_text(json.dumps(metadata), encoding='utf-8')
    record = json.loads(manifest.read_text(encoding='utf-8'))
    record['files'][meta.name] = io.sha256(meta)
    manifest.write_text(json.dumps(record), encoding='utf-8')
    output = tmp_path / 'new'
    assert main(['run', str(manifest), '--output', str(output)]) != 0
    assert 'retired XMCD post-edge scaling' in capsys.readouterr().err
    assert not output.exists()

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


@pytest.mark.parametrize('value', ['0', '0.099', '1000.1', 'nan', 'inf', 'invalid'])
def test_thickness_override_rejects_invalid_values(tmp_path, capsys, value):
    output = tmp_path / 'new'
    with pytest.raises(SystemExit) as error:
        main(['run', str(tmp_path / 'input.json'), '--thickness-nm', value, '--output', str(output)])
    assert error.value.code == 2
    assert '0.1 to 1000 nm inclusive' in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize('value', [0.1, 1000.0])
def test_thickness_override_allows_gui_endpoints(monkeypatch, value):
    received = []
    monkeypatch.setattr('emcd_sim.cli._run', lambda *args, thickness_nm, **kwargs: received.append(thickness_nm))
    assert main(['run', 'input.json', '--thickness-nm', str(value), '--output', 'new']) == 0
    assert received == [value]


def test_thickness_override_applies_before_calculation_and_persists(calculation, tmp_path):
    original, manifest, _ = calculation
    before = manifest.read_bytes()
    output = tmp_path / 'override'
    assert main(['run', str(manifest), '--thickness-nm', '20', '--output', str(output)]) == 0
    fresh = io.load_project(output)
    assert fresh['settings'] == replace(original['settings'], thickness=20.)
    expected = {'thickness_nm': {'original': 1., 'effective': 20.}}
    assert fresh['metadata']['replay_overrides'] == expected
    for method in fresh['methods'].values():
        assert method['metadata']['replay_overrides'] == expected
        assert method['settings'].thickness == 20.
        assert method['depth_nm'][-1] == 20.
    assert not np.array_equal(fresh['spectra']['I_A_plus'], original['spectra']['I_A_plus'])
    assert manifest.read_bytes() == before


def test_explicit_original_thickness_matches_plain_replay(calculation, tmp_path):
    original, manifest, _ = calculation
    plain, same = tmp_path / 'plain', tmp_path / 'same'
    assert main(['run', str(manifest), '--output', str(plain)]) == 0
    assert main(['run', str(manifest), '--thickness-nm', str(original['settings'].thickness),
                 '--output', str(same)]) == 0
    a, b = map(io.load_project, (plain, same))
    assert a['settings'] == b['settings']
    assert 'replay_overrides' not in a['metadata']
    for key in a['spectra']:
        np.testing.assert_array_equal(a['spectra'][key], b['spectra'][key])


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


def test_zero_mistilt_matches_plain_replay(calculation, tmp_path):
    _, manifest, _ = calculation
    plain, zero = tmp_path / 'plain', tmp_path / 'zero'
    assert main(['run', str(manifest), '--output', str(plain)]) == 0
    assert main(['run', str(manifest), '--mistilt-x-mrad', '0', '--mistilt-y-mrad', '0',
                 '--output', str(zero)]) == 0
    a, b = map(io.load_project, (plain, zero))
    assert a['settings'] == b['settings']
    tilt = b['metadata']['replay_overrides']['mistilt_mrad']
    assert tilt['reference_tilt_mrad'] == tilt['effective_tilt_mrad'] == list(a['settings'].tilt)
    assert tilt['requested_offset_mrad'] == [0., 0.]
    assert tilt['s_g_cycles_per_angstrom'] == a['metadata']['s_target']
    for key, value in a['spectra'].items():
        assert value.tobytes() == b['spectra'][key].tobytes()


@pytest.mark.parametrize('yaml_input, x, y', [
    (False, -2.5, None), (False, None, 15.), (False, -2.5, 15.),
    (True, -2.5, None), (True, None, 15.), (True, -2.5, 15.),
])
def test_mistilt_with_thickness_preserves_signed_axes(calculation, tmp_path, monkeypatch, yaml_input, x, y):
    original, manifest, _ = calculation
    manifest_bytes = manifest.read_bytes()
    recipe_bytes = None
    input_path = manifest
    if yaml_input:
        input_path = tmp_path / 'ni.yaml'
        input_path.write_text('project: saved/project.json\ngeometry:\n  tilt_mrad: [2, 3]\n'
                              '  thickness_nm: 8\n  exact_bragg: true\n', encoding='utf-8')
        recipe_bytes = input_path.read_bytes()
    unrelated = tmp_path / 'another-cwd'
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    output = tmp_path / 'offset'
    args = ['run', str(input_path), '--thickness-nm', '33', '--output', str(output)]
    args.extend(f'--mistilt-{axis}-mrad={v}' for axis, v in (('x', x), ('y', y)) if v is not None)
    assert main(args) == 0
    fresh = io.load_project(output)
    updates = fresh['metadata']['replay_overrides']
    assert updates['thickness_nm'] == {'original': 8. if yaml_input else 1., 'effective': 33.}
    assert fresh['settings'].thickness == 33. == fresh['depth_nm'][-1]
    dx, dy = x or 0., y or 0.
    tilt = updates['mistilt_mrad']
    assert tilt['requested_offset_mrad'] == [dx, dy]
    reference = tilt['reference_tilt_mrad']
    assert tilt['effective_tilt_mrad'] == list(fresh['settings'].tilt)
    np.testing.assert_allclose(fresh['settings'].tilt, np.asarray(reference) + [dx, dy], rtol=0, atol=1e-13)
    g = np.asarray(fresh['metadata']['g'])[fresh['metadata']['beam_hkl'].index([2, 0, 0])]
    s_g = tilt['s_g_cycles_per_angstrom']
    assert s_g == fresh['metadata']['s_target']
    if yaml_input:
        assert reference[1] == 3.
        np.testing.assert_allclose(s_g, float(np.dot(g, [dx, dy])) * 1e-3, rtol=0, atol=1e-14)
        assert input_path.read_bytes() == recipe_bytes
    else:
        assert reference == list(original['settings'].tilt)
        np.testing.assert_allclose(s_g - original['metadata']['s_target'],
                                   float(np.dot(g, [dx, dy])) * 1e-3, rtol=0, atol=1e-14)
    assert manifest.read_bytes() == manifest_bytes


def test_replay_does_not_apply_mistilt_twice(calculation, tmp_path):
    _, manifest, _ = calculation
    offset, replay = tmp_path / 'offset', tmp_path / 'replay'
    assert main(['run', str(manifest), '--mistilt-x-mrad=-3', '--mistilt-y-mrad', '15',
                 '--output', str(offset)]) == 0
    assert main(['run', str(offset / 'project.json'), '--output', str(replay)]) == 0
    a, b = map(io.load_project, (offset, replay))
    assert a['settings'] == b['settings']
    assert a['metadata']['s_target'] == b['metadata']['s_target']
    for key, value in a['spectra'].items():
        assert value.tobytes() == b['spectra'][key].tobytes()


@pytest.mark.parametrize('value', ['nan', '-inf', 'invalid'])
def test_mistilt_rejects_nonfinite_or_invalid_offsets(tmp_path, capsys, value):
    with pytest.raises(SystemExit) as err:
        main(['run', 'input.json', '--mistilt-x-mrad='+value, '--output', str(tmp_path / 'new')])
    assert err.value.code == 2
    assert 'finite signed offset' in capsys.readouterr().err
    assert not (tmp_path / 'new').exists()


@pytest.fixture
def standalone_fe_inputs(tmp_path):
    import yaml

    inputs = tmp_path / 'inputs'
    inputs.mkdir()
    cif = inputs / 'fe.cif'
    shutil.copyfile(Path(__file__).resolve().parent / 'fixtures' / 'alpha_Fe_bcc_Im-3m.cif', cif)
    (inputs / 'fe.xmcd').write_text('#ENERGY(eV) RIGHT_POL(RP) LEFT_POL(LP) XMCD XAS\n'
                                  '680 1 1 0 2\n688.793 2 1 1 3\n701.166 1 3 -2 4\n710 1 1 0 2\n',
                                  encoding='ascii')
    doc = dict(
        structure=cif.name,
        geometry=dict(zone=[0, 1, 7], target=[2, 0, 0], voltage_kv=300, thickness_nm=3,
                      beam_cutoff=1.2, potential_cutoff=2.4, exact_bragg=True, tilt_mrad=[1., 0.]),
        xmcd=dict(path='fe.xmcd', element='Fe', edge='L2,3', selected_ev={'L3': 688.793, 'L2': 701.166},
                  magnetization_crystal=[0., 1., 7.], handedness='RP_minus_LP_in_declared_axis'),
        detector=dict(centers=[[.35, .35], [.35, -.35]], radius=.11, halfwidth=.6, grid=9, subpixels=4),
        solver=dict(propagation='bloch', channeling_model='double', depth=9,
                    energy_scope='edges', angular_maps=False),
    )
    recipe = inputs / 'fe.yaml'
    recipe.write_text(yaml.safe_dump(doc), encoding='utf-8')
    return recipe


def test_standalone_yaml_uses_no_saved_project_and_preserves_effective_tilt(standalone_fe_inputs, tmp_path,
                                                                         monkeypatch):
    recipe = standalone_fe_inputs
    before = {p.name: p.read_bytes() for p in recipe.parent.iterdir()}
    assert before.keys() == {'fe.yaml', 'fe.cif', 'fe.xmcd'}
    cwd = tmp_path / 'unrelated'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    output = tmp_path / 'fresh-result'
    actual_load = io.load_project
    loaded = []

    def validate_new_output_only(path, *args, **kwargs):
        path = Path(path)
        assert path.parent == output.parent and path.name.startswith('.r_')
        loaded.append(path)
        return actual_load(path, *args, **kwargs)

    monkeypatch.setattr(io, 'load_project', validate_new_output_only)
    assert main(['run', str(recipe), '--thickness-nm', '20', '--mistilt-x-mrad', '-2.5',
                 '--mistilt-y-mrad', '15', '--output', str(output)]) == 0
    assert len(loaded) == 1  # The save transaction validates only its newly emitted files.
    fresh = actual_load(output)
    assert fresh['settings'].thickness == fresh['depth_nm'][-1] == 20.
    assert fresh['settings'].zone == (0, 1, 7)
    assert fresh['config'].model == 'xmcd' and fresh['config'].channeling_model == 'double'
    assert fresh['config'].ionizing_element == 'Fe' and fresh['config'].provider_schema == 1
    np.testing.assert_array_equal(fresh['spectra']['energy_ev'], [688.793, 701.166])
    tilt = fresh['metadata']['replay_overrides']['mistilt_mrad']
    assert tilt['requested_offset_mrad'] == [-2.5, 15.]
    assert tilt['effective_tilt_mrad'] == list(fresh['settings'].tilt)
    assert fresh['settings'].tilt == (tilt['reference_tilt_mrad'][0] - 2.5, 15.)
    np.testing.assert_allclose(tilt['s_g_cycles_per_angstrom'], -0.0025 * 2 / 2.8665, atol=1e-14, rtol=0)
    assert not io.rerun_reason(fresh)
    assert {p.name: p.read_bytes() for p in recipe.parent.iterdir()} == before


def test_standalone_yaml_identifies_missing_xmcd_file(standalone_fe_inputs, tmp_path, capsys):
    recipe = standalone_fe_inputs
    (recipe.parent / 'fe.xmcd').unlink()
    output = tmp_path / 'new'
    assert main(['run', str(recipe), '--output', str(output)]) != 0
    assert 'YAML xmcd.path file not found' in capsys.readouterr().err
    assert not output.exists()


@pytest.mark.parametrize('shared_mdff', [True, False])
def test_export_and_run_relocated_multisite(tmp_path, monkeypatch, shared_mdff):
    import yaml

    from emcd_sim.magnetic_sites.site_groups import MultiSiteIonization
    from test_multisite_forward import configuration
    from test_multisite_numerical_validation import case

    original = tmp_path / 'original'
    original.mkdir()
    structure, settings, original_sites, _, windows = case(original, 'Fe3O4')
    up, down, _oxygen = original_sites.groups
    if shared_mdff:
        reference = replace(up.mdff_reference, magnetization=down.magnetization, pair_reversed=True)
        down = replace(down, mdff_reference=reference)
    sites = MultiSiteIonization(structure, (up, down))
    windows = {group.group_id: windows[group.group_id] for group in sites.groups}
    config = configuration(channeling_model='double', selected_edges=(('Fe(A):L3', 710.),))
    fresh = calculate(structure, settings, config, sites=sites, energy_windows=windows,
                      reverse_magnetization=True)
    manifest = io.save_project(fresh, original / 'saved') / 'project.json'
    before = manifest.read_bytes()

    export = tmp_path / 'bundle'
    assert main(['export-input', str(manifest), '--output', str(export)]) == 0
    assert main(['export-input', str(manifest), '--output', str(export)]) != 0
    assert manifest.read_bytes() == before
    contents = {'input.yaml', 'crystal.json', 'mdff-1.json'}
    if not shared_mdff:
        contents.add('mdff-2.json')
    assert {p.name for p in export.iterdir()} == contents
    document = yaml.safe_load((export / 'input.yaml').read_text(encoding='utf-8'))
    assert 'project' not in document
    assert document['structure'] == 'crystal.json'
    groups = document['multisite']['groups']
    assert [(g['id'], g['indices'], g['magnetization_crystal']) for g in groups] == [
        ('Fe(A)', [0], [0., 0., 1.]), ('Fe(B)', [1, 2], [0., 0., -1.])]
    assert [(g['mdff']['path'], g['mdff']['pair_reversed']) for g in groups] == [
        ('mdff-1.json', False), ('mdff-1.json' if shared_mdff else 'mdff-2.json', shared_mdff)]

    relocated = tmp_path / 'moved-inputs'
    shutil.copytree(export, relocated)
    cwd = tmp_path / 'unrelated'
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    output = tmp_path / 'new-run'
    actual_load = io.load_project

    def validate_new_result_only(path, *args, **kwargs):
        assert Path(path).parent == output.parent and Path(path).name.startswith('.r_')
        return actual_load(path, *args, **kwargs)

    monkeypatch.setattr(io, 'load_project', validate_new_result_only)
    assert main(['run', str(relocated / 'input.yaml'), '--output', str(output)]) == 0
    loaded = actual_load(output)
    assert not io.rerun_reason(loaded)
    assert loaded['settings'] == settings
    assert loaded['configuration']['reverse_magnetization'] is True
    assert loaded['structure_snapshot']['species'] == ['Fe'] * 3 + ['O'] * 4
    assert loaded['metadata']['multisite']['selected_atom_count'] == 3
    for saved, result in [(fresh, loaded)] + [(fresh['groups'][name], loaded['groups'][name])
                                              for name in ('Fe(A)', 'Fe(B)')]:
        assert saved['spectra'].keys() == result['spectra'].keys()
        for key in saved['spectra']:
            np.testing.assert_array_equal(saved['spectra'][key], result['spectra'][key])
        assert saved['maps'].keys() == result['maps'].keys()
        for edge, maps in saved['maps'].items():
            for key in maps:
                np.testing.assert_array_equal(maps[key], result['maps'][edge][key])

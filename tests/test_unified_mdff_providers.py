"""Independent Part 1B compatibility and element-independent source contracts."""
from reference_imports import relocate_physics_imports
from emcd_sim.forward_pipeline import calculate
from dataclasses import asdict,replace
from pathlib import Path
import hashlib,json,subprocess,sys,types
import numpy as np
import pytest
from ase import Atoms
from emcd_sim.inelastic_transitions import source_providers as forward
from emcd_sim.crystal_geometry.structure import Structure, Settings
from emcd_sim.gui.project_io import config_from_dict,save_project,load_project,rerun_reason
from emcd_sim.inelastic_transitions.imported_tensor import ImportedMDFF, CONVENTION
from emcd_sim.historical_ni import NiLocalConfig,ni_local_transitions
from emcd_sim.inelastic_transitions.tensors import dipole_tensor_from_transitions
from single_element_helpers import write_source
from test_atomic_ionization import parameter_file


@pytest.mark.parametrize('sign',[1,-1])
@pytest.mark.parametrize('radial',[None,.04,-.04,1e-13])
def test_ni_atomic_against_immutable_part1_implementation(sign,radial):
    name='emcd_sim._part1_atomic_reference'
    module=types.ModuleType(name);module.__package__='emcd_sim';sys.modules[name]=module
    raw=subprocess.check_output(['git','show','52b36ee41e20aed5a86fb37db56ca372fac936f8:src/emcd_sim/ni_local_mdff.py'])
    exec(compile(relocate_physics_imports(raw, module.__package__),'immutable_part1_ni_atomic','exec'),module.__dict__)
    cfg=NiLocalConfig(crystal_field_10dq_ev=1.2,exchange_split_ev=.37,eg_up_holes=0,t2g_down_holes=.8)
    old=module.ni_local_transitions(module.NiLocalConfig(**asdict(cfg)),radial_override_angstrom=radial,magnetization_sign=sign)
    new=ni_local_transitions(cfg,radial_override_angstrom=radial,magnetization_sign=sign)
    for key in ('energy_ev','dipoles_angstrom','weights','edge','site'):
        np.testing.assert_array_equal(getattr(old,key),getattr(new,key))
    assert old.source==new.source
    e=np.linspace(840,882,121)
    np.testing.assert_array_equal(dipole_tensor_from_transitions(old,e,.8).tensor_angstrom2_per_ev,
                                  dipole_tensor_from_transitions(new,e,.8).tensor_angstrom2_per_ev)


def oxygen_source(path):
    original=write_source(path)
    d=json.loads(original.read_text());d.update(element='O',edge='K',selected_ev={'K':710.})
    original.write_text(json.dumps(d),encoding='utf-8')
    return original


@pytest.mark.parametrize('channel',['single','double'])
def test_non_3d_single_edge_shared_bw_ms_and_project(tmp_path,channel):
    path=oxygen_source(tmp_path/'synthetic_o_k.json')
    cfg=forward.settings_for_source(path,channeling_model=channel,propagation='both',energy_scope='edges',
        grid=9,depth=9,subpixels=8,fft_grid=16,slice_step=.01,halfwidth=.7,
        centers=((.2,.2),(.2,-.2)),radius=.12,worker_mode='manual',parallel_workers=1)
    structure=Structure(Atoms('O',cell=np.eye(3)*4,scaled_positions=[[0,0,0]],pbc=True),'Synthetic O K algebra test; energies not physical O spectroscopy')
    settings=Settings(zone=(0,0,1),target=(1,0,0),thickness=.2,beam_cutoff=.6,potential_cutoff=1.2,tilt=(-5.5866881404, 0.0))
    assert not forward.material_reason(structure,cfg)
    np.testing.assert_array_equal(forward.energy_grid(cfg),[710.])
    result=calculate(structure,settings,cfg)
    assert set(result['maps'])=={'K'}
    assert set(result['comparison']['edges'])=={'K'}
    for r in result['methods'].values():
        assert np.isfinite(r['spectra']['I_A_plus']).all()
        assert r['spectra']['I_A_plus'].min()>=0
    save_project(result,tmp_path/'project')
    restored=load_project(tmp_path/'project')
    assert set(restored['maps'])=={'K'} and restored['config']==result['config']
    np.testing.assert_array_equal(restored['spectra']['I_A_plus'],result['spectra']['I_A_plus'])


def xmcd_source(tmp_path,element='O',edge='K'):
    e=np.linspace(704,730,17);n=.3+np.exp(-((e-710)/2)**2);m=.04*np.exp(-((e-710)/2)**2)
    path=tmp_path/'original.xmcd';np.savetxt(path,np.column_stack((e,n+m,n-m,2*m,2*n)))
    declaration=dict(element=element,edge=edge,selected_ev={'K':710.},magnetization_crystal=[0,0,1],
        handedness='RP_minus_LP_in_declared_axis',eta=1.,beta=1.,normalization='source_max_nonmagnetic',convention=CONVENTION,
        source='Original synthetic non-3d K-edge fixture',validity='Mathematical software test only; not material spectroscopy',status='synthetic',
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),reference_tensor_scale_angstrom2_per_ev=1.,
        magnetic_state='uniform_fm',reversal_assumption='axisymmetric_XMCD_odd_shared_XAS')
    return path,declaration


@pytest.mark.parametrize('kind',['manual','atomic','xmcd'])
def test_provider_declaration_validation_and_preparation_without_qt(tmp_path,kind):
    if kind=='manual':path=write_source(tmp_path/'manual.json');declaration=None
    elif kind=='atomic':path=parameter_file(tmp_path/'atomic.json');declaration=None
    else:path,declaration=xmcd_source(tmp_path)
    program=r'''
import builtins, json, sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
original_import = builtins.__import__
def headless_import(name, *args, **kwargs):
    if name.split('.')[0] in ('PySide6','PySide2','PyQt6','PyQt5'):
        raise AssertionError('Provider workflow imported Qt')
    if name=='emcd_sim.gui' or name.startswith('emcd_sim.gui.'):
        raise AssertionError('Provider workflow imported GUI execution/persistence')
    return original_import(name, *args, **kwargs)
builtins.__import__ = headless_import
import numpy as np
from ase import Atoms
from emcd_sim.inelastic_transitions.source_providers import (settings_for_source, settings_for_provider,
    source_for, prepare_provider, bind_group_direction)
kind, path, declaration = json.loads(sys.argv[1])
controls = dict(energy_scope='edges', grid=9, depth=3, subpixels=4,
    centers=((.2837684449489217,.2837684449489217),(.2837684449489217,-.2837684449489217)),radius=.0908059024)
cfg = (settings_for_source(path, **controls) if kind == 'manual' else
       settings_for_provider(path, kind, declaration, **controls))
source = source_for(cfg)
provider = prepare_provider(cfg)
structure = SimpleNamespace(atoms=Atoms(cfg.ionizing_element, cell=[3]*3, pbc=True), elastic_reason='')
assert provider.declared and not provider.material_reason(structure)
assert tuple(provider.sites(structure).indices) == (0,)
energy = provider.energy_grid()
actual = provider.tensors(energy, np.eye(3))
expected = source.tensors(energy, np.eye(3), cfg.magnetization)
for a, b in zip(actual, expected):
    np.testing.assert_array_equal(a.tensor_angstrom2_per_ev, b.tensor_angstrom2_per_ev)
provider.revalidate_source()
if kind == 'manual':
    opposite = tuple(-np.asarray(cfg.magnetization))
    bound = bind_group_direction(('site', cfg.ionizing_element, (0,), opposite, cfg))
    reversed_pair = prepare_provider(bound).tensors(energy, np.eye(3))
    np.testing.assert_array_equal(actual[0].tensor_angstrom2_per_ev, reversed_pair[1].tensor_angstrom2_per_ev)
try:
    source_for(replace(cfg, ionizing_element='Ni'))
except ValueError:
    pass
else:
    raise AssertionError('Provider accepted another material declaration')
Path(path).write_bytes(Path(path).read_bytes()+b'\n')
try:
    source_for(cfg)
except ValueError:
    pass
else:
    raise AssertionError('Provider accepted changed source identity')
bad = Path(path).with_name('invalid.json');bad.write_text('{}')
try:
    settings_for_source(bad)
except ValueError:
    pass
else:
    raise AssertionError('Provider accepted an invalid source')
assert not any(n == 'PySide6' or n.startswith('PySide6.') for n in sys.modules)
assert not any(n=='emcd_sim.gui' or n.startswith('emcd_sim.gui.') for n in sys.modules)
'''
    completed=subprocess.run([sys.executable,'-B','-c',program,json.dumps((kind,str(path),declaration))],
        capture_output=True,text=True,timeout=60)
    assert completed.returncode==0,completed.stdout+completed.stderr


def test_historical_ni_eligibility_without_gui_geometry():
    program='''
import builtins
from types import SimpleNamespace
original_import = builtins.__import__
def headless_import(name, *args, **kwargs):
    if name == 'PySide6' or name.startswith('PySide6.') or name == 'gui.geometry' or name == 'emcd_sim.gui.geometry':
        raise AssertionError('Ni eligibility imported GUI geometry')
    return original_import(name, *args, **kwargs)
builtins.__import__ = headless_import
from ase.build import bulk
from emcd_sim.historical_ni import material_reason
atoms = bulk('Ni','fcc',a=3.524,cubic=True)
assert not material_reason(SimpleNamespace(atoms=atoms,elastic_reason=''))
atoms[0].symbol='Cr'
assert 'requires Ni' in material_reason(SimpleNamespace(atoms=atoms,elastic_reason=''))
atoms[0].symbol='Ni';atoms.positions[0,0]+=.01
assert 'verified conventional FCC Ni cell' in material_reason(SimpleNamespace(atoms=atoms,elastic_reason=''))
'''
    completed=subprocess.run([sys.executable,'-B','-c',program],capture_output=True,text=True,timeout=60)
    assert completed.returncode==0,completed.stdout+completed.stderr


def test_xmcd_native_input_no_separate_tensor_and_no_global_l23_gate(tmp_path):
    path,declaration=xmcd_source(tmp_path)
    cfg=forward.settings_for_provider(path,'xmcd',declaration,energy_scope='edges')
    assert cfg.ionizing_element=='O' and cfg.core_edge=='K' and Path(cfg.source)==path
    assert config_from_dict(asdict(cfg))==cfg
    a,b=forward.tensors(cfg,[710.],np.eye(3))
    assert a.tensor_angstrom2_per_ev.shape==(1,3,3)
    assert np.linalg.eigvalsh(a.tensor_angstrom2_per_ev).min()>=0
    assert np.any(a.tensor_angstrom2_per_ev!=b.tensor_angstrom2_per_ev)
    path.write_text(path.read_text()+'\n')
    with pytest.raises(ValueError,match='checksum'):forward.source_for(cfg)
    path.unlink()
    with pytest.raises(ValueError,match='Missing'):forward.source_for(cfg)


def test_atomic_original_parameters_identity_and_rejection(tmp_path):
    path=parameter_file(tmp_path/'parameters.json')
    cfg=forward.settings_for_provider(path,'atomic')
    assert cfg.model=='atomic' and cfg.ionizing_element=='Fe'
    assert Path(cfg.source)==path
    assert cfg.source_sha256==hashlib.sha256(path.read_bytes()).hexdigest()
    assert config_from_dict(asdict(cfg))==cfg
    d=json.loads(path.read_text());d['parameters'].update(element='O',atomic_number=8)
    path.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='checksum'):forward.source_for(cfg)
    with pytest.raises(ValueError,match='3d-series'):forward.settings_for_provider(path,'atomic')


@pytest.mark.parametrize('model',['xmcd','atomic'])
def test_imported_identity_cannot_fall_back_to_historical_ni(tmp_path,model):
    cfg=forward.settings_for_source(write_source(tmp_path/'declared.json'))
    changed=replace(cfg,model=model)
    with pytest.raises(ValueError,match='provider identity'):forward.source_for(changed)
    assert 'provider identity' in forward.material_reason(Structure.nickel(),changed)


def test_declared_identity_and_unsupported_edge_rejected(tmp_path):
    cfg=forward.settings_for_provider(parameter_file(tmp_path/'atomic.json'),'atomic')
    with pytest.raises(ValueError,match='identity'):forward.source_for(replace(cfg,model='imported'))
    p=write_source(tmp_path/'tensor.json');d=json.loads(p.read_text());d['edge']='M4,5'
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='Unsupported'):ImportedMDFF.load(p)

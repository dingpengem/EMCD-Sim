"""Configuration-only acceptance: scientific propagation is forbidden throughout."""
from emcd_sim.study_presets import nickel_geometry_settings
import json
from contextlib import ExitStack
from dataclasses import asdict,replace
from pathlib import Path
from unittest.mock import patch,Mock
import numpy as np
import pytest
from PySide6 import QtWidgets
from emcd_sim.gui.app import MainWindow
from emcd_sim.crystal_geometry.structure import Settings, Structure
from emcd_sim.forward_settings import NiForwardSettings
from emcd_sim.gui.numerical_settings import resolve_parameters,REFERENCE_SOURCE_SHA256
from emcd_sim.gui.project_io import load_project,save_project
from emcd_sim.elastic_propagation.sampling_plan import numerical_info
from historical_xmcd_test_support import (HISTORICAL_XMCD_SHA256, historical_xmcd_source,
    relocate_historical_xmcd_config)


@pytest.fixture
def window(tmp_path):
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    with ExitStack() as stack:
        solvers=[]
        for name in ('emcd_sim.forward_pipeline.calculate','emcd_sim.gui.calculation_worker.calculate',
                     'emcd_sim.gui.app.PreviewWorker.run','emcd_sim.gui.calculation_worker.EMCDWorker.run',
                     'emcd_sim.elastic_propagation.dispatch.propagate','emcd_sim.elastic_propagation.dispatch.double_channeling_response',
                     'emcd_sim.elastic_propagation.dispatch.multislice_double_channeling_response'):
            solvers.append(stack.enter_context(patch(name,side_effect=AssertionError('Unexpected scientific solve'))))
        # Automatic starting presets apply to the built-in Ni workflow, not
        # the redesigned parameter-backed Atomic provider (Manual required).
        w=MainWindow(workspace=tmp_path/'workspace');w.model_box.setCurrentIndex(0)
        w.validate_xmcd(show_error=False);w.declaration.setChecked(True)
        assert set(w.structure.atoms.get_chemical_symbols())=={'Ni'}
        assert w.source_info and w.validated_path==w.source_path.text()
        w.show_structure_viewer()
        # Automatic presets are a supported saved historical Ni capability;
        # source-backed material providers intentionally require Manual mode.
        w.reference_ni.setChecked(True)
        assert w.mdff_dialog.apply_configuration() is not None
        w.structure_viewer.apply_groups()
        assert type(w._accepted_global_mdff) is NiForwardSettings
        w.numerical_mode.setCurrentIndex(0)
        yield w
        w.close();app.processEvents()
        for solver in solvers:solver.assert_not_called()


def reference_config(**kwargs):
    return replace(NiForwardSettings(),source_sha256=REFERENCE_SOURCE_SHA256,axis_declared=True,l3=831.4778,**kwargs)


@pytest.mark.parametrize('minimum',[38,130])
def test_fft_selection_never_truncates_or_exceeds_supported_mesh(monkeypatch,minimum):
    calls=[]
    def support(structure,settings,cfg,**kwargs):
        calls.append((settings,cfg));assert kwargs['check_memory'] is False
        if cfg.fft_grid<minimum:raise ValueError('Unsafe FFT Nyquist boundary')
        return {}
    monkeypatch.setattr('emcd_sim.elastic_propagation.sampling_plan.numerical_info',support)
    cfg=replace(NiForwardSettings(),propagation='both')
    if minimum>128:
        with pytest.raises(ValueError,match='Automatic FFT setup unavailable'):
            resolve_parameters(Structure.nickel(),nickel_geometry_settings(),cfg)
    else:
        values,_=resolve_parameters(Structure.nickel(),nickel_geometry_settings(),cfg)
        assert values['fft_grid']==minimum
    assert [c.fft_grid for s,c in calls]==list(range(32,min(minimum,128)+1,2))
    assert all(s.beam_cutoff==2.5 and s.potential_cutoff==2.0 and c.depth==64 and c.slice_step==2. for s,c in calls)


def test_pure_resolution_never_calls_scientific_solvers():
    with ExitStack() as stack:
        for name in ('emcd_sim.elastic_propagation.dispatch.propagate','emcd_sim.forward_pipeline.calculate',
                     'emcd_sim.elastic_propagation.dispatch.double_channeling_response',
                     'emcd_sim.elastic_propagation.dispatch.multislice_double_channeling_response',
                     'numpy.linalg.eigh'):
            stack.enter_context(patch(name,side_effect=AssertionError('Unexpected scientific solve')))
        for method in ('bloch','fft-multislice','both'):
            resolve_parameters(Structure.nickel(),nickel_geometry_settings(),reference_config(propagation=method))


@pytest.mark.parametrize('method',['bloch','fft-multislice','both'])
@pytest.mark.parametrize('channel',['single','double'])
def test_reference_selection_and_fft_support(method,channel):
    cfg=reference_config(propagation=method,channeling_model=channel)
    reference=replace(nickel_geometry_settings(elastic_provider='nickel-lobato-2014'),voltage=200,tilt=(-7.116725439974256,0))
    values,meta=resolve_parameters(Structure.nickel(),reference,cfg)
    assert (values['beam'],values['potential'],values['fft_grid'],values['depth'],values['slice_step'])==(4.6,6.2,48,257,.04)
    assert meta['source']=='Matching reference configuration'
    s=replace(reference,beam_cutoff=values['beam'],potential_cutoff=values['potential'])
    numerical_info(Structure.nickel(),s,replace(cfg,fft_grid=48,depth=257),check_memory=False)


@pytest.mark.parametrize('settings,cfg',[
    (replace(nickel_geometry_settings(),thickness=31),reference_config()),
    (replace(nickel_geometry_settings(),voltage=300),reference_config()),
    (replace(nickel_geometry_settings(),tilt=(-7,0)),reference_config()),
    (replace(nickel_geometry_settings(),b_factor=.1),reference_config()),
    (nickel_geometry_settings(),replace(reference_config(),source_sha256='other')),
    (nickel_geometry_settings(),replace(reference_config(),magnetization=(1,0,0))),
    (nickel_geometry_settings(),replace(reference_config(),centers=((0,0),(0,0)))),
    (nickel_geometry_settings(),replace(reference_config(),radial=.05)),
    (nickel_geometry_settings(),replace(reference_config(),l3=852.7)),
])
def test_unmatched_never_claims_convergence(settings,cfg):
    values,meta=resolve_parameters(Structure.nickel(),settings,cfg)
    assert values['beam']==2.5 and values['potential']==2.0
    assert 'convergence not established' in meta['status']


def test_supported_orientation_and_invalid_geometry_no_fallback():
    cfg=replace(NiForwardSettings(),propagation='both')
    values,meta=resolve_parameters(Structure.nickel(),replace(nickel_geometry_settings(),zone=(0,1,1)),cfg)
    assert values['fft_grid']>=32 and meta['physical_settings']['zone']==(0,1,1)
    assert 'convergence not established' in meta['status']
    with pytest.raises(ValueError,match=r'Zone direction cannot be \[000\]'):
        resolve_parameters(Structure.nickel(),replace(nickel_geometry_settings(),zone=(0,0,0)),cfg)


def test_auto_defaults_display_and_no_solvers(window):
    w=window
    assert w.numerical_mode.currentIndex()==0
    assert w.shared_sampling_group.isHidden() and not w.shared_resources_group.isHidden()
    assert not w.spin['beam'].isEnabled() and not w.spin['fft_grid'].isEnabled()
    assert w.spin['grid'].value()==97 and w.memory_budget.value()==2048
    assert 'FFT grid' not in w.numerical_values.text()
    for index in (1,2,0):
        w.propagation_box.setCurrentIndex(index)
        assert not w._numerical_error
        cfg=w.forward_settings();actual=w.numerical_snapshot()
        assert cfg.depth==actual['depth'] and cfg.grid==actual['grid'] and cfg.fft_grid==actual['fft_grid']
        assert ('FFT grid' in w.numerical_values.text())==(index!=0)
        assert w.ms_settings_group.isHidden()
    w.new_project();assert w.numerical_mode.currentIndex()==1


def test_manual_roundtrip_preserves_physics_and_overrides(window):
    w=window;original=w.numerical_snapshot();physical=w.settings()
    w.numerical_mode.setCurrentIndex(1);assert w.numerical_snapshot()==original
    w.spin['beam'].setValue(2.8);w.spin['potential'].setValue(2.4);w.spin['depth'].setValue(33)
    w.spin['grid'].setValue(65);w.memory_mode.setCurrentIndex(1);w.memory_budget.setValue(512)
    manual=w.numerical_snapshot();cfg=w.forward_settings()
    for i in (1,2,0):w.propagation_box.setCurrentIndex(i)
    assert w.numerical_snapshot()==manual
    w.numerical_mode.setCurrentIndex(0)
    assert w.spin['grid'].value()==97 and w.spin['beam'].value()==2.5 and w.spin['potential'].value()==2.0
    w.numerical_mode.setCurrentIndex(1)
    assert w.numerical_snapshot()==manual and w.forward_settings()==cfg
    assert replace(w.settings(),beam_cutoff=physical.beam_cutoff,potential_cutoff=physical.potential_cutoff)==physical
    assert w.spin['depth'].isEnabled()


def test_refresh_cache_and_invalid_text(window,monkeypatch):
    import emcd_sim.gui.numerical_settings as ns
    original=ns.resolve_parameters;calls=[]
    def capture(*args):calls.append(args);return original(*args)
    monkeypatch.setattr(ns,'resolve_parameters',capture)
    window.resolve_numerical_ui();window.resolve_numerical_ui();assert not calls
    window.spin['thickness'].setValue(31);assert len(calls)==1
    before=window.numerical_snapshot();window.zone.setText('0 ')
    assert window._numerical_error and 'unavailable' in window.numerical_status.text()
    assert window.numerical_snapshot()==before and not window.emcd_button.isEnabled()
    window.zone.setText('0 1 7');window.refresh();assert not window._numerical_error


@pytest.mark.parametrize('mode',['automatic','manual'])
def test_project_roundtrip_metadata_and_arrays(window,tmp_path,mode):
    from runtime_fixtures import fingerprints
    path=Path('outputs/v060_release/source_native/single_both_project')
    if not path.exists():pytest.skip('Saved project fixture unavailable')
    result=load_project(path);before=fingerprints(result)
    source=historical_xmcd_source(tmp_path)
    # No solver: store UI provenance alongside an existing saved result.
    selection=dict(mode=mode,actual=dict(beam=result['settings'].beam_cutoff),
                   manual_overrides=window.numerical_snapshot(),provenance=dict(source='Saved configuration',status='Retained saved parameters'))
    result['metadata']['numerical_selection']=selection
    destination=tmp_path/'saved';save_project(result,destination)
    loaded=load_project(destination)
    assert loaded['metadata']['numerical_selection']==json.loads(json.dumps(selection))
    assert fingerprints(loaded)==before
    expected=relocate_historical_xmcd_config(loaded['config'],source)
    loaded['source_overrides']=dict(loaded.get('source_overrides',{}),xmcd=expected.source)
    window.emcd_result=loaded;window.use_result_settings()
    assert window.numerical_mode.currentIndex()==(0 if mode=='automatic' else 1)
    assert window.settings()==loaded['settings'] and window.forward_settings()==expected
    assert replace(expected,source=loaded['config'].source)==loaded['config']
    assert fingerprints(loaded)==before


def test_legacy_keeps_explicit_manual(window,tmp_path):
    path=Path('outputs/v060_release/source_native/single_both_project')
    if not path.exists():pytest.skip('Saved project fixture unavailable')
    result=load_project(path);assert 'numerical_selection' not in result['metadata']
    from runtime_fixtures import fingerprints
    before=fingerprints(result)
    source=historical_xmcd_source(tmp_path)
    expected=relocate_historical_xmcd_config(result['config'],source)
    result['source_overrides']=dict(result.get('source_overrides',{}),xmcd=expected.source)
    window.emcd_result=result;window.use_result_settings()
    assert window.numerical_mode.currentIndex()==1
    assert window.settings()==result['settings'] and window.forward_settings()==expected
    assert replace(expected,source=result['config'].source)==result['config']
    assert fingerprints(result)==before


@pytest.mark.parametrize('failure',['missing','tampered','incorrect_mapping','wrong_saved_identity'])
def test_historical_source_relocation_rejects_unverified_identity(tmp_path,failure):
    from emcd_sim.gui.project_io import source_status
    source=historical_xmcd_source(tmp_path)
    cfg=NiForwardSettings(source='recorded-original.xmcd',source_sha256=HISTORICAL_XMCD_SHA256)
    positive=relocate_historical_xmcd_config(cfg,source)
    assert replace(positive,source=cfg.source)==cfg
    assert source_status(dict(config=cfg,metadata={},source_overrides=dict(xmcd=positive.source)))['xmcd']['verified']
    if failure=='missing':source=tmp_path/'missing.xmcd'
    elif failure=='tampered':source.write_bytes(source.read_bytes()+b' changed source bytes')
    elif failure=='incorrect_mapping':source=Path(__file__).resolve().parents[1]/'data/wien2k_ni/Ni_fm.xmcd'
    else:cfg=replace(cfg,source_sha256='0'*64)
    original=asdict(cfg)
    result=dict(config=cfg,metadata={},source_overrides=dict(xmcd=str(source)))
    assert not source_status(result)['xmcd']['verified']
    with pytest.raises(ValueError,match='Historical XMCD source|historical XMCD saved identity'):
        relocate_historical_xmcd_config(cfg,source)
    assert asdict(cfg)==original


def test_memory_rejection_does_not_lower_settings(window,monkeypatch):
    import emcd_sim.elastic_propagation.sampling_plan as prop
    before=window.numerical_snapshot()
    monkeypatch.setattr(prop,'numerical_info',Mock(side_effect=ValueError('Estimated process peak exceeds 2048 MiB budget')))
    window.emcd_stale()
    assert not window.emcd_button.isEnabled() and '2048 MiB' in window.memory_label.text()
    assert window.numerical_snapshot()==before


def test_run_starts_one_worker_only(window,monkeypatch):
    import emcd_sim.gui.calculation_controls as sb
    worker=Mock();worker.isInterruptionRequested.return_value=False
    factory=Mock(return_value=worker);monkeypatch.setattr(sb,'EMCDWorker',factory)
    window.start_emcd();assert factory.call_count==1 and worker.start.call_count==1
    window.start_emcd();assert factory.call_count==1
    window.busy=False;window.worker=None

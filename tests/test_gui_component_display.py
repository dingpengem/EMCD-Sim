"""Raw/relative toggles are presentation only; all exports retain both."""
from emcd_sim.study_presets import nickel_geometry_settings
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import csv
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from dataclasses import replace
import numpy as np
import pytest
from matplotlib.figure import Figure
from emcd_sim.gui.component_display import components, exported_angular, primary_angular
from emcd_sim.forward_pipeline import calculate
from emcd_sim.forward_settings import NiForwardSettings
from emcd_sim.gui.result_export import export_result
from emcd_sim.crystal_geometry.structure import Structure, Settings
from emcd_sim.gui.prb_benchmark import benchmark_readout
from emcd_sim.detector_response.signals import benchmark_spectra
from emcd_sim.gui.result_presentation import draw_eels, draw_maps


def example_spectra():
    return dict(I_A_plus=np.array([14.,0.]),I_A_minus=np.array([10.,0.]),
                I_B_plus=np.array([8.,0.]),I_B_minus=np.array([12.,0.]))


def test_signed_raw_common_denominator_and_distinct_prb():
    s=example_spectra();before={k:v.copy() for k,v in s.items()}
    raw,rm=components(s,'raw');relative,pm=components(s,'relative')
    np.testing.assert_array_equal(raw['Magnetic'],[4,0]);np.testing.assert_array_equal(raw['Nonmagnetic'],[2,0])
    assert relative['Magnetic'][0]==pytest.approx(100*4/22)
    assert relative['Nonmagnetic'][0]==pytest.approx(100*2/22)
    assert np.isnan(relative['Magnetic'][1]) and np.isnan(relative['Nonmagnetic'][1])
    assert benchmark_spectra(s)[0]['prb_relative_dichroism_percent'][0]==pytest.approx(100*6/22)
    assert rm['denominator'] is None and pm['denominator']=='N_A + N_B (one common denominator)'
    for k in s:np.testing.assert_array_equal(s[k],before[k])


def test_raw_and_relative_do_not_peak_scale_or_change_parity():
    s=example_spectra();s={k:v*7 for k,v in s.items()}
    raw,_=components(s);relative,_=components(s,'relative')
    assert raw['Magnetic'][0]==28 and raw['Nonmagnetic'][0]==14
    assert relative['Magnetic'][0]==pytest.approx(100*4/22)
    reversed_s={k:s[k.replace('plus','minus') if k.endswith('plus') else k.replace('minus','plus')] for k in s}
    rev,_=components(reversed_s)
    np.testing.assert_array_equal(rev['Magnetic'],-raw['Magnetic']);np.testing.assert_array_equal(rev['Nonmagnetic'],raw['Nonmagnetic'])


def test_prb_denominator_can_differ_without_reversal_even_contamination():
    # N_A=N_B=10, but M_A+M_B=2: distinct denominators are intentional.
    s=dict(I_A_plus=np.array([12.]),I_A_minus=np.array([8.]),
           I_B_plus=np.array([10.]),I_B_minus=np.array([10.]))
    curves,_=components(s,'relative');prb,_=benchmark_spectra(s)
    assert curves['Nonmagnetic'][0]==0
    assert curves['Magnetic'][0]==pytest.approx(10)
    assert prb['prb_relative_dichroism_percent'][0]==pytest.approx(100*2/22)


@pytest.fixture(scope='module')
def result():
    return calculate(Structure.nickel(),nickel_geometry_settings(thickness=8,beam_cutoff=.9,potential_cutoff=1.8),
        NiForwardSettings(axis_declared=True,channeling_model='double',propagation='both',energy_scope='edges',
            angular_maps=True,grid=9,depth=5,fft_grid=24,subpixels=16))


def test_primary_two_panels_preserve_raw_eels_and_component_signs(result):
    s=result['spectra'];before={k:v.copy() for k,v in s.items()}
    with patch('emcd_sim.forward_pipeline.calculate',side_effect=AssertionError('Display must not calculate')):
        fig=Figure();draw_eels(fig,result)
        assert len(fig.axes)==2
        np.testing.assert_array_equal(next(l for l in fig.axes[0].lines if l.get_label()=='Detector A').get_ydata(),s['I_A_plus'])
        np.testing.assert_array_equal(next(l for l in fig.axes[0].lines if l.get_label()=='Detector B').get_ydata(),s['I_B_plus'])
        np.testing.assert_array_equal(next(l for l in fig.axes[1].lines if l.get_label()=='Magnetic').get_ydata(),s['D_mag'])
        draw_eels(fig,result,component_mode='relative')
        np.testing.assert_allclose(next(l for l in fig.axes[1].lines if l.get_label()=='Magnetic-only Asymmetry').get_ydata(),100*s['D_mag']/s['Sigma_ref'])
        assert fig.axes[0].get_ylabel()=='EELS intensity (a.u.)' and fig.axes[1].get_ylabel()=='Magnetic-only / Nonmagnetic Asymmetry (%)'
    for k in s:np.testing.assert_array_equal(s[k],before[k])


def test_two_samples_are_points_and_uncomputed_energy_is_rejected(result):
    for mode in ('raw','asymmetry'):
        fig=Figure();draw_eels(fig,result,component_mode=mode)
        assert 'full EELS spectrum not calculated' in fig._suptitle.get_text()
        for ax in fig.axes:
            for line in ax.lines:
                if line.get_label() in ('Detector A','Detector B','Magnetic','Nonmagnetic','EMCD Asymmetry'):
                    assert line.get_linestyle()=='None'
    with pytest.raises(ValueError,match='not calculated'):benchmark_readout(result,selection='selected',energy_ev=838)


def test_actual_five_energy_subset_is_not_labelled_full_native_coverage(result):
    from emcd_sim.gui.result_presentation import spectral_coverage_label
    cfg=replace(result['config'],propagation='bloch',energy_scope='full',angular_maps=False)
    subset=calculate(Structure.nickel(),result['settings'],cfg,energy_ev=[826,cfg.l3,833,cfg.l2,850])
    assert spectral_coverage_label(subset)=='Calculated energy subset'
    fig=Figure();draw_eels(fig,subset)
    assert 'full native range not covered' in fig._suptitle.get_text()
    assert len(fig.axes)==2


def test_default_angular_components_preserve_maps_and_share_scale(result):
    before={edge:{k:v.copy() for k,v in m.items()} for edge,m in result['maps'].items()}
    fig=Figure();draw_maps(fig,result,'L3')
    panels=[ax for ax in fig.axes if ax.images]
    assert len(panels)==2 and panels[0].images[0].get_clim()==panels[1].images[0].get_clim()
    values,meta=primary_angular(result,'L3')
    np.testing.assert_array_equal(values['Magnetic paired difference'],
                                  exported_angular(result,'L3')['paired_magnetic_difference'])
    assert 'not detector-integrated' in fig._suptitle.get_text()
    assert 'not finite-aperture integrals' in meta['support']
    for edge,m in before.items():
        for k,v in m.items():np.testing.assert_array_equal(v,result['maps'][edge][k])


def test_both_modes_export_identical_raw_and_percent_arrays(result):
    roots=[Path('outputs')/('component_export_'+uuid4().hex) for _ in range(2)]
    before={k:v.copy() for k,v in result['spectra'].items()}
    for root,mode in zip(roots,('raw','relative')):export_result(result,root,component_mode=mode)
    with np.load(roots[0]/'virtual_detector_eels.npz',allow_pickle=False) as a,np.load(roots[1]/'virtual_detector_eels.npz',allow_pickle=False) as b:
        assert set(a.files)==set(b.files)
        for k in a.files:np.testing.assert_array_equal(a[k],b[k])
        for method in ('bloch','fft-multislice'):
            for key in ('D_mag','D_nonmag','Sigma_ref','magnetic_only_percent','nonmagnetic_imbalance_percent','prb_relative_dichroism_percent'):
                assert method+'__'+key in a
        assert str(a['channeling_model'])=='double'
    for root in roots:
        with (root/'bloch_spectra.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        assert rows[0]['channeling_model']=='double' and 'D_mag' in rows[0] and 'magnetic_only_percent' in rows[0]
        assert (root/'virtual_detector_eels.png').exists() and (root/'virtual_detector_eels.svg').exists()
    for k,v in before.items():np.testing.assert_array_equal(v,result['spectra'][k])


def test_gui_toggle_keeps_results_and_legacy_diagnostics(result):
    from PySide6 import QtWidgets
    from emcd_sim.gui.app import MainWindow
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    w=MainWindow(workspace=Path('outputs')/('component_ui_'+uuid4().hex))
    try:
        w.display_saved_result(result)
        assert w.settings()==result['settings']
        original_settings=w.settings()
        view=w.eels_view;assert not view.advanced.isChecked() and view.advanced_body.isHidden()
        assert [view.component_mode.itemText(i) for i in range(2)]==['Raw (a.u.)','EMCD Asymmetry (%)']
        source_id=id(result['spectra']['I_A_plus']);before=result['spectra']['I_A_plus'].copy()
        view.component_mode.setCurrentIndex(1);app.processEvents()
        assert view.figure._emcd_display_metadata['component_mode']=='asymmetry'
        view.component_mode.setCurrentIndex(0);app.processEvents()
        assert id(result['spectra']['I_A_plus'])==source_id
        np.testing.assert_array_equal(result['spectra']['I_A_plus'],before)
        assert 'EMCD Asymmetry' in view.prb_readout.text()
        view.advanced.setChecked(True);app.processEvents()
        assert len(view.figure.axes)==6
        assert any(line.get_label().endswith(': Raw A-B') for line in view.figure.axes[2].lines)
        np.testing.assert_allclose(view.figure.axes[2].get_xlim(),result['spectra']['energy_ev'][[0,-1]])
        assert w.settings()==original_settings
        assert 'g=1/d' in w.spin['beam'].toolTip() and 'ionization' in w.spin['potential'].toolTip()
    finally:w.close();app.processEvents()


def test_project_restores_display_and_locked_energy_without_changing_arrays(result):
    import time,json
    from PySide6 import QtWidgets
    from emcd_sim.gui.app import MainWindow
    from emcd_sim.gui.project_collection import load_collection
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    root=Path('outputs')/('display_state_'+uuid4().hex);w=MainWindow(workspace=root/'workspace')
    before={k:v.copy() for k,v in result['spectra'].items()}
    try:
        w.register_completed(result);w.display_saved_result(result,w.selected_record);view=w.eels_view;p=view.prb_benchmark
        view.component_mode.setCurrentIndex(1);view.choice.setCurrentText('L2 zoom')
        p.selection.setCurrentIndex(1);p.energy.setValue(result['config'].l2);p.fixed.setChecked(True)
        w.save_to_path(root/'project');deadline=time.monotonic()+20
        while w.busy and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
        assert not w.busy and w.run_outcome=='completed'
        loaded=load_collection(root/'project')['runs'][0][1];assert 'display_state.json' in loaded['project_manifest']['files']
        view.component_mode.setCurrentIndex(0);p.fixed.setChecked(False)
        with patch('emcd_sim.forward_pipeline.calculate',side_effect=AssertionError('Display must not calculate')):w.display_saved_result(loaded)
        assert view.component_mode.currentData()=='asymmetry' and view.choice.currentText()=='L2 zoom'
        assert p.fixed.isChecked() and p.energy.value()==result['config'].l2
        for k,v in before.items():np.testing.assert_array_equal(v,loaded['spectra'][k])
    finally:w.close();app.processEvents()

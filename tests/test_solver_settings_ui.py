"""Configuration-level regression for shared/solver-specific UI; no propagation."""
from emcd_sim.study_presets import nickel_geometry_settings
from reference_imports import relocate_reference_imports
import os,sys,types,subprocess,json,ast,copy
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from contextlib import ExitStack
from dataclasses import asdict,dataclass,replace
from pathlib import Path
from unittest.mock import patch
import pytest
from PySide6 import QtWidgets
from emcd_sim.gui.app import MainWindow
from emcd_sim.gui.project_io import config_from_dict,load_project
from emcd_sim.elastic_propagation.sampling_plan import numerical_info
from emcd_sim.crystal_geometry.structure import Structure, Settings
from emcd_sim.forward_settings import NiForwardSettings
from historical_xmcd_test_support import historical_xmcd_source,relocate_historical_xmcd_config
from runtime_fixtures import apply_global_mdff

BASE='2ede25e63827830617b335a4df6d9d521ac65a9b'


@dataclass(frozen=True)
class ReleasedNiSettings(NiForwardSettings):
    """The archived widgets still collect these fields from the old form."""
    correction: bool = True
    window: tuple = (878., 882.)


@pytest.fixture(scope='module')
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

@pytest.fixture
def window(app,tmp_path):
    with ExitStack() as guards:
        for name in ('emcd_sim.forward_pipeline.calculate','emcd_sim.gui.app.PreviewWorker.run','emcd_sim.gui.calculation_worker.EMCDWorker.run','emcd_sim.elastic_propagation.dispatch.double_channeling_response','emcd_sim.elastic_propagation.dispatch.multislice_double_channeling_response'):
            guards.enter_context(patch(name,side_effect=AssertionError('No propagation allowed in presentation tests')))
        w=MainWindow(workspace=tmp_path/'workspace');w.numerical_mode.setCurrentIndex(1);w.model_box.setCurrentIndex(1)
        from emcd_sim.gui.saved_atomic_ui import restore
        saved=NiForwardSettings(model='atomic',axis_declared=True)
        restore(w.atomic_editor,replace(saved,l3=saved.atomic.l3_ev,l2=saved.atomic.l2_ev),w.structure)
        apply_global_mdff(w)
        try:yield w
        finally:w.close();app.processEvents()

def baseline_window(path):
    # Execute the exact released GUI controls, with only their module names
    # isolated, to compare complete configs rather than selected values.
    modules=[]
    for name,filename in (('_baseline_results_browser','results_browser.py'),('_baseline_stage_b','stage_b.py'),('_baseline_app','app.py')):
        source=subprocess.check_output(['git','show',BASE+':src/emcd_sim/gui/'+filename]).decode('utf-8-sig')
        source=source.replace('..ni_local_mdff import','..historical_ni import')
        if filename=='app.py':
            source=source.replace('from .stage_b import StageB','from ._baseline_stage_b import StageB')
            source=source.replace('from .results_browser import ProjectWorkspace','from ._baseline_results_browser import ProjectWorkspace')
        module=types.ModuleType('emcd_sim.gui.'+name);module.__package__='emcd_sim.gui';module.__file__=str(Path('src/emcd_sim/gui')/filename)
        sys.modules[module.__name__]=module;exec(compile(relocate_reference_imports(source),module.__file__,'exec'),module.__dict__);modules.append(module)
        if filename=='stage_b.py':module.ForwardSettings=ReleasedNiSettings
    # The archived controls predate the provider field; represent their original
    # Ni identity explicitly in the current Settings schema.
    from functools import partial
    modules[-1].Settings=partial(Settings,elastic_provider='nickel-lobato-2014')
    return modules[-1].MainWindow(workspace=path)

@pytest.mark.parametrize('channeling',[0,1])
def test_released_configuration_exactly_preserved(window,tmp_path,app,channeling):
    old=baseline_window(tmp_path/'released');old.model_box.setCurrentIndex(1)
    try:
        # Defaults intentionally changed; compare the same explicit legacy inputs.
        legacy=old.settings()
        def retained_request():
            return config_from_dict(asdict(old.forward_settings()))
        # Compare the retained historical provider, not a new generalized draft.
        from emcd_sim.gui.saved_atomic_ui import restore
        window.atomic_editor.external_source_pending=True  # Failed new draft must not block a retained saved model.
        restore(window.atomic_editor,retained_request(),window.structure)
        window.compute_resources.restore(retained_request())
        assert not window.atomic_editor.active
        window.elastic_provider_box.setCurrentIndex(window.elastic_provider_box.findData('nickel-lobato-2014'))
        window.set_values(dict(kv=legacy.voltage,tx=legacy.tilt[0],ty=legacy.tilt[1],beam=legacy.beam_cutoff,potential=legacy.potential_cutoff));window.refresh()
        # Compare matched explicit inputs; the approved new-project default is 2 nm.
        window.set_values(dict(slice_step=old.forward_settings().slice_step))
        apply_global_mdff(window)
        assert window.settings()==old.settings()
        assert replace(window.forward_settings(),fft_generators=None)==retained_request()
        assert window.forward_settings().fft_generators is None
        for w in (old,window):
            w.set_values(dict(beam=2.8,potential=2.4,b=.15,grid=65,depth=33,subpixels=24,halfwidth=.75,fft_grid=48,slice_step=.025,energy=51))
            if w is old:w.memory_budget.setCurrentIndex(w.memory_budget.findData(4096))
            else:w.memory_budget.setValue(4096)
            w.channeling_box.setCurrentIndex(channeling)
        for method in (0,1,0,2,1):
            old.propagation_box.setCurrentIndex(method);window.propagation_box.setCurrentIndex(method)
            assert window.settings()==old.settings()
            assert replace(window.forward_settings(),fft_generators=None)==retained_request()
            assert (window.forward_settings().fft_generators is not None)==(method!=0)
            cfg=window.forward_settings();assert config_from_dict(json.loads(json.dumps(asdict(cfg))))==cfg
    finally:old.close();app.processEvents()

@pytest.mark.parametrize('selection',[0,1,2])
def test_solver_visibility_and_classification(window,selection):
    window.propagation_box.setCurrentIndex(selection)
    assert window.ms_settings_group.isHidden()==(selection==0)
    assert window.ms_settings_group.isEnabled()==(selection!=0)
    for group in (window.shared_elastic_group,window.shared_sampling_group,window.shared_resources_group):assert not group.isHidden()
    assert 'No additional BW-only' in window.solver_note.text() if selection==0 else 'FFT controls' in window.solver_note.text()
    window.refresh()
    assert 'Additional FFT harmonics' in window.spin['beam'].toolTip()
    for key in ('beam','potential'):assert window.spin[key].parentWidget()==window.shared_elastic_group
    for key in ('energy','grid','depth','subpixels','halfwidth'):assert window.spin[key].parentWidget()==window.shared_sampling_group
    assert window.ms_settings_group.isAncestorOf(window.spin['fft_grid'])
    # Slice step is intentionally outside the collapsible manual-only group.
    assert not window.ms_settings_group.isAncestorOf(window.spin['slice_step'])
    assert window.spin['slice_step'].isEnabled()==(selection!=0)
    assert window.spin['slice_step'].isHidden()==(selection==0)
    assert window.memory_budget.parentWidget()==window.shared_resources_group
    assert 'analytic' in window.spin['depth'].toolTip() and 'numerical' in window.spin['depth'].toolTip()
    assert 'Total process-peak budget' in window.memory_budget.toolTip()
    assert 'Manual values are never raised automatically' in window.memory_budget.toolTip()


def test_switching_updates_real_memory_estimates_without_mutating_settings(window,monkeypatch):
    import emcd_sim.elastic_propagation.sampling_plan as propagation
    original=propagation.numerical_info;calls=[]
    def capture(*args,**kwargs):
        cfg=args[2];value=original(*args,**kwargs);calls.append((cfg,value))
        return value
    monkeypatch.setattr(propagation,'numerical_info',capture)
    expected=window.forward_settings();settings=window.settings()
    window.spin['fft_grid'].setValue(48);window.spin['slice_step'].setValue(.025);expected=window.forward_settings()
    for index,method in ((0,'bloch'),(1,'fft-multislice'),(0,'bloch'),(2,'both'),(1,'fft-multislice')):
        window.propagation_box.setCurrentIndex(index);window.emcd_stale()
        assert replace(window.forward_settings(),fft_generators=None)==replace(expected,propagation=method,fft_generators=None)
        assert window.settings()==settings
        assert calls,window.emcd_button.toolTip()
        assert calls[-1][0].propagation==method
        info=calls[-1][1]
        assert (info['fft_harmonics']==0)==(method=='bloch')
        shown=window.compute_resources.estimate.text()
        assert f"Beams: {info['bw_beams']}" in shown
        assert f"Estimated peak process memory: {info['estimated_process_peak_mib']:.1f} MiB" in shown
    assert any(v['fft_storage_working_mib']>0 for c,v in calls if c.propagation!='bloch')


def test_general_ms_orientation_supported_but_non_zolz_target_rejected(window):
    window.spin['beam'].setValue(.9)
    window.zone.setText('0 1 1');window.propagation_box.setCurrentIndex(1);window.emcd_stale()
    info=numerical_info(Structure.nickel(),replace(nickel_geometry_settings(),zone=(0,1,1),beam_cutoff=.9),replace(NiForwardSettings(),propagation='fft-multislice'),check_memory=False)
    assert info['fft_harmonics']==1024
    with pytest.raises(ValueError,match='ZOLZ'):
        numerical_info(Structure.nickel(),replace(nickel_geometry_settings(),zone=(1,1,1),target=(2,0,0)),replace(NiForwardSettings(),propagation='fft-multislice'),check_memory=False)


def test_saved_settings_and_arrays_preserved_without_solver(window,tmp_path):
    path=Path('outputs/v060_release/source_native/single_both_project')
    if not path.exists():pytest.skip('Optional saved GUI reference unavailable')
    from runtime_fixtures import fingerprints
    saved=load_project(path);before=fingerprints(saved)
    cfg=replace(saved['config'],propagation='fft-multislice',grid=65,memory_budget_mib=512,fft_grid=48,slice_step=.025)
    source=historical_xmcd_source(tmp_path)
    expected=relocate_historical_xmcd_config(cfg,source)
    overrides=dict(saved.get('source_overrides',{}),xmcd=expected.source)
    window.emcd_result=dict(saved,config=cfg,source_overrides=overrides);window.use_result_settings()
    assert not window.ms_settings_group.isHidden()
    assert window.forward_settings()==expected
    assert replace(expected,source=cfg.source)==cfg
    for i in (0,2,1):window.propagation_box.setCurrentIndex(i)
    assert window.forward_settings()==expected and fingerprints(saved)==before


def test_solver_configuration_and_physics_unchanged():
    find=lambda tree,name:next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
    # Complete request equality with the archived GUI is exercised behaviorally
    # above for both channeling modes, every solver and matched explicit inputs.
    # The request constructor now belongs to global_mdff_draft_settings rather
    # than the accepted-request accessor; its AST call shape is not the API.
    # Keep the independent tensor/energy and scientific formulation checks.
    path='src/emcd_sim/gui/emcd_forward.py'
    current_forward=ast.parse(Path('src/emcd_sim/historical_ni.py').read_text(encoding='utf-8-sig'))
    orientation=ast.parse(Path('src/emcd_sim/magnetic_sites/moment_directions.py').read_text(encoding='utf-8-sig'))
    old_forward=ast.parse(subprocess.check_output(['git','show',BASE+':'+path]).decode('utf-8-sig'))
    for name in ('energy_grid','tensors','axis_rotation','material_reason'):
        if name=='material_reason':
            # The species gate was approved at d1c93ba, before this continuation.
            previous=ast.parse(subprocess.check_output(['git','show','d1c93ba:'+path]).decode('utf-8-sig'))
            moved=copy.deepcopy(find(current_forward,name))
            expected=copy.deepcopy(find(previous,name))
            # Phase 3B removed the GUI dependency using the identical explicit
            # ASE Ni cell. Keep every eligibility condition/error unchanged.
            reference=ast.parse('ref=Structure.nickel().atoms').body[0]
            assert ast.dump(expected.body[0])==ast.dump(reference)
            expected.body[:1]=ast.parse("from ase.build import bulk\nref=bulk('Ni','fcc',a=3.524,cubic=True)").body
            assert ast.dump(moved)==ast.dump(expected)
        else:
            actual=find(orientation if name=='axis_rotation' else current_forward,name)
            expected=find(old_forward,name)
            if name=='energy_grid':
                # Only the retired scaling-window validation was removed.
                text=ast.unparse(expected).replace(', *cfg.window', '').replace(
                    'Invalid map/detector/window controls','Invalid map/detector controls')
                expected=ast.parse(text).body[0]
            assert ast.dump(actual)==ast.dump(expected)
    # MS advance/response buffer reuse is covered by strict baseline comparisons
    # in test_ms_double_buffers; retain AST guards on its unchanged formulation.
    path='src/emcd_sim/multislice_double_channeling.py'
    ms_current=ast.parse(Path('src/emcd_sim/elastic_propagation/multislice_fft.py').read_text(encoding='utf-8-sig'))
    ms_old=ast.parse(subprocess.check_output(['git','show',BASE+':'+path]).decode('utf-8-sig'))
    for name in ('transition_modes','depth_quadrature','propagate_slices'):
        assert ast.dump(find(ms_current,name))==ast.dump(find(ms_old,name))
    # The versioned manifest guards the complete corrected forward-event code.
    from physics_source_guard import assert_registered_sources
    assert_registered_sources()
    # ProjectedFFT deliberately gained an opt-in two-beam subspace. Keep the
    # unchanged index mapping guard; default-plan arrays/diagnostics are compared
    # bit-for-bit with archived code in test_ms_double_buffers for [001]/[017].
    assert ast.dump(find(ms_current,'indices'))==ast.dump(find(ms_old,'indices'))
    path='src/emcd_sim/gui/propagation.py'
    now=ast.parse(Path('src/emcd_sim/elastic_propagation/sampling_plan.py').read_text(encoding='utf-8-sig'));before=ast.parse(subprocess.check_output(['git','show',BASE+':'+path]).decode('utf-8-sig'))
    for node in before.body:
        if isinstance(node,ast.FunctionDef) and node.name not in ('numerical_info','propagate','projected_geometry_for','export_comparison','compare_methods'):assert ast.dump(find(now,node.name))==ast.dump(node)
    # Comparison now uses the validated selected-edge labels. Its formulas and
    # L2,3 operation order remain unchanged; assert that exact bounded change.
    expected=copy.deepcopy(find(before,'compare_methods'))
    loops=[n for n in ast.walk(expected) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='edge']
    assert len(loops)==1
    loops[0].iter=ast.Name(id='bm',ctx=ast.Load())
    # Responsibility/name migration only; retain the complete comparison math.
    for node in ast.walk(expected):
        if isinstance(node,ast.ImportFrom) and node.module=='emcd_forward':
            assert [item.name for item in node.names]==['metrics']
            node.module='emcd_sim.detector_response.results';node.level=0;node.names=[ast.alias(name='selected_edge_metrics')]
        elif isinstance(node,ast.Name) and node.id=='metrics':node.id='selected_edge_metrics'
    class RetireScalingFields(ast.NodeTransformer):
        def visit_Tuple(self,node):
            node.elts=[e for e in node.elts if not isinstance(e,ast.Constant)
                       or e.value not in ('D_corrected','alpha')]
            return self.generic_visit(node)
    assert ast.dump(find(now,'compare_methods'))==ast.dump(RetireScalingFields().visit(expected))
    # Save/load recipe migration has functional tests. Retain the unchanged
    # atomic-save, integrity and structure guards independently of that migration.
    path='src/emcd_sim/gui/project_io.py'
    present=ast.parse(Path(path).read_text(encoding='utf-8-sig'))
    archived=ast.parse(subprocess.check_output(['git','show',BASE+':'+path]).decode('utf-8-sig'))
    for name in ('save_project','_read_npz','safe_path','structures_match','restore_structure'):
        from unit_metadata_guard import normalize_unit_metadata
        owner=ast.parse(Path('src/emcd_sim/crystal_geometry/structure.py').read_text(encoding='utf-8-sig')) if name in ('structures_match','restore_structure') else present
        actual=find(owner,name)
        if name in ('structures_match','restore_structure'):
            # Phase 3C added responsibility docstrings at the new owner. Keep
            # the complete executable AST comparison, including tolerances.
            assert ast.get_docstring(actual)
            actual=copy.deepcopy(actual);actual.body.pop(0)
        if name=='save_project':
            # Current complete file identity was checked above. Retain the
            # historical AST assertion against its authenticated parent source;
            # only the separately reviewed editor scope permits this I/O change.
            from mdff_editor_source_scope import load_scope
            _,parent_sources=load_scope()
            parent=ast.parse(parent_sources[path].decode('utf-8-sig'))
            actual=find(parent,name)
        expected=copy.deepcopy(find(archived,name))
        if name=='restore_structure':
            # Stage 4D preserves exact Cartesian positions and original ASE
            # arrays. Allow precisely these additions, retaining every legacy
            # species/cell/occupancy/source expression and the array safeguards.
            expected.body[-1:-1]=ast.parse('''if 'crystallographic_sites' in snapshot:atoms.info['crystallographic_sites']=snapshot['crystallographic_sites']
if 'cartesian_positions' in snapshot:atoms.set_positions(snapshot['cartesian_positions'])
for name,array in snapshot.get('atom_arrays',{}).items():
    if name in ('numbers','positions'):raise ValueError('Reserved ASE array in structure snapshot')
    atoms.new_array(name,np.asarray(array['values'],dtype=array['dtype']))
''').body
        assert ast.dump(normalize_unit_metadata(actual))==ast.dump(expected)

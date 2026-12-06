"""Display-only changes preserve computations and project values."""
from emcd_sim.study_presets import nickel_geometry_settings
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import ast,hashlib,json,re,sys
from dataclasses import asdict
import numpy as np
import pytest
from PySide6 import QtWidgets
from unittest.mock import patch
from unit_source_snapshots import load_snapshots,assert_reviewed_current_sources

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
FILES=['gui/app.py','gui/geometry.py','gui/propagation.py','gui/emcd_forward.py','gui/project_io.py','gui/stage_b.py','gui/results.py','gui/prb_benchmark.py','scattering.py']
# Existing approved canonical hashes from physics_source_manifest_v1.json.
# Raw Windows CRLF hashes are not portable to Linux/macOS checkouts.
KERNELS={'single_channeling_tensor.py':'ac8a150fd370615b74886aeb81564a2fdd6b15e3d5da94e58ea1982afba8610d','double_channeling.py':'5b641bc918250b6402f4bcf6c31c1f3fec1425714098a1c99ed04e321b7ef06b','multislice_double_channeling.py':'f7cc80b8de0898123813d6f1a284519df3790516ffa5660634bfccc838c437c5'}

class Labels(ast.NodeTransformer):
    def visit_Constant(self,node):
        if isinstance(node.value,str):return ast.copy_location(ast.Constant(value='<label>'),node)
        return node

def test_only_string_literals_changed_no_numeric_or_execution_changes():
    manifest,sources=load_snapshots()
    assert manifest['files']==FILES
    for name in FILES:
        rel='src/emcd_sim/'+name
        old=sources['pre_unit/'+rel].decode('utf-8')
        new=sources['unit/'+rel].decode('utf-8')
        assert ast.dump(Labels().visit(ast.parse(old)))==ast.dump(Labels().visit(ast.parse(new))),name


def test_current_sources_match_separately_reviewed_scope():
    assert_reviewed_current_sources()


def test_current_scope_manifest_cannot_update_itself():
    from unit_source_snapshots import FIXTURES
    raw=(FIXTURES/'unified_elastic_current_scope_v1.json').read_bytes()
    with pytest.raises(AssertionError,match='Unreviewed current scope manifest'):
        assert_reviewed_current_sources(scope_bytes=raw+b'changed')


@pytest.mark.parametrize('component',['manifest','archive'])
def test_snapshot_guard_rejects_unreviewed_fixture_changes(component):
    from unit_source_snapshots import FIXTURES
    path=FIXTURES/('unit_label_sources_v1.json' if component=='manifest' else 'unit_label_sources_v1.zip')
    data=path.read_bytes()+b'changed'
    with pytest.raises(AssertionError,match='Unreviewed snapshot'):
        load_snapshots(**{component+'_bytes':data})


@pytest.mark.parametrize('name,before,after',[
    ('structure_geometry.py','.5*lam*','.6*lam*'),
    ('forward_settings.py','slice_step: float=2.','slice_step: float=3.'),
    ('forward_settings.py',"worker_mode: str='automatic'","worker_mode: str='manual'"),
    ('structure_geometry.py','np.asarray(tilt)*.001/','np.asarray(tilt)*.002/'),
    ('gui/project_io.py',"manifest.get('schema_version')","manifest.get('renamed_schema')"),
    ('gui/app.py','self.show_laue.setChecked(True)','self.show_laue.setChecked(False)'),
])
def test_current_source_guard_rejects_unapproved_changes(name,before,after):
    path='src/emcd_sim/'+name
    from physics_core_scope import current_path
    live=current_path(ROOT,path)
    text=(ROOT/live).read_text(encoding='utf-8-sig')
    assert before in text
    with pytest.raises(AssertionError,match='Unreviewed current source: '+live):
        assert_reviewed_current_sources({live:text.replace(before,after).encode('utf-8')})


def test_historical_and_current_guards_work_without_git():
    # Block every external process, including Git, rather than skipping on an
    # installed/exported tree with no .git directory or historical objects.
    with patch('subprocess.Popen',side_effect=AssertionError('No Git/process allowed')):
        test_only_string_literals_changed_no_numeric_or_execution_changes()
        test_historical_windows_identity_and_original_units_preserved()
        assert_reviewed_current_sources()

def test_approved_default_physics_kernel_content_unchanged_across_line_endings():
    from physics_source_guard import canonical_sha256,recorded_kernel_sources,KERNEL_PATHS,REFACTORED_KERNELS
    from single_element_source_guard import assert_current_extension,extension
    from mdff_usability_source_scope import current_sources
    assert_current_extension()
    current=current_sources(extension());recorded=recorded_kernel_sources()
    for name,sha in KERNELS.items():
        path='src/emcd_sim/'+name
        live=KERNEL_PATHS[path]
        assert current[live]==REFACTORED_KERNELS[path]
        for raw,expected in (((ROOT/live).read_bytes(),current[live]),(recorded[path],sha)):
            lf=raw.decode('utf-8-sig').replace('\r\n','\n').encode('utf-8')
            for checkout in (raw,lf,lf.replace(b'\n',b'\r\n')):
                assert canonical_sha256(checkout)==expected,name

def test_unit_changes_give_identical_bw_ms_single_double_numerical_arrays():
    d=Path(os.environ.get('EMCD_UNIT_IDENTITY_DIRECTORY',str(ROOT/'outputs/unit_labels')))
    if not all((d/name).is_file() for name in ('baseline.npz','standardized.npz')):
        pytest.skip('Optional external 160-array evidence unavailable; set EMCD_UNIT_IDENTITY_DIRECTORY')
    with np.load(d/'baseline.npz',allow_pickle=False) as old,np.load(d/'standardized.npz',allow_pickle=False) as new:
        assert set(old.files)==set(new.files) and len(old.files)==160
        for key in old.files:np.testing.assert_array_equal(new[key],old[key],err_msg=key)

def test_current_reciprocal_display_strings_and_legacy_project_keys():
    paths={'src/emcd_sim/'+name for name in (
        'gui/app.py','gui/geometry.py','elastic_propagation/sampling_plan.py',
        'detector_response/results.py','gui/project_io.py','gui/calculation_controls.py',
        'gui/results.py','gui/prb_benchmark.py','elastic_propagation/potentials.py',
        'forward_settings.py',
    )}
    for name in sorted(paths):
        tree=ast.parse((ROOT/name).read_text(encoding='utf-8'))
        documentation={item.body[0].value for item in ast.walk(tree)
            if isinstance(item,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))
            and ast.get_docstring(item,clean=False) is not None}
        for node in ast.walk(tree):
            if isinstance(node,ast.Constant) and isinstance(node.value,str) and node not in documentation:
                assert not re.search(r'cycles?\s*(?:/|per\s+)(?:angstrom|Å|A)',node.value,re.I),name
    from emcd_sim.crystal_geometry.structure import Settings
    import emcd_sim
    assert Path(emcd_sim.__file__).resolve().is_relative_to(ROOT/'src')
    from emcd_sim.forward_settings import NiForwardSettings
    from emcd_sim.gui.project_io import settings_from_dict,config_from_dict
    s=nickel_geometry_settings();cfg=NiForwardSettings()
    assert settings_from_dict(json.loads(json.dumps(asdict(s))))==s
    assert config_from_dict(json.loads(json.dumps(asdict(cfg))))==cfg
    # Compatibility names are intentionally not renamed or numerically converted.
    src=(ROOT/'src/emcd_sim/gui/prb_benchmark.py').read_text(encoding='utf-8')
    assert 'detector_centres_cycles_per_angstrom=' in src and 'aperture_radius_cycles_per_angstrom=' in src

def test_gui_units_do_not_start_workers(tmp_path):
    from emcd_sim.gui.app import MainWindow,PreviewWorker
    from emcd_sim.gui.calculation_worker import EMCDWorker
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    # This units/worker assertion needs widget state, not queued painting of a
    # hidden window. Real rendering remains covered by the GUI workflow tests.
    with patch.object(FigureCanvasQTAgg,'draw_idle'),patch.object(PreviewWorker,'start') as elastic,patch.object(EMCDWorker,'start') as inelastic:
        w=MainWindow(workspace=tmp_path)
        assert [w.table.horizontalHeaderItem(i).text() for i in range(1,4)]==['qx (Å⁻¹)','qy (Å⁻¹)','s_g (Å⁻¹)']
        assert w.spin['kv'].value()==300 and w.spin['slice_step'].value()==2.
        w.refresh();elastic.assert_not_called();inelastic.assert_not_called();w.close();w.deleteLater();app.processEvents()

def test_current_guides_explain_reciprocal_conventions_without_rescaling():
    paths=['README.md','docs/USER_GUIDE.md','docs/QUICK_START.md','docs/ARCHITECTURE.md','docs/ROADMAP.md','docs/SINGLE_CHANNELING_QUANTITATIVE.md','docs/SINGLE_CHANNELING_TENSOR.md','docs/NI_017_CASE_STUDY_GUIDE.md','docs/PHYSICAL_UNITS.md']
    for name in paths:
        text=(ROOT/name).read_text(encoding='utf-8');assert not re.search(r'cycles?\s*(?:/|per\s+)(?:angstrom|Å|A)',text,re.I),name
    text=(ROOT/'docs/PHYSICAL_UNITS.md').read_text(encoding='utf-8')
    assert '|g_hkl| = 1/d_hkl' in text and 'Q = 2πg' in text and 'never adds another conversion' in text

def test_historical_windows_identity_and_original_units_preserved():
    rel='docs/WINDOWS_BETA_3.md'
    _,sources=load_snapshots()
    old=sources['pre_unit/'+rel].decode('utf-8')
    new=(ROOT/rel).read_text(encoding='utf-8')
    for line in old.splitlines():
        if any(k in line for k in ('Package version:','Windows numeric','Defaults remain')):assert line in new
    assert 'not present in this executable' in new and 'separately approved' in new

@pytest.mark.parametrize('mutation',['number','call','branch','unapproved_label'])
def test_metadata_alias_guard_rejects_computational_or_unapproved_changes(mutation):
    import copy
    from unit_metadata_guard import normalize_unit_metadata,RECIPROCAL
    original=ast.parse((ROOT/'src/emcd_sim/detector_response/results.py').read_text(encoding='utf-8'))
    changed=copy.deepcopy(original)
    if mutation=='number':
        node=next(n for n in ast.walk(changed) if isinstance(n,ast.Constant) and type(n.value) in (int,float))
        node.value+=123
    elif mutation=='call':
        node=next(n for n in ast.walk(changed) if isinstance(n,ast.Call));node.func=ast.Name(id='unapproved_call',ctx=ast.Load())
    elif mutation=='branch':
        node=next(n for n in ast.walk(changed) if isinstance(n,ast.If));node.test=ast.Constant(value=False)
    else:
        node=next(n for n in ast.walk(changed) if isinstance(n,ast.Constant) and n.value in RECIPROCAL);node.value='unapproved unit convention'
    assert ast.dump(normalize_unit_metadata(changed))!=ast.dump(normalize_unit_metadata(original))

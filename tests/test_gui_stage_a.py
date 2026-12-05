"""Stage A only: real geometry, CIF compatibility, coordinate events, workers."""
from emcd_sim.study_presets import nickel_geometry_settings
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest,uuid,threading
import importlib.util
if not all(importlib.util.find_spec(name) for name in ('ase','PySide6')):
    raise unittest.SkipTest('Stage A GUI checks require the optional .[gui] dependencies')
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
import numpy as np
from ase.io import write
from ase.build import bulk
from PySide6 import QtWidgets
from matplotlib.backend_bases import MouseEvent
from emcd_sim.crystal_geometry.structure import Structure, Settings, orientation, geometry, elastic_model, align_bragg, excitation, za_from_tilt, tilt_from_za
from emcd_sim.gui.geometry import indices, preview
from emcd_sim.gui.app import MainWindow
from legacy_geometry import Ni017Geometry


class GeometryTests(unittest.TestCase):
    def test_benchmark_orientation_hamiltonian_and_preview(self):
        structure=Structure.nickel();cfg=nickel_geometry_settings(voltage=200,tilt=(-7.116725439974256,0),beam_cutoff=3.2,potential_cutoff=2.2,elastic_provider='nickel-lobato-2014');m=elastic_model(structure,cfg);reference=Ni017Geometry().model().elastic
        np.testing.assert_allclose(orientation(structure.atoms.cell.array,cfg.zone),Ni017Geometry().frame,atol=1e-14)
        self.assertEqual(m.beams.hkl,reference.beams.hkl)
        np.testing.assert_allclose(m.hamiltonian_nm_inv(),reference.hamiltonian_nm_inv(),atol=1e-13)
        r=preview(structure,cfg);np.testing.assert_allclose(r['amplitudes'],reference.amplitudes(np.array([0.,30.])),atol=1e-12)
        self.assertAlmostEqual(r['intensity'].sum(),1.)
        self.assertEqual(indices('[017]',True),(0,1,7));self.assertEqual(indices('0 -2 -14',True),(0,-1,-7))
        self.assertEqual(indices('4 0 0'),(4,0,0))

    def test_actual_arbitrary_orientation_bragg_locks_and_coordinates(self):
        structure=Structure.nickel()
        for zone,target in [((0,0,1),(2,0,0)),((7,1,0),(0,0,2)),((1,1,1),(2,-2,0)),((0,1,7),(2,0,0))]:
            c,R,h,g,m=geometry(structure,replace(nickel_geometry_settings(),zone=zone,target=target))
            np.testing.assert_allclose(R@R.T,np.eye(3),atol=1e-14);self.assertAlmostEqual(np.linalg.det(R),1.)
            self.assertTrue(all(np.dot(t,zone)==0 for t in h))
            self.assertTrue(all(abs(c.g_vector(t)[2])<1e-12 for t in h))
        for g,lock in [([.6,0],'Y'),([0,.4],'X'),([.4,.3],'None')]:
            t=align_bragg(g,[12,-9],200,lock);self.assertAlmostEqual(float(excitation(g,t,200)),0.,places=14)
            if lock=='Y':self.assertEqual(t[1],-9)
            if lock=='X':self.assertEqual(t[0],12)
        with self.assertRaises(ValueError):align_bragg([.6,0],[0,0],200,'X')
        for voltage in (80,200,300):
            np.testing.assert_allclose(tilt_from_za(za_from_tilt([5,-25],voltage),voltage),[5,-25])

    @patch.dict(os.environ, {'EMCD_SIM_LEGACY_ATOMIC_TABLE': ''})
    def test_ase_cif_import_and_material_gate(self):
        # Preserve the unconfigured-provider control even when other tests
        # opt into the external table. Configured multi-element cases have
        # separate integration tests in test_legacy_atomic_factors.py.
        folder=Path('outputs')/('gui_cif_test_'+uuid.uuid4().hex);folder.mkdir()
        for element in ('Ni','Cu'):
            file=folder/(element+'.cif');write(file,bulk(element,'fcc',a=3.524,cubic=True))
            s=Structure.from_cif(file);self.assertEqual(s.atoms.get_chemical_formula(),element+'4');self.assertEqual(len(s.sha256),64)
            self.assertIn('Fractional positions',s.description());geometry(s,nickel_geometry_settings())
            if element=='Cu':
                self.assertFalse(s.elastic_reason)  # Bundled unified factors are available.
                self.assertTrue(s.elastic_reason_for('nickel-lobato-2014'))
                with self.assertRaises(ValueError):elastic_model(s,nickel_geometry_settings(elastic_provider='nickel-lobato-2014'))
            else:self.assertFalse(s.elastic_reason)
        s=Structure.nickel();s.atoms.info['occupancy']={'0':{'Ni':.5}}
        self.assertTrue(s.elastic_reason)


class InteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    def setUp(self):
        # Persisted desktop layout must not move a synthetic test click outside
        # the canvas. Each interaction test starts with its own preferences.
        self.window=MainWindow(workspace=Path('outputs')/('gui_stage_a_'+uuid.uuid4().hex))
        self.window.show();self.app.processEvents()
    def tearDown(self):
        if self.window.busy:self.window.cancel();self.window.worker.wait(5000);self.app.processEvents()
        self.window.close();self.app.processEvents()

    def test_zoomed_mouse_coordinates_reflection_and_stale_state(self):
        w=self.window;w.mode.setCurrentIndex(1);w.ax.set_xlim(-.4,.8);w.ax.set_ylim(-.5,.5);w.canvas.draw()
        point=np.array([.12,-.24]);x,y=w.ax.transData.transform(point)
        event=MouseEvent('button_press_event',w.canvas,x,y,button=1);w.clicked(event)
        np.testing.assert_allclose(w.settings().tilt,tilt_from_za(point,w.settings().voltage),atol=1e-8)
        self.assertEqual(w.settings().zone,(0,1,7))
        old_detectors=w.detectors.copy();w.set_tilt([0,10]);np.testing.assert_array_equal(w.detectors,old_detectors)
        w.target.setText('-2 0 0');w.apply_orientation();w.mode.setCurrentIndex(0);w.ax.set_xlim(-.8,.8);w.canvas.draw()
        g=w.current[3][w.current[2].index((2,0,0))];x,y=w.ax.transData.transform(g)
        w.clicked(MouseEvent('button_press_event',w.canvas,x,y,button=1));self.assertEqual(w.settings().target,(2,0,0))
        w.lock.setCurrentText('Y');w.align();self.assertEqual(w.settings().tilt[1],10)
        g=w.current[3][w.current[2].index(w.settings().target)]
        self.assertAlmostEqual(float(excitation(g,w.settings().tilt,w.settings().voltage)),0.,places=10)
        # Unapplied text must never reuse the old zone's reciprocal geometry.
        w.zone.setText('7 1 0');w.target.setText('0 0 2');w.align()
        np.testing.assert_allclose(w.current[1],orientation(w.structure.atoms.cell.array,(7,1,0),(0,0,2)))
        self.assertIn((0,0,2),w.current[2])
        with patch.dict(os.environ, {'EMCD_SIM_LEGACY_ATOMIC_TABLE': ''}):
            w.elastic_provider_box.setCurrentIndex(w.elastic_provider_box.findData('nickel-lobato-2014'))
            w.structure=Structure(bulk('Cu','fcc',a=3.6,cubic=True));w.refresh();self.assertFalse(w.run_button.isEnabled())
            self.assertTrue(all(not w.tabs.isTabEnabled(i) for i in (1,2,3)))

    def test_cancel_does_not_register_completed_physics(self):
        entered=threading.Event();release=threading.Event();w=self.window
        def slow_preview(structure,settings,**kwargs):
            entered.set();release.wait(5);return preview(structure,settings,**kwargs)
        with patch('emcd_sim.gui.app.preview',slow_preview):
            w.start_preview();self.assertTrue(entered.wait(5));self.assertFalse(w.inputs.isEnabled())
            w.cancel();release.set();self.assertTrue(w.worker.wait(5000));self.app.processEvents()
        self.assertIsNone(w.last_result);self.assertEqual(w.history,[]);self.assertFalse(w.busy)

    def test_worker_failure_is_not_success(self):
        w=self.window;messages=[];w.error=messages.append
        with patch('emcd_sim.gui.app.preview',side_effect=ValueError('Focused failure check')):
            w.start_preview();self.assertTrue(w.worker.wait(5000));self.app.processEvents()
        self.assertEqual(messages,['Focused failure check']);self.assertEqual(w.run_outcome,'failed')
        self.assertEqual(w.progress.value(),0);self.assertEqual(w.history,[]);self.assertFalse(w.busy)


if __name__=='__main__':unittest.main()

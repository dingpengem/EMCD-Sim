"""Opt-in portable-build acceptance using real Qt widgets and small BW/MS jobs."""
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
import time

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

_TARGETS = {'001': (2, 0, 0), '017': (2, 0, 0), '117': (2, -2, 0),
            '111': (2, -2, 0), '710': (0, 0, 2)}

def run(output, orientation='017'):
    from ..gui.app import MainWindow, add_about_menu
    from emcd_sim.provenance import build_info
    from ..gui.project_io import fingerprints, load_project, save_project
    from ..gui.result_export import export_result, save_figure
    from emcd_sim.parallel_resources import native_backend_info

    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    if not QtGui.QFontDatabase.families():
        from matplotlib import get_data_path
        font = QtGui.QFontDatabase.addApplicationFont(str(Path(get_data_path())/'fonts/ttf/DejaVuSans.ttf'))
        app.setFont(QtGui.QFont(QtGui.QFontDatabase.applicationFontFamilies(font)[0], 9))
    w = MainWindow(output/'workspace')
    w.model_box.setCurrentIndex(0);w.validate_xmcd(show_error=False)
    info = build_info()
    assert info['physics_convention'] == 'forward_born_dagger_g_minus_h_v1'
    w.setWindowTitle(info['label'])
    about = add_about_menu(w)
    report = dict(build=info, frozen=bool(getattr(sys, 'frozen', False)), executable=sys.executable,
                  started_utc=datetime.now(timezone.utc).isoformat(), platform=platform.platform(),
                  qt_platform=app.platformName(), native=native_backend_info(), errors=[], cases=[],
                  layout_checks=[], heartbeats=0, clean_machine_tested=False)
    start = time.perf_counter()
    state = dict(stage='boot')

    def write():
        (output/'acceptance.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')

    def fail(message):
        if report.get('complete') or state.get('failed'):
            return
        state['failed'] = True
        import traceback
        report['errors'].append(repr(message)); report['complete'] = False
        report['failure_stage'] = dict(state)
        if isinstance(message, Exception):
            report['traceback'] = ''.join(traceback.format_exception(message))
        write()
        if w.busy:
            w.cancel()
        else:
            w.project_dirty=False;w.close(); app.exit(2)

    w.error = fail
    previous_hook = sys.excepthook
    sys.excepthook = lambda kind, value, tb: fail(str(value))

    def boot():
        try:
            s = w.settings()
            assert (s.voltage, s.beam_cutoff, s.potential_cutoff) == (300, 2.5, 2.0)
            assert w.spin['grid'].value() == 97 and w.memory_budget.value() == 2048
            assert w.worker_mode.currentIndex() == 0
            assert w.spin['slice_step'].value() == 2.
            # Automatic starting presets are an explicit historical Ni case.
            w.declaration.setChecked(True);w.show_structure_viewer();w.reference_ni.setChecked(True)
            assert w.mdff_dialog.apply_configuration() is not None,w.mdff_dialog.status.text()
            w.structure_viewer.apply_groups()
            edits=[]
            for mode in (0,1):
                w.numerical_mode.setCurrentIndex(mode)
                w.propagation_box.setCurrentIndex(1)
                assert w.spin['slice_step'].isEnabled() and not w.spin['slice_step'].isHidden()
                for value in (.04,.5,1.,2.,5.,10.):
                    w.spin['slice_step'].lineEdit().setText(str(value))
                    w.spin['slice_step'].interpretText()
                    assert w.forward_settings().slice_step == value
                    for solver in (0,1,2):
                        w.propagation_box.setCurrentIndex(solver)
                        assert w.spin['slice_step'].value() == value
                    edits.append(dict(mode=mode,value=value))
                w.numerical_mode.setCurrentIndex(1-mode)
                assert w.spin['slice_step'].value()==10.
            w.project_dirty=False  # Discard only this acceptance input draft.
            w.new_project();assert w.spin['slice_step'].value()==2.
            report['slice_step_control']=dict(default_nm=2.,range_nm=[.001,10.],edits=edits)
            report['defaults'] = dict(settings=asdict(s), grid=97, memory_budget_mib=2048,
                                      worker_mode='automatic')
            report['screen'] = dict(available=w.screen().availableGeometry().getRect(),
                                    logical_dpi=w.screen().logicalDotsPerInch(),
                                    device_pixel_ratio=w.devicePixelRatioF())
            def dismiss_about():
                dialog = app.activeModalWidget()
                if not isinstance(dialog, QtWidgets.QDialog):
                    fail('About dialog did not open'); return
                try:
                    summary = dialog.findChild(QtWidgets.QLabel)
                    details = dialog.findChild(QtWidgets.QPlainTextEdit)
                    buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
                    ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
                    assert info['display_version'] in summary.text()
                    assert info['commit'] in summary.text()
                    assert details.isReadOnly() and details.toPlainText() == json.dumps(info, indent=2)
                    assert w.screen().availableGeometry().contains(dialog.frameGeometry())
                    assert ok.isVisible() and ok.isEnabled() and not details.isAncestorOf(ok)
                    ok.click()
                    assert not dialog.isVisible()
                    report['about_verified'] = True
                except Exception as exc:
                    dialog.reject()
                    fail(exc)
            QtCore.QTimer.singleShot(150, dismiss_about)
            about.trigger()
            w.resize(1280, 720)
            QtCore.QTimer.singleShot(250, layout_check)
        except Exception as exc:
            fail(exc)

    def layout_check():
        try:
            assert w.splitter.count() == 3 and not hasattr(w.responsive, 'pages')
            assert all(p.isVisible() for p in w.responsive.panels)
            before = asdict(w.settings())
            tilt = w.spin['tx'].value()
            w.spin['tx'].setValue(tilt + .1)
            assert abs(w.settings().tilt[0] - tilt - .1) < 1e-8
            w.spin['tx'].setValue(tilt)
            step = w.step.currentText(); w.step.setCurrentText('0.01')
            assert w.spin['tx'].singleStep() == .01
            w.step.setCurrentText(step)
            assert asdict(w.settings()) == before
            limits = w.ax.get_xlim(), w.ax.get_ylim()
            w.basis_view_button.click(); w.basis_view_button.click()
            assert (w.ax.get_xlim(), w.ax.get_ylim()) == limits
            body = w.geometry_options.body
            w.geometry_options.header.click(); w.geometry_options.header.click()
            assert w.geometry_options.body is body
            w.splitter.moveSplitter(w.width()//3, 1)
            report['layout_checks'].append(dict(size=w.size().toTuple(), sizes=w.splitter.sizes(),
                                                settings_diffraction_visible=True))
            w.resize(1092, 600)
            QtCore.QTimer.singleShot(250, small_layout)
        except Exception as exc:
            fail(exc)

    def small_layout():
        try:
            assert all(p.isVisible() for p in w.responsive.panels)
            assert w.responsive.panels[0].width() >= 280 and w.responsive.panels[1].width() >= 300
            w.responsive.browser_section.setChecked(True)
            w.responsive.browser_section.setChecked(False)
            assert w.responsive.browser_section.header.isVisible()
            report['layout_checks'].append(dict(size=w.size().toTuple(), sizes=w.splitter.sizes(),
                                                settings_diffraction_visible=True, simulated_geometry=True))
            # Explicit, bounded acceptance settings; never change production defaults.
            w.numerical_mode.setCurrentIndex(1)
            w.set_values(dict(thickness=1, beam=.9, potential=1.8, grid=9, depth=5,
                              energy=9, subpixels=4, fft_grid=24, slice_step=2.))
            # Include off-row beams in the two priority minor-zone smoke tests.
            if orientation in ('017', '117'):
                w.set_values(dict(beam=3.2, potential=3.8, fft_grid=32))
            w.zone.setText(' '.join(orientation)); w.target.setText(' '.join(map(str, _TARGETS[orientation])))
            w.apply_orientation(); w.align(); w.restore_detectors()
            w.propagation_box.setCurrentIndex(2); w.energy_scope.setCurrentIndex(w.energy_scope.findData('edges'))
            w.model_box.setCurrentIndex(0);w.validate_xmcd(show_error=False);w.declaration.setChecked(True)
            w.show_structure_viewer()
            assert w.mdff_dialog.apply_configuration() is not None,w.mdff_dialog.status.text()
            w.structure_viewer.apply_groups()
            w.refresh()
            report['smoke_profile'] = dict(settings=asdict(w.settings()), config=asdict(w.forward_settings()),
                                           scope='Tiny selected-energy smoke, not a convergence benchmark')
            from emcd_sim.crystal_geometry.structure import excitation
            s = w.settings()
            g = w.current[3][w.current[2].index(s.target)]
            assert abs(float(excitation(g, s.tilt, s.voltage))) < 1e-10
            report['bragg_verified'] = True
            report['resource_preview'] = w.memory_label.text()
            report['resource_warnings'] = w.compute_resources.estimate.toolTip().splitlines()
            if orientation == '111':
                assert any(
                    '[111]' in warning and 'convergence is not certified' in warning
                    for warning in report['resource_warnings']
                ), 'The resource estimate did not display the Ni [111] convergence warning'
            state['stage'] = 'preview'
            w.start_preview()
            assert w.busy
        except Exception as exc:
            fail(exc)

    def launch_case(channeling):
        w.browser.table.clearSelection()  # Retain each acceptance case as a new run.
        w.channeling_box.setCurrentIndex(channeling)
        state.update(stage='calculation', channeling=channeling)
        w.start_emcd()
        assert w.busy, 'Small EMCD worker did not start'

    def tick():
        report['heartbeats'] += 1
        if state.get('failed'):
            if not w.busy and (w.worker is None or not w.worker.isRunning()):
                w.project_dirty=False;w.close(); app.exit(2)
            return
        if time.perf_counter() - start > 180:
            fail('Desktop acceptance timeout'); return
        if w.busy or (w.worker is not None and w.worker.isRunning()):
            return
        try:
            if state['stage'] == 'preview':
                assert w.last_result is not None and np.isfinite(w.last_result['intensity']).all()
                report['elastic_preview'] = True
                launch_case(0)
            elif state['stage'] == 'calculation':
                assert w.run_outcome == 'completed', w.run_outcome
                r = w.emcd_result
                assert set(r['methods']) == {'bloch', 'fft-multislice'}
                assert r['settings'].zone == tuple(map(int, orientation))
                assert r['settings'].target == _TARGETS[orientation]
                numerics=r['metadata']['numerics']
                assert r['config'].slice_step==numerics['requested_max_slice_step_nm']==2.
                assert numerics['actual_slice_step_nm']<=2.
                for method in r['methods'].values():
                    assert np.isfinite(method['spectra']['I_A_plus']).all()
                execution = r['metadata']['execution']
                workers = execution['effective_workers']['bloch']
                if state['channeling'] == 0:
                    assert workers == 1
                else:
                    assert 1 <= workers <= execution['cpu_worker_limit']
                before = fingerprints(r)
                folder = output/('single' if state['channeling'] == 0 else 'double')
                save_project(r, folder)
                opened = load_project(folder)
                assert fingerprints(opened) == before
                w.display_saved_result(opened)
                w.use_result_settings()
                assert w.forward_settings().slice_step==2.
                for view in (w.maps_view, w.eels_view):
                    view.component_mode.setCurrentIndex(1); view.component_mode.setCurrentIndex(0)
                assert fingerprints(opened) == before
                save_figure(w.maps_view.figure, output/(folder.name+'_maps.png'))
                save_figure(w.eels_view.figure, output/(folder.name+'_eels.svg'))
                export_result(opened, output/(folder.name+'_exports'))
                report['cases'].append(dict(channeling=folder.name, methods=list(r['methods']),
                                            execution=execution, save_reopen=True, exports=True,
                                            displayed_arrays_unchanged=True, fingerprints=before))
                w.grab().save(str(output/(folder.name+'_completed.png')))
                if state['channeling'] == 0:
                    state['stage'] = 'between'
                    QtCore.QTimer.singleShot(200, lambda: launch_case(1))
                else:
                    state['stage'] = 'done'
                    w.store_ui_preferences(); w.project_dirty=False;w.close()
                    report.update(complete=True, closed_cleanly=not w.isVisible(),
                                  elapsed_seconds=time.perf_counter()-start)
                    write(); app.quit()
        except Exception as exc:
            fail(exc)

    w.show()
    timer = QtCore.QTimer(w); timer.timeout.connect(tick); timer.start(25)
    QtCore.QTimer.singleShot(300, boot)
    try:
        code = app.exec()
        return code if report.get('complete') else 2
    finally:
        sys.excepthook = previous_hook

"""Preview eligibility and working settings only: no wave propagation."""
from emcd_sim.study_presets import nickel_geometry_settings
from pathlib import Path

import pytest
from PySide6 import QtWidgets

from test_multisite_gui_run import app, window, controls
from emcd_sim.gui import app as gui
from emcd_sim.crystal_geometry.structure import Settings, Structure, geometry
from emcd_sim.forward_settings import NiForwardSettings
from emcd_sim.gui.numerical_settings import resolve_parameters


def test_manual_cutoff_refresh_and_absent_target_preview_request(window,monkeypatch):
    path=Path(__file__).parent/'fixtures/Fe3O4_inverse_spinel.cif'
    monkeypatch.setattr(QtWidgets.QFileDialog,'getOpenFileName',lambda *a,**k:(str(path),''))
    window.load_cif();window.numerical_mode.setCurrentIndex(1)
    window.spin['beam'].setValue(3.2)
    assert not window.run_button.isEnabled()
    assert '143 beams' in window.run_button.toolTip() and '121' in window.run_button.toolTip()
    window.spin['beam'].setValue(2.)  # Signal path, deliberately no explicit refresh.
    assert len(window.current[2])==59
    assert window.settings().beam_cutoff==2 and window.drawn_settings==window.settings()
    assert (2,0,0) not in window.current[2]  # Fe3O4 extinction, not invalid orientation.
    assert window.run_button.isEnabled(),window.run_button.toolTip()
    assert not window.align_button.isEnabled()
    assert all(r[3] is None and r[4] is None for r in window.structure_viewer.editor.rows())
    monkeypatch.setattr(gui.PreviewWorker,'start',lambda worker:None)
    window.start_preview()
    assert window.busy and window.worker.settings.beam_cutoff==2
    assert len(window.worker.structure.atoms)==56
    window.finished()
    window.numerical_mode.setCurrentIndex(0);window.numerical_mode.setCurrentIndex(1)
    assert window.run_button.isEnabled() and window.settings().beam_cutoff==2
    window.basis_mode.setCurrentIndex(1)
    assert not window.run_button.isEnabled()
    assert 'No nonzero ZOLZ reflections' in window.run_button.toolTip()
    window.basis_mode.setCurrentIndex(0);window.target.setText('0 1 7');window.apply_orientation()
    assert not window.run_button.isEnabled()  # Invalid target/zone geometry still rejected.


def test_fresh_reset_and_automatic_defaults(window):
    assert (nickel_geometry_settings().beam_cutoff,nickel_geometry_settings().potential_cutoff)==(2.5,2.)
    assert (window.settings().beam_cutoff,window.settings().potential_cutoff)==(2.5,2.)
    values,_=resolve_parameters(window.structure,window.settings(),NiForwardSettings(model='atomic'))
    assert (values['beam'],values['potential'])==(2.5,2.)
    window.set_values(dict(beam=2.1,potential=1.7))
    window._reset_project_inputs()
    assert (window.settings().beam_cutoff,window.settings().potential_cutoff)==(2.5,2.)

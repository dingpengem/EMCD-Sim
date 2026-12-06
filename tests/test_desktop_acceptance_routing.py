"""The shared source/frozen parser dispatches to each acceptance profile."""
from importlib import import_module
import sys
import pytest


@pytest.mark.parametrize('orientation', ['001', '017', '117', '111', '710'])
def test_desktop_orientation_dispatch(monkeypatch, tmp_path, orientation):
    from emcd_sim.acceptance import desktop_acceptance
    from emcd_sim.gui import app
    from emcd_sim.gui import runtime
    monkeypatch.setattr(runtime, 'configure_logging', lambda: None)
    calls = []
    monkeypatch.setattr(desktop_acceptance, 'run', lambda *args: calls.append(args) or 0)
    monkeypatch.setattr(sys, 'argv', ['EMCD-Sim', '--desktop-acceptance', str(tmp_path),
                                    '--desktop-orientation', orientation])
    assert app.main() == 0
    assert calls == [(tmp_path, orientation)]


@pytest.mark.parametrize('profile, flags, expected', [
    ('scientific', (), ()),
    ('cancellation', ('--cancellation-source', 'local.xmcd'), ('local.xmcd',)),
    ('parallel', ('--parallel-project', 'saved', '--parallel-workers', '2'), ('saved', 2)),
    ('unified_elastic', ('--unified-historical-project', 'saved'), ('saved',)),
])
def test_relocated_acceptance_routes(monkeypatch, tmp_path, profile, flags, expected):
    from pathlib import Path
    from emcd_sim.gui import app, runtime
    module = import_module(f'emcd_sim.acceptance.{profile}_acceptance')
    calls = []
    monkeypatch.setattr(runtime, 'configure_logging', lambda: None)
    monkeypatch.setattr(module, 'run', lambda *args: calls.append(args) or 0)
    switch = '--' + profile.replace('_','-') + '-acceptance'
    monkeypatch.setattr(sys, 'argv', ['EMCD-Sim', switch, str(tmp_path), *flags])
    assert app.main() == 0
    assert calls == [(tmp_path, *(Path(v) if isinstance(v,str) else v for v in expected))]

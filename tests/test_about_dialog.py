"""The real Help action must keep build details and dismissal usable."""
import json
from types import SimpleNamespace

from PySide6 import QtCore, QtTest, QtWidgets

from emcd_sim import provenance
from emcd_sim.gui.app import add_about_menu


def test_about_action_fits_parent_screen_and_keeps_ok_clickable(monkeypatch):
    available = QtCore.QRect(84, 72, 460, 230)

    class ConstrainedWindow(QtWidgets.QMainWindow):
        def screen(self):
            return SimpleNamespace(availableGeometry=lambda: available)

    info = {
        'display_version': 'v0.9.0-test',
        'commit': '0123456789abcdef0123456789abcdef01234567',
        'dirty': False,
        'runtime_source_sha256': {f'module_{i:03d}.py': 'f' * 64 for i in range(300)},
    }
    monkeypatch.setattr(provenance, 'build_info', lambda: info)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    window = ConstrainedWindow()
    window.show()
    action = add_about_menu(window)
    errors, accepted = [], []

    def inspect_and_click():
        dialog = app.activeModalWidget()
        try:
            assert isinstance(dialog, QtWidgets.QDialog)
            details = dialog.findChild(QtWidgets.QPlainTextEdit)
            assert details is not None, 'Build details must be in a scrollable text area'
            summary = dialog.findChild(QtWidgets.QLabel)
            assert summary.isVisible()
            assert info['display_version'] in summary.text()
            assert info['commit'] in summary.text()
            assert details.isReadOnly() and json.loads(details.toPlainText()) == info
            assert details.verticalScrollBar().maximum() > 0
            details.selectAll()
            assert details.textCursor().hasSelection()
            details.verticalScrollBar().setValue(details.verticalScrollBar().maximum())

            buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
            ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
            assert not details.isAncestorOf(ok) and ok.isVisible() and ok.isEnabled()
            assert available.contains(dialog.frameGeometry())
            assert available.contains(QtCore.QRect(ok.mapToGlobal(QtCore.QPoint()), ok.size()))
            dialog.accepted.connect(lambda: accepted.append(True))
            QtTest.QTest.mouseClick(ok, QtCore.Qt.MouseButton.LeftButton)
        except Exception as exc:
            errors.append(exc)
        finally:
            if dialog is not None and dialog.isVisible():
                dialog.reject()

    try:
        QtCore.QTimer.singleShot(0, inspect_and_click)
        action.trigger()
        if errors:
            raise errors[0]
        assert accepted == [True]
        assert app.activeModalWidget() is None
    finally:
        window.close()

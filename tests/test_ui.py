"""UI integration tests: navigation and review never initiate cleanup implicitly."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt5 import QtCore, QtWidgets
from orbita import app as ui


def snapshot(scope):
    return {
        "scan_kind": scope, "volume": "/" if scope == "system" else "/home",
        "scanned_at": "2026-12-10T23:00:00+00:00", "total": 1000000000,
        "used": 800000000, "free": 200000000, "percent":80,
        "growth_bytes":None, "warnings":[], "large_files":[],
        "categories":[{"id":"unknown", "title":"Ruta no medida", "path":"/no-measured",
                       "bytes":None,"partial":True,"description":"Tiempo agotado"}],
        "suggestions":[{"id":"apt_clean" if scope == "system" else "pip_cache",
                        "action":"apt_clean" if scope == "system" else "pip_cache",
                        "title":"Instaladores de prueba" if scope == "system" else "Caché de prueba",
                        "bytes":123456, "scope":scope, "risk":"low",
                        "description":"Solo un elemento de prueba.",
                        "command":"sudo apt-get clean" if scope == "system" else "Caché personal"}]
    }


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.qt.setStyle("Fusion")
        cls.qt.setStyleSheet(ui.STYLE)

    def setUp(self):
        ui.set_language("es")
        ui.install_qt_language(self.qt)
        self.temp = tempfile.TemporaryDirectory()
        self.state = mock.patch.object(ui, "STATE", Path(self.temp.name))
        self.history = mock.patch.object(ui.engine,"get_history",return_value=[snapshot("system"),snapshot("home")])
        self.state.start(); self.history.start()
        self.window=ui.Window(auto_scan=False)
        self.window.resize(1320,870)
        self.window.show()
        self.qt.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.qt.processEvents()
        self.history.stop();self.state.stop();self.temp.cleanup()

    def test_navigation_preserves_selection_and_scopes(self):
        self.window.toggle_selection("system:apt_clean",True)
        for page in ["home","files","activity","system","overview"]:
            self.window.navigate(page)
            self.qt.processEvents()
            self.assertEqual(self.window.page,page)
            self.assertTrue(self.window.nav_buttons[page].isChecked())
        self.assertEqual(self.window.selected,{"system:apt_clean"})
        self.assertTrue(self.window.clean_button.isEnabled())
        self.assertEqual(len(self.window.suggestions("home")),1)

    def test_cancelled_confirmation_does_not_start_worker(self):
        self.window.toggle_selection("system:apt_clean",True)
        with mock.patch.object(ui.ConfirmDialog,"exec_",return_value=QtWidgets.QDialog.Rejected), mock.patch.object(ui,"CleanWorker") as worker:
            self.window.clean_selected()
        worker.assert_not_called()
        self.assertIsNone(self.window.clean_worker)

    def test_unknown_size_never_becomes_zero_in_table(self):
        self.window.navigate("system")
        table=self.window.scroll.widget().findChild(QtWidgets.QTableWidget)
        self.assertIsNotNone(table)
        self.assertEqual(table.item(0,2).text(),"Sin medir")

    def test_info_and_window_controls_are_accessible(self):
        traffic=self.window.findChildren(ui.Traffic)
        self.assertEqual({x.accessibleName() for x in traffic},{"Cerrar","Minimizar","Maximizar"})
        self.window.navigate("overview")
        tools=self.window.scroll.widget().findChildren(QtWidgets.QToolButton)
        self.assertTrue(tools)
        self.assertTrue(all(x.accessibleName() for x in tools))

    def test_activity_round_trip_is_private(self):
        self.window.persist_activity({"at":1,"recovered":{"system":42},"errors":[],"transcript":["test"]})
        path=Path(self.temp.name)/"activity.json"
        self.assertEqual(path.stat().st_mode & 0o777,0o600)
        self.assertEqual(json.loads(path.read_text())[0]["recovered"]["system"],42)

    def test_no_scans_or_cleanup_when_opened_for_review(self):
        self.assertIsNone(self.window.scan_worker)
        self.assertIsNone(self.window.clean_worker)
        self.assertFalse(self.window.clean_button.isEnabled())
        self.assertEqual(self.window.selected,set())

    def test_live_language_switch_keeps_measurements_and_selection(self):
        original=json.loads(json.dumps(self.window.snapshots))
        self.window.toggle_selection("system:apt_clean",True)
        self.window.navigate("home")
        self.window.change_language("en")
        self.qt.processEvents()
        self.assertEqual(self.window.nav_buttons["overview"].text(),"Overview")
        self.assertEqual(self.window.nav_buttons["system"].text(),"System")
        self.assertEqual(self.window.snapshots,original)
        self.assertEqual(self.window.selected,{"system:apt_clean"})
        self.assertEqual(self.window.page,"home")
        self.assertIsNone(self.window.scan_worker)
        self.assertIsNone(self.window.clean_worker)
        self.window.change_language("es")
        self.qt.processEvents()
        self.assertEqual(self.window.nav_buttons["overview"].text(),"Resumen")

    def test_floating_navigation_replaces_sidebar(self):
        self.assertIsNone(self.window.findChild(QtWidgets.QFrame,"sidebar"))
        self.assertIsNotNone(self.window.findChild(QtWidgets.QFrame,"navIsland"))

    def test_cached_startup_does_not_schedule_disk_scan(self):
        with mock.patch.object(ui.C.QTimer,"singleShot") as scheduled:
            second=ui.Window(auto_scan=True)
        scheduled.assert_not_called()
        self.assertIsNone(second.scan_worker)
        second.close();second.deleteLater()

    def test_reduce_transparency_preserves_ui_state(self):
        self.window.toggle_selection("system:apt_clean",True)
        self.window.toggle_transparency(True)
        self.qt.processEvents()
        self.assertTrue(self.window.centralWidget().property("reduceTransparency"))
        self.assertEqual(self.window.selected,{"system:apt_clean"})
        self.assertIsNone(self.window.clean_worker)


if __name__=="__main__":
    unittest.main()

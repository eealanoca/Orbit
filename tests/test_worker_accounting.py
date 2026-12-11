"""CleanWorker accounting with synthetic volumes and a mocked root process.

No subprocess is launched and no cache, document, application or real Activity
file is touched. Signals still travel through the application's real worker.
"""
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt5 import QtWidgets
from orbita import app as ui


class WorkerAccountingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def run_worker(self, shared_filesystem=False, root_home_change=50,
                   scopes=("system", "home")):
        phase = ["before"]
        home = Path("/home/orbit-accounting-fixture")
        if shared_filesystem:
            root_increment = 10 if "system" in scopes else 0
            home_increment = 10 if "home" in scopes else 0
            values = {"before": {"system": 100, "home": 100},
                      "root": {"system": 100+root_increment, "home": 100+root_increment},
                      "home": {"system": 100+root_increment+home_increment,
                               "home": 100+root_increment+home_increment}}
        else:
            values = {"before": {"system": 10, "home": 100},
                      "root": {"system": 20, "home": 100 + root_home_change},
                      "home": {"system": 20, "home": 110 + root_home_change}}
        suggestions = [
            {"scope": "system", "action": "snap_old", "title": "Versiones anteriores de Snap"},
            {"scope": "home", "action": "pip_cache", "title": "Caché de pip"},
        ]
        suggestions = [row for row in suggestions if row["scope"] in scopes]
        root_record = {"event": "action_result", "action": "snap_old", "status": "success",
                       "recovered_bytes": 10, "available_before": values["before"]["system"],
                       "available_after": values["root"]["system"]}
        home_record = {"action": "pip_cache", "deleted_files": 1, "bytes": 10,
                       "recovered_bytes": 10, "errors": [], "dry_run": False}

        def usage(path):
            scope = "system" if str(path) == "/" else "home"
            return {"free": values[phase[0]][scope]}

        def wait():
            phase[0] = "root"
            return 0

        fake_process = types.SimpleNamespace(stdout=io.StringIO(json.dumps(root_record) + "\n"), wait=wait)

        def clean_home(action):
            self.assertEqual(action, "pip_cache")
            phase[0] = "home"
            return dict(home_record)

        original_stat = os.stat
        def stat(path, *args, **kwargs):
            if str(path) == "/":
                return types.SimpleNamespace(st_dev=1)
            if str(path) == str(home):
                return types.SimpleNamespace(st_dev=1 if shared_filesystem else 2)
            return original_stat(path, *args, **kwargs)

        captured = []
        worker = ui.CleanWorker(suggestions)
        worker.completed.connect(captured.append)
        with mock.patch.object(ui, "HOME", home), \
             mock.patch.object(ui, "usage", side_effect=usage), \
             mock.patch.object(ui.os, "stat", side_effect=stat), \
             mock.patch.object(ui.subprocess, "Popen", return_value=fake_process) as popen, \
             mock.patch.object(ui.engine, "clean_home_action", side_effect=clean_home) as home_cleaner:
            worker.run()
        self.assertEqual(len(captured), 1)
        if "system" in scopes:
            popen.assert_called_once()
            self.assertEqual(popen.call_args.args[0][0], "/usr/bin/systemd-run")
        else:
            popen.assert_not_called()
        if "home" in scopes:
            home_cleaner.assert_called_once_with("pip_cache")
        else:
            home_cleaner.assert_not_called()
        result = captured[0]
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["before"], values["before"])
        self.assertEqual(result["after"], values[phase[0]])
        expected_transcript = ([root_record] if "system" in scopes else []) + ([home_record] if "home" in scopes else [])
        self.assertEqual([json.loads(row) for row in result["transcript"]], expected_transcript)
        self.assertEqual(result["cleaned"], [row["action"] for row in suggestions])
        return result

    def test_root_step_home_release_is_included_on_a_separate_filesystem(self):
        result = self.run_worker()
        self.assertEqual(result["recovered"], {"system": 10, "home": 60})
        self.assertEqual(result["net_change"], {"system": 10, "home": 60})
        self.assertEqual(result["system_step_home_change"], 50)
        self.assertEqual([row["recovered_bytes"] for row in result["action_details"]], [10, 10])

    def test_same_filesystem_never_credits_root_release_twice(self):
        result = self.run_worker(shared_filesystem=True)
        self.assertEqual(result["recovered"], {"system": 10, "home": 10})
        self.assertEqual(sum(result["recovered"].values()), 20)
        self.assertEqual(result["net_change"], {"system": 20, "home": 20})

    def test_background_consumption_does_not_hide_home_cache_cleanup(self):
        result = self.run_worker(root_home_change=-20)
        self.assertEqual(result["recovered"], {"system": 10, "home": 10})
        self.assertEqual(result["net_change"], {"system": 10, "home": -10})

    def test_root_only_on_shared_filesystem_does_not_report_home_fallback_twice(self):
        result = self.run_worker(shared_filesystem=True, scopes=("system",))
        self.assertEqual(result["recovered"], {"system": 10, "home": 0})
        self.assertEqual(result["net_change"], {"system": 10, "home": 10})

    def test_home_only_on_shared_filesystem_does_not_report_system_fallback_twice(self):
        result = self.run_worker(shared_filesystem=True, scopes=("home",))
        self.assertEqual(result["recovered"], {"system": 0, "home": 10})
        self.assertEqual(result["net_change"], {"system": 10, "home": 10})


if __name__ == "__main__":
    unittest.main()

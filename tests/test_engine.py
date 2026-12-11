"""Safety tests operate on temporary fixtures only; never on real caches."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orbita import engine, privileged


SNAPS = """Name Version Rev Tracking Publisher Notes
brave 2.0 703 latest/stable brave -
brave 1.9 700 latest/stable brave disabled
core20 2026 2922 latest/stable canonical base
core20 2025 2866 latest/stable canonical base,disabled
disabled-app 1.0 1 latest/stable local disabled
local-app 2.0 x2 latest/stable local -
local-app 1.0 x1 latest/stable local disabled
"""


class CacheSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.cache = self.home / ".cache/pip"
        self.cache.mkdir(parents=True)
        self.documents = self.home / "Documents"
        self.documents.mkdir()
        (self.documents / "important.txt").write_text("preserve")

    def tearDown(self):
        self.temp.cleanup()

    def test_allowlist_rejects_arbitrary_action_and_path_injection(self):
        for action in ("documents", "../../Documents", "/", "pip_cache;rm -rf /", "snap_cache"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                engine.clean_home_action(action, self.home)
        self.assertEqual((self.documents / "important.txt").read_text(), "preserve")

    def test_uv_cache_is_rejected_and_symlinked_environment_keeps_working(self):
        archive = self.home / ".cache/uv/archive-v0/package"
        archive.mkdir(parents=True)
        module = archive / "module.py"
        module.write_text("value = 'installed package'\n")
        environment = self.home / ".venv/lib/module.py"
        environment.parent.mkdir(parents=True)
        environment.symlink_to(module)
        with self.assertRaises(ValueError):
            engine.clean_home_action("uv_cache", self.home)
        self.assertEqual(environment.read_text(), "value = 'installed package'\n")
        self.assertTrue(module.exists())

    def test_uv_cache_is_not_an_automatic_cleanup_suggestion(self):
        uv = self.home / ".cache/uv/archive-v0"
        uv.mkdir(parents=True)
        (uv / "package").write_bytes(b"x" * 8192)
        with mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": str(self.base / "state")}):
            result = engine.scan_home(self.home)
        self.assertNotIn("uv_cache", [row["action"] for row in result["suggestions"]])

    def test_active_installer_blocks_cache_cleanup_without_deleting_files(self):
        for action, relative in (("pip_cache", ".cache/pip"), ("npm_cache", ".npm/_cacache")):
            with self.subTest(action=action):
                cache = self.home / relative
                cache.mkdir(parents=True, exist_ok=True)
                file = cache / "in-use-download"
                file.write_text("preserve")
                with mock.patch.object(engine, "_active_cache_users", return_value=[{"pid": 123, "program": "installer"}]):
                    with self.assertRaises(ValueError):
                        engine.clean_home_action(action, self.home)
                self.assertTrue(file.exists())

    def test_package_manager_parser_does_not_match_arbitrary_text(self):
        cases = [
            ("pip_cache", ["/usr/bin/pip3", "install", "package"], "python3", True),
            ("pip_cache", ["/usr/bin/python3", "-I", "-m", "pip", "install", "package"], "python3", True),
            ("pip_cache", ["/usr/bin/python3", "/venv/bin/pip", "install", "package"], "python3", True),
            ("pip_cache", ["/usr/bin/python3", "-c", "import pip; print('pip')"], "python3", False),
            ("pip_cache", ["/usr/bin/python3", "/app/main.py", "pip"], "python3", False),
            ("npm_cache", ["/usr/bin/node", "/usr/share/nodejs/npm/bin/npm-cli.js", "install"], "node", True),
            ("npm_cache", ["npm install package"], "node", True),
            ("npm_cache", ["/usr/bin/node", "/app/main.js", "npm"], "node", False),
            ("npm_cache", ["/usr/bin/node", "-e", "require('npm')"], "node", False),
            ("npm_cache", ["/usr/bin/python3", "-c", "print('npm install')"], "python3", False),
        ]
        for action, argv, executable, expected in cases:
            with self.subTest(argv=argv):
                self.assertEqual(bool(engine._cache_process_role(action, argv, executable)), expected)

    def test_only_cache_contents_are_deleted_and_root_directory_remains(self):
        child = self.cache / "nested"
        child.mkdir()
        (child / "download.whl").write_bytes(b"x" * 8192)
        result = engine.clean_home_action("pip_cache", self.home)
        self.assertEqual(result["deleted_files"], 1)
        self.assertTrue(self.cache.is_dir())
        self.assertFalse(child.exists())
        self.assertTrue((self.documents / "important.txt").exists())

    def test_dry_run_changes_nothing(self):
        file = self.cache / "download"
        file.write_bytes(b"data" * 2048)
        result = engine.clean_home_action("pip_cache", self.home, dry_run=True)
        self.assertEqual(result["deleted_files"], 0)
        self.assertEqual(result["candidate_files"], 1)
        self.assertGreater(result["bytes"], 0)
        self.assertTrue(file.exists())

    def test_nested_symlink_is_never_followed(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "keep").write_text("not cache")
        (self.cache / "linked").symlink_to(outside, target_is_directory=True)
        result = engine.clean_home_action("pip_cache", self.home)
        self.assertTrue((outside / "keep").exists())
        self.assertTrue((self.cache / "linked").is_symlink())
        self.assertTrue(result["errors"])

    def test_cache_root_symlink_is_rejected(self):
        self.cache.rmdir()
        self.cache.symlink_to(self.documents, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            engine.clean_home_action("pip_cache", self.home)
        self.assertTrue((self.documents / "important.txt").exists())

    def test_symlink_ancestor_is_rejected(self):
        self.cache.rmdir()
        self.cache.parent.rmdir()
        outside = self.base / "outside"
        (outside / "pip").mkdir(parents=True)
        (outside / "pip/keep").write_text("preserve")
        (self.home / ".cache").symlink_to(outside, target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            engine.clean_home_action("pip_cache", self.home)
        self.assertTrue((outside / "pip/keep").exists())

    def test_foreign_home_is_rejected(self):
        (self.cache / "keep").write_text("preserve")
        with mock.patch.object(engine.os, "getuid", return_value=os.getuid() + 123):
            with self.assertRaises(ValueError):
                engine.clean_home_action("pip_cache", self.home)
        self.assertTrue((self.cache / "keep").exists())

    def test_foreign_file_is_preserved(self):
        file = self.cache / "foreign"
        file.write_text("preserve")
        original_stat = os.stat
        def foreign_stat(path, *args, **kwargs):
            value = original_stat(path, *args, **kwargs)
            if path == "foreign" and kwargs.get("dir_fd") is not None:
                return types.SimpleNamespace(st_uid=os.getuid() + 1, st_dev=value.st_dev,
                    st_mode=value.st_mode, st_nlink=value.st_nlink, st_blocks=value.st_blocks)
            return value
        with mock.patch.object(engine.os, "stat", side_effect=foreign_stat):
            result = engine.clean_home_action("pip_cache", self.home)
        self.assertTrue(file.exists())
        self.assertEqual(result["deleted_files"], 0)
        self.assertTrue(result["errors"])

    def test_nested_mount_is_preserved(self):
        mounted = self.cache / "mount"
        mounted.mkdir()
        (mounted / "keep").write_text("preserve")
        (self.cache / "ordinary").write_text("discard")
        with mock.patch.object(engine, "_mount_paths", return_value={str(mounted)}):
            result = engine.clean_home_action("pip_cache", self.home)
        self.assertEqual(result["deleted_files"], 1)
        self.assertTrue((mounted / "keep").exists())

    def test_cache_root_mount_is_rejected(self):
        with mock.patch.object(engine, "_mount_paths", return_value={str(self.cache)}):
            with self.assertRaises(ValueError):
                engine.clean_home_action("pip_cache", self.home)

    def test_hardlink_outside_cache_survives_without_false_reclaimed_bytes(self):
        outside = self.documents / "shared"
        outside.write_bytes(b"important" * 1000)
        os.link(outside, self.cache / "link")
        result = engine.clean_home_action("pip_cache", self.home)
        self.assertEqual(result["deleted_files"], 1)
        self.assertEqual(result["bytes"], 0)
        self.assertEqual(outside.read_bytes(), b"important" * 1000)

    def test_cancelled_cleanup_preserves_files(self):
        file = self.cache / "keep"
        file.write_text("preserve")
        cancel = threading.Event()
        cancel.set()
        result = engine.clean_home_action("pip_cache", self.home, cancel_event=cancel)
        self.assertEqual(result["deleted_files"], 0)
        self.assertTrue(result["cancelled"])
        self.assertTrue(file.exists())


class ScanAndHistoryTests(unittest.TestCase):
    def test_actionable_caches_survive_when_large_scan_uses_the_entire_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "home"
            (home / ".cache/pip").mkdir(parents=True)
            (home / ".cache/thumbnails").mkdir()
            (home / "anaconda3").mkdir()
            now = [0.0]
            order = []
            timeouts = []
            def active_users(action, **kwargs):
                order.append("process:" + action)
                return []
            def du(paths, warnings, cancel_event=None, timeout=40, **kwargs):
                result = engine._DuSizes()
                timeouts.append(timeout)
                if len(timeouts) == 1:
                    order.append("cache_du")
                    result[str(home / ".cache/pip")] = 20 * 1024 ** 2
                    result[str(home / ".cache/thumbnails")] = 2 * 1024 ** 2
                    now[0] = 1.0
                    return result
                order.append("large_du")
                now[0] = 81.0
                return result
            with mock.patch.object(engine.time, "monotonic", side_effect=lambda: now[0]), \
                 mock.patch.object(engine, "_active_cache_users", side_effect=active_users), \
                 mock.patch.object(engine, "_du_batch", side_effect=du), \
                 mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": str(Path(directory) / "state")}):
                result = engine.scan_home(home)
            actions = [item["action"] for item in result["suggestions"]]
            self.assertEqual(actions, ["pip_cache", "thumbnails_cache"])
            self.assertEqual(len(actions), len(set(actions)))
            self.assertEqual(order[-2:], ["cache_du", "large_du"])
            self.assertLessEqual(timeouts[0], 6)
            self.assertEqual(timeouts[1], 79)  # The first stage's elapsed second is deducted.
            self.assertTrue(any("80 segundos" in warning for warning in result["warnings"]))

    def test_scan_omits_busy_package_cache_but_keeps_thumbnail_suggestion(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / "home"
            for relative in (".cache/pip", ".cache/thumbnails"):
                path = home / relative
                path.mkdir(parents=True)
                (path / "file").write_bytes(b"x" * 8192)
            def active_users(action, **kwargs):
                return [{"pid": 123, "program": "pip"}] if action == "pip_cache" else []
            with mock.patch.object(engine, "_active_cache_users", side_effect=active_users), \
                 mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": str(Path(directory) / "state")}):
                result = engine.scan_home(home)
            self.assertNotIn("pip_cache", [item["action"] for item in result["suggestions"]])
            self.assertIn("thumbnails_cache", [item["action"] for item in result["suggestions"]])
            self.assertTrue(any("instalador activo" in warning for warning in result["warnings"]))

    def test_home_scan_includes_unlisted_folders_and_loose_files_without_parent_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            for relative in (".config/editor", ".local/bin", ".local/share/app", ".var/app/program", ".var/other"):
                path = home / relative
                path.mkdir(parents=True)
                (path / "keep").write_bytes(b"x" * 8192)
            loose = home / ".hidden-file"
            loose.write_bytes(b"y" * 8192)
            os.link(loose, home / "same-file")
            (home / "alias").symlink_to(home / ".config", target_is_directory=True)
            with mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": str(root / "state")}):
                result = engine.scan_home(home)
            categories = {row["id"]: row for row in result["categories"] if not row.get("nested")}
            self.assertGreater(categories["other:.config"]["bytes"], 0)
            self.assertGreater(categories["other:.local/bin"]["bytes"], 0)
            self.assertGreater(categories["other:.var/other"]["bytes"], 0)
            self.assertGreater(categories["local_share"]["bytes"], 0)
            self.assertGreater(categories["flatpak"]["bytes"], 0)
            paths = {row["path"] for row in categories.values()}
            self.assertNotIn(str(home / ".local"), paths)
            self.assertNotIn(str(home / ".var"), paths)
            self.assertNotIn(str(home / "alias"), paths)
            self.assertEqual(categories["home_files"]["bytes"], loose.stat().st_blocks * 512)
            self.assertTrue(loose.exists())
            self.assertTrue((home / ".config/editor/keep").exists())

    def test_home_scan_has_measured_nested_details_without_cleaning_profiles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            for relative in (".cache/spotify", ".cache/pip", ".local/share/Trash/files", "Documents/project"):
                path = home / relative
                path.mkdir(parents=True)
                (path / "keep").write_bytes(b"x" * 8192)
            messages = []
            with mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": str(root / "state")}):
                result = engine.scan_home(home, progress=messages.append)
            self.assertTrue(messages)
            json.dumps(result)
            details = {row["path"]: row for row in result["categories"] if row.get("nested")}
            self.assertGreater(details[str(home / ".cache/spotify")]["bytes"], 0)
            self.assertGreater(details[str(home / ".local/share/Trash")]["bytes"], 0)
            self.assertEqual([row["action"] for row in result["suggestions"]], ["pip_cache"])
            self.assertTrue((home / ".cache/spotify/keep").exists())
            self.assertTrue((home / ".local/share/Trash/files/keep").exists())

    def test_cancelled_home_scan_uses_none_for_unmeasured_categories(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".cache").mkdir()
            cancelled = threading.Event(); cancelled.set()
            with mock.patch.object(engine, "_run_readonly") as command:
                result = engine.scan_home(home, cancel_event=cancelled)
            command.assert_not_called()
            self.assertTrue(result["cancelled"])
            self.assertTrue(result["categories"])
            self.assertIsNone(result["categories"][0]["bytes"])
            self.assertTrue(result["categories"][0]["partial"])

    def test_user_available_blocks_and_reserve_are_consistent(self):
        fs = types.SimpleNamespace(f_blocks=100, f_bfree=20, f_bavail=10, f_frsize=4096, f_bsize=4096)
        with mock.patch.object(engine.os, "statvfs", return_value=fs), \
             mock.patch.object(engine, "_mount_point", return_value="/"):
            snapshot = engine.disk_usage("/")
        self.assertEqual(snapshot["free"], 40960)
        self.assertEqual(snapshot["used"] + snapshot["free"], snapshot["total"])
        self.assertEqual(snapshot["actual_used"] + snapshot["reserved_bytes"], snapshot["used"])

    def test_du_counts_hardlinks_once_across_categories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "a", root / "b"
            a.mkdir(); b.mkdir()
            file = a / "large"
            file.write_bytes(b"x" * 32768)
            os.link(file, b / "same")
            sizes = engine._du_batch([a, b], [], timeout=5)
            expected = file.stat().st_blocks * 512 + (a.stat().st_blocks + b.stat().st_blocks) * 512
            self.assertEqual(sum(sizes.values()), expected)

    def test_du_does_not_traverse_symlink_ancestors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "actual/child").mkdir(parents=True)
            (root / "alias").symlink_to(root / "actual", target_is_directory=True)
            warnings = []
            with mock.patch.object(engine, "_run_readonly") as command:
                sizes = engine._du_batch([root / "alias/child"], warnings)
            command.assert_not_called()
            self.assertFalse(sizes)
            self.assertTrue(warnings)

    def test_readonly_command_timeout_and_cancel_are_bounded(self):
        result = engine._run_readonly(["/usr/bin/python3", "-c", "import time;time.sleep(5)"], timeout=0.05)
        self.assertTrue(result[3])
        cancel = threading.Event(); cancel.set()
        with mock.patch.object(engine.subprocess, "Popen") as popen:
            result = engine._run_readonly(["/usr/bin/du", "/"], cancel_event=cancel)
        popen.assert_not_called()
        self.assertTrue(result[4])

    def test_history_no_invented_growth_and_then_real_difference(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": directory}):
            base = {"volume": "/", "total": 1000, "used": 100, "free": 900, "scan_kind": "system",
                    "root_path": "/", "scanned_at": "2026-12-10T00:00:00Z", "warnings": [],
                    "categories": [{"id": "var", "bytes": 40, "partial": False}]}
            first = engine._finish(base, None)
            self.assertIsNone(first["growth_bytes"])
            next_scan = dict(base, used=150, free=850, scanned_at="2026-12-10T01:00:00Z",
                             categories=[{"id": "var", "bytes": 70, "partial": False}], warnings=[])
            second = engine._finish(next_scan, None)
            self.assertEqual(second["growth_bytes"], 50)
            self.assertEqual(second["categories"][0]["growth_bytes"], 30)
            self.assertEqual(len(engine.get_history()), 2)

    def test_history_symlink_cannot_overwrite_another_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            (root / "important").write_text("preserve")
            (root / "state/history.json").symlink_to(root / "important")
            with self.assertRaises(OSError):
                engine.save_history({"used": 1}, root / "state")
            self.assertEqual((root / "important").read_text(), "preserve")

    def test_missing_measurement_remains_unknown_and_does_not_invent_growth(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {"ORBITA_STATE_DIR": directory}):
            engine.save_history({"scan_kind": "system", "root_path": "/", "total": 100,
                                 "used": 50, "categories": [{"id": "usr", "bytes": 20}]})
            result = engine._finish({"scan_kind": "system", "root_path": "/", "total": 100,
                "used": 50, "warnings": [], "categories": [{"id": "usr", "bytes": None, "partial": True}]}, None)
            self.assertIsNone(result["categories"][0]["growth_bytes"])


class SnapAndHelperTests(unittest.TestCase):
    def test_snap_idle_ignores_blank_rows_but_still_rejects_doing(self):
        for status in ("Done", "Doing"):
            output = "ID Status Spawn Ready Summary\n1 " + status + " yesterday yesterday Refresh\n\n  \n"
            with self.subTest(status=status), \
                 mock.patch.object(privileged, "_run", return_value=subprocess.CompletedProcess([], 0, output)):
                if status == "Done":
                    privileged._snap_idle(mock.Mock())
                else:
                    with self.assertRaises(privileged.CleanupError):
                        privileged._snap_idle(mock.Mock())

    def test_snap_parser_requires_another_active_revision(self):
        candidates = engine._parse_snap_list(SNAPS)
        self.assertEqual([(r["name"], r["revision"], r["active_revision"]) for r in candidates],
                         [("brave", "700", "703"), ("core20", "2866", "2922"), ("local-app", "x1", "x2")])
        active, privileged_candidates = privileged.parse_snap_list(SNAPS)
        self.assertEqual(candidates, privileged_candidates)
        self.assertNotIn("disabled-app", active)

    def test_ambiguous_active_revisions_fail_closed(self):
        ambiguous = SNAPS + "brave 2.1 704 latest/stable brave -\n"
        self.assertFalse(any(r["name"] == "brave" for r in engine._parse_snap_list(ambiguous)))
        with self.assertRaises(privileged.CleanupError):
            privileged.parse_snap_list(ambiguous)

    def test_privileged_parser_rejects_injection_and_incomplete_tables(self):
        for text in ("garbage", "Name Version Rev Tracking Publisher Notes\nbrave nope", SNAPS.replace("brave 1.9 700", "../brave 1.9 700")):
            with self.subTest(text=text), self.assertRaises(privileged.CleanupError):
                privileged.parse_snap_list(text)

    def test_privileged_allowlist_rejects_arbitrary_commands(self):
        with mock.patch.object(privileged, "_run") as run:
            with self.assertRaises(privileged.CleanupError):
                privileged.perform_action("rm -rf /", mock.Mock())
        run.assert_not_called()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            privileged.main(["--action", "uninstall"])

    def test_remove_revalidates_revision_and_never_forces_or_purges(self):
        active = {"brave": "703"}
        candidate = {"name": "brave", "revision": "700", "active_revision": "703"}
        states = [(active, [candidate]), (active, [candidate]), (active, [])]
        with mock.patch.object(privileged, "_snap_idle"), \
             mock.patch.object(privileged, "_snap_state", side_effect=states), \
             mock.patch.object(privileged, "_run") as run:
            result = privileged._remove_old_snaps(mock.Mock())
        self.assertEqual(result["removed_revisions"], 1)
        self.assertEqual(run.call_args.args[0], ["/usr/bin/snap", "remove", "brave", "--revision=700"])

    def test_changed_active_revision_prevents_removal(self):
        candidate = {"name": "brave", "revision": "700", "active_revision": "703"}
        with mock.patch.object(privileged, "_snap_idle"), \
             mock.patch.object(privileged, "_snap_state", side_effect=[({"brave": "703"}, [candidate]), ({"brave": "704"}, [candidate])]), \
             mock.patch.object(privileged, "_run") as run:
            with self.assertRaises(privileged.CleanupError):
                privileged._remove_old_snaps(mock.Mock())
        run.assert_not_called()

    def test_snap_cache_restores_services_when_cleanup_fails(self):
        calls = []
        queries = {}
        def run(args, *_args, **_kwargs):
            calls.append(args)
            output = ""
            if args[1] == "show":
                unit = args[2]
                queries[unit] = queries.get(unit, 0) + 1
                output = "active\n" if queries[unit] == 1 else "inactive\n"
            return subprocess.CompletedProcess(args, 0, output)
        with mock.patch.object(privileged, "_snap_idle"), \
             mock.patch.object(privileged, "_snap_state", return_value=({"brave": "703"}, [])), \
             mock.patch.object(privileged, "_run", side_effect=run), \
             mock.patch.object(privileged, "_trusted_cache_fd", side_effect=privileged.CleanupError("test failure")):
            with self.assertRaises(privileged.CleanupError):
                privileged._clear_snap_cache(mock.Mock())
        self.assertIn(["/usr/bin/systemctl", "start", "snapd.socket"], calls)
        self.assertIn(["/usr/bin/systemctl", "start", "snapd.service"], calls)

    def test_log_file_cannot_overwrite_or_follow_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            outputs = root / "outputs"
            outputs.mkdir(mode=0o700)
            file = outputs / "existing.jsonl"
            file.write_text("preserve")
            with self.assertRaises(FileExistsError):
                privileged._new_log_file(str(file))
            self.assertEqual(file.read_text(), "preserve")
            alias = root / "alias"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                privileged._new_log_file(str(alias / "outputs/new.jsonl"))
            with self.assertRaises(privileged.CleanupError):
                privileged._new_log_file(str(root / "arbitrary.jsonl"))


if __name__ == "__main__":
    unittest.main()

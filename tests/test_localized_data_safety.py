"""Independent invariants at the boundary between display and disk operations.

These tests use synthetic snapshots and temporary history only. They never scan
or clean the user's files, start privileged helpers, or change installed state.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orbita import engine, i18n


def sample_snapshot():
    """Labels deliberately collide with filenames and raw execution metadata."""
    target = "/home/example/Descargas/Resumen {literal}/Cachés"
    child = {"id": "cache:" + target, "parent_id": "cache", "nested": True,
             "title": "Otros · Descargas", "description": "Documentos y proyectos personales.",
             "path": target, "bytes": None, "growth_bytes": None, "partial": True}
    return {
        "scan_kind": "home", "volume": "/home", "root_path": "/home/example",
        "total": 1000000, "used": 700000, "free": 300000, "percent": 70.0,
        "actual_used": 680000, "reserved_bytes": 20000, "growth_bytes": -4000,
        "scanned_at": "2026-12-10T23:00:00+00:00", "cancelled": False,
        "previous_scanned_at": "2026-12-10T22:00:00+00:00",
        "categories": [
            {"id": "cache", "title": "Cachés", "description": "Datos regenerables; algunas aplicaciones los usan mientras están abiertas.",
             "path": "/home/example/.cache", "bytes": 250000, "growth_bytes": -4000,
             "partial": False, "details": [deepcopy(child)]}, child],
        "suggestions": [{"id": "pip_cache", "action": "pip_cache", "scope": "home",
            "title": "Caché de pip", "description": "Elimina solo el contenido de esta caché.",
            "risk": "low", "bytes": 25000, "key": "home:pip_cache",
            "command": "Orbit: limpiar contenido de /home/example/.cache/pip",
            "commands": ["Resumen", ["/usr/bin/python3", "-I", "/home/example/Descargas/privileged.py", "--action", "apt_clean"]],
            "argv": ["/usr/bin/snap", "remove", "Resumen", "--revision=700"]}],
        "large_files": [{"path": target + "/Sin medir.bin", "bytes": 9999,
                         "allocated_bytes": 8192, "mtime": 1796940000.5, "name": "Documentos"}],
        "disabled_snaps": [{"name": "Resumen", "revision": "700", "active_revision": "703", "bytes": 40000}],
        "warnings": ["Se omitió el enlace simbólico: " + target],
        "transcript": [{"event": "output", "message": "Resumen", "command": ["sudo", "apt-get", "clean"]}],
        "history": [{"title": "Resumen", "message": "Sin medir", "action": "pip_cache"}],
        "scan_history": [{"categories": [{"title": "Cachés", "path": target}], "used": 123}],
        "package_inventory_sha256": "c63dcb5a" * 8,
    }


def execution_projection(value):
    """Drop only documented display fields, retaining everything executable."""
    if isinstance(value, dict):
        return {key: execution_projection(item) for key, item in value.items()
                if key not in {"title", "description", "warnings", "messages", "message"}}
    if isinstance(value, list):
        return [execution_projection(item) for item in value]
    return value


class LocalizedSnapshotSafetyTests(unittest.TestCase):
    def setUp(self):
        self.language = i18n.get_language()

    def tearDown(self):
        i18n.set_language(self.language)

    def test_language_switch_changes_labels_without_changing_execution_or_measurements(self):
        source = sample_snapshot()
        baseline = deepcopy(source)
        for language in ("en", "es", "en", "es"):
            with self.subTest(language=language):
                i18n.set_language(language)
                rendered = i18n.localize_data(source)
                self.assertEqual(source, baseline)
                self.assertEqual(execution_projection(rendered), execution_projection(baseline))
                self.assertEqual(rendered["suggestions"][0]["command"], baseline["suggestions"][0]["command"])
                self.assertEqual(rendered["suggestions"][0]["commands"], baseline["suggestions"][0]["commands"])
                self.assertEqual(rendered["suggestions"][0]["argv"], baseline["suggestions"][0]["argv"])
                self.assertIsNone(rendered["categories"][1]["bytes"])
                if language == "en":
                    self.assertEqual(rendered["categories"][0]["title"], "Caches")
                    self.assertEqual(rendered["suggestions"][0]["title"], "pip cache")
                else:
                    self.assertEqual(rendered, baseline)

    def test_rendered_data_cannot_mutate_original_targets_or_nested_details(self):
        source = sample_snapshot()
        baseline = deepcopy(source)
        i18n.set_language("en")
        rendered = i18n.localize_data(source)
        rendered["categories"][0]["details"][0]["path"] = "/different"
        rendered["suggestions"][0]["argv"][2] = "different-snap"
        rendered["history"][0]["action"] = "different-action"
        rendered["disabled_snaps"][0]["revision"] = "999"
        rendered["large_files"].clear()
        self.assertEqual(source, baseline)

    def test_raw_transcripts_history_and_inventory_subtrees_are_opaque(self):
        source = sample_snapshot()
        raw_inventory = {"title": "Resumen", "message": "Sin medir", "description": "Documentos y proyectos personales.",
                         "records": [{"name": "Cachés", "revision": "700", "active_revision": "703"}]}
        inventory_keys = ("inventory", "inventories", "package_inventory", "snap_inventory",
                          "installed_packages", "active_snaps", "disabled_snaps")
        for key in inventory_keys:
            source[key] = deepcopy(raw_inventory)
        i18n.set_language("en")
        rendered = i18n.localize_data(source)
        for key in (*inventory_keys, "transcript", "history", "scan_history"):
            with self.subTest(key=key):
                self.assertEqual(rendered[key], source[key])

    def test_warning_localization_preserves_literal_path_and_does_not_translate_filenames(self):
        source = sample_snapshot()
        literal_path = source["categories"][1]["path"]
        i18n.set_language("en")
        rendered = i18n.localize_data(source)
        self.assertEqual(rendered["warnings"], ["Skipped symbolic link: " + literal_path])
        self.assertEqual(rendered["categories"][1]["path"], literal_path)
        self.assertEqual(rendered["large_files"][0]["name"], "Documentos")
        self.assertEqual(rendered["categories"][1]["title"], "Other · Descargas")

    def test_command_stdout_and_transcript_records_stay_byte_equivalent(self):
        records = [
            {"event": "command", "message": "Resumen", "title": "Caché de pip",
             "command": ["/usr/bin/printf", "Sin medir"]},
            {"event": "output", "message": "Sin medir", "returncode": 0,
             "command": ["/usr/bin/snap", "list", "--all"]},
            {"event": "transcript", "message": "Análisis del sistema completado.",
             "title": "Documentos", "time": "2026-12-10T23:00:00Z"},
        ]
        encoded = json.dumps(records, ensure_ascii=False, sort_keys=True)
        i18n.set_language("en")
        self.assertEqual(json.dumps(i18n.localize_data(records), ensure_ascii=False, sort_keys=True), encoded)

    def test_translating_loaded_history_never_writes_or_changes_persisted_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)
            snapshot = sample_snapshot()
            engine.save_history(snapshot, state_dir=state)
            before = (state / "history.json").read_bytes()
            before_stat = (state / "history.json").stat()
            loaded = engine.get_history(state_dir=state)
            with mock.patch.object(engine, "save_history", side_effect=AssertionError("Rendering must not persist")):
                for language in ("en", "es", "en"):
                    i18n.set_language(language)
                    rendered = i18n.localize_data(loaded)
                    self.assertEqual(execution_projection(rendered), execution_projection(loaded))
            self.assertEqual((state / "history.json").read_bytes(), before)
            self.assertEqual((state / "history.json").stat().st_mtime_ns, before_stat.st_mtime_ns)
            self.assertEqual(engine.get_history(state_dir=state), [snapshot])
            self.assertEqual(json.loads(before), [snapshot])

    def test_language_preference_does_not_change_worker_locale_or_machine_environment(self):
        with mock.patch.dict(os.environ, {"LC_ALL": "C", "LANGUAGE": "es_BO:es", "ORBITA_LANGUAGE": "auto"}):
            before = dict(os.environ)
            for language in ("en", "es", "auto"):
                i18n.set_language(language)
                i18n.localize_data(sample_snapshot())
                self.assertEqual(dict(os.environ), before)
                self.assertEqual(os.environ["LC_ALL"], "C")


if __name__ == "__main__":
    unittest.main()

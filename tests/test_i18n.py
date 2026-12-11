"""Presentation localization never changes cleanup targets or stored results."""
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orbita import i18n


class LanguageDetectionTests(unittest.TestCase):
    def test_explicit_preference_wins(self):
        self.assertEqual(i18n.detect_language({"ORBITA_LANGUAGE": "es", "LANGUAGE": "en_US:en"}), "es")
        self.assertEqual(i18n.detect_language({"ORBITA_LANGUAGE": "en", "LANG": "es_BO.UTF-8"}), "en")

    def test_desktop_language_wins_over_tool_locale(self):
        env = {"ORBITA_LANGUAGE": "auto", "LANGUAGE": "en_US:en", "LC_ALL": "C.UTF8", "LANG": "es_BO.UTF-8"}
        self.assertEqual(i18n.detect_language(env), "en")
        self.assertEqual(i18n.detect_language({**env, "LANGUAGE": "es_BO:es", "LC_ALL": "en_US.UTF-8"}), "es")

    def test_supported_language_in_priority_list(self):
        self.assertEqual(i18n.detect_language({"LANGUAGE": "fr_FR:es_ES:en"}), "es")
        self.assertEqual(i18n.detect_language({"LANGUAGE": "C:POSIX:en-GB"}), "en")

    def test_locale_fallback_order(self):
        self.assertEqual(i18n.detect_language({"LC_ALL": "es_ES.UTF-8", "LC_MESSAGES": "en_GB", "LANG": "en_US"}), "es")
        self.assertEqual(i18n.detect_language({"LC_ALL": "C.UTF-8", "LC_MESSAGES": "es_MX.UTF-8", "LANG": "en_US"}), "es")
        self.assertEqual(i18n.detect_language({"LC_ALL": "POSIX", "LANG": "es_BO.UTF-8"}), "es")

    def test_default_is_english_and_c_is_not_a_ui_language(self):
        for env in ({}, {"LC_ALL": "C.UTF8"}, {"LANGUAGE": "C:POSIX", "LANG": "C"}, {"LANG": "fr_FR.UTF-8"}):
            with self.subTest(env=env):
                self.assertEqual(i18n.detect_language(env), "en")

    def test_import_does_not_load_qt(self):
        code = "import sys; import orbita.i18n; assert not any(k.startswith('PyQt') for k in sys.modules)"
        result = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.previous = i18n.get_language()
        i18n.set_language("en")

    def tearDown(self):
        i18n.set_language(self.previous)

    def test_switch_and_auto_do_not_modify_environment(self):
        with mock.patch.dict(os.environ, {"LANGUAGE": "es_BO:es", "ORBITA_LANGUAGE": "auto"}, clear=True):
            before = dict(os.environ)
            self.assertEqual(i18n.set_language("auto"), "es")
            self.assertEqual(dict(os.environ), before)
            self.assertEqual(i18n.get_language(), "es")
        with self.assertRaises(ValueError):
            i18n.set_language("fr")

    def test_spanish_preserves_exact_text(self):
        i18n.set_language("es")
        for text in ("Resumen", "Otros · Documentos", "Hay 2 revisiones deshabilitadas con otra revisión activa. Se pierde la vuelta a esas versiones."):
            self.assertEqual(i18n.tr(text), text)

    def test_core_ui_and_descriptions(self):
        self.assertEqual(i18n.tr("Resumen"), "Overview")
        self.assertEqual(i18n.tr("Caché de pip"), "pip cache")
        self.assertEqual(i18n.tr("Borra archivos de instalación ya descargados. Los programas instalados se conservan."), "Deletes downloaded installation files. Installed programs are kept.")
        self.assertEqual(i18n.tr("Tus aplicaciones tienen peso"), "Applications take up space")

    def test_known_dynamic_titles_and_counts(self):
        cases = {
            "Otros · Documentos personales": "Other · Documentos personales",
            "Limpiar 3 elementos": "Clean 3 items",
            "4 seleccionados · hasta 1.5 GB": "4 selected · up to 1.5 GB",
            "2 detectadas": "2 found",
            "102 MB disponibles": "102 MB available",
            "Limpieza terminada · 1.2 GB recuperados": "Cleanup finished · 1.2 GB recovered",
            "Limpiando Caché de pip…": "Cleaning pip cache…",
            "Ver detalles de Versiones anteriores de Snap": "View details of Previous Snap versions",
            "TU EQUIPO  /  CARPETA PERSONAL": "YOUR COMPUTER  /  HOME FOLDER",
            "Procesados 500 archivos de caché…": "Processed 500 cache files…",
            "Algunas rutas no se pudieron medir por permisos o tiempo. Consulta los detalles del volumen: Sistema, Personal.": "Some paths could not be measured due to permissions or time limits. Check the volume details: System, Personal.",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(i18n.tr(source), expected)

    def test_dynamic_description(self):
        source = "Hay 2 revisiones deshabilitadas con otra revisión activa. Se pierde la vuelta a esas versiones."
        self.assertEqual(i18n.tr(source), "There are 2 disabled revisions with another active revision. You will no longer be able to revert to those versions.")

    def test_dynamic_paths_and_error_payloads_are_preserved(self):
        path = "/home/example/Documentos/Resumen {literal}"
        self.assertEqual(i18n.tr("Se omitió el enlace simbólico: " + path), "Skipped symbolic link: " + path)
        self.assertEqual(i18n.tr(f"No se completó la medición de {path}."), f"Measurement of {path} was not completed.")
        self.assertEqual(i18n.tr(f"No se pudo examinar {path}: permiso denegado"), f"Could not inspect {path}: permiso denegado")
        self.assertEqual(i18n.tr("No se pudo consultar Snap: límite de tiempo"), "Could not query Snap: time limit")
        self.assertEqual(i18n.tr("Falló /usr/bin/snap (código 1)."), "/usr/bin/snap failed (exit code 1).")

    def test_unknown_text_paths_and_commands_are_unchanged(self):
        for text in ("/home/example/Documentos", "sudo apt-get clean", "snap list --all; sudo snap remove NOMBRE --revision=REVISION", "some unknown text", "example_project"):
            self.assertEqual(i18n.tr(text), text)

    def test_localize_data_is_an_immutable_presentation_copy(self):
        data = {
            "categories": [{"id": "Resumen", "title": "Documentos", "description": "Documentos y proyectos personales.", "path": "/home/example/Documentos", "bytes": 1234, "growth_bytes": -42}],
            "suggestions": [{"action": "Resumen", "title": "Caché de pip", "command": "Limpiar 3 elementos"}],
            "warnings": ["Se omitió el enlace simbólico: /home/example/Documentos"],
            "messages": ["Análisis del sistema completado."],
            "message": "Limpieza completada; inventarios comprobados.",
            "transcript": [{"title": "Resumen", "message": "Caché de pip"}],
            "actions": [{"title": "Resumen"}],
            "history": [{"title": "Resumen", "id": "Registro de limpieza"}],
            "scanned_at": "2026-12-10T12:00:00Z", "status": "success", "partial": False,
        }
        before = deepcopy(data)
        localized = i18n.localize_data(data)
        self.assertEqual(data, before)
        self.assertIsNot(localized, data)
        self.assertIsNot(localized["categories"], data["categories"])
        self.assertEqual(localized["categories"][0]["title"], "Documents")
        self.assertEqual(localized["categories"][0]["description"], "Personal documents and projects.")
        self.assertEqual(localized["warnings"], ["Skipped symbolic link: /home/example/Documentos"])
        self.assertEqual(localized["messages"], ["System scan completed."])
        self.assertEqual(localized["message"], "Cleanup completed; inventories verified.")
        for key in ("transcript", "actions", "history", "scanned_at", "status", "partial"):
            self.assertEqual(localized[key], before[key])
        for key in ("id", "path", "bytes", "growth_bytes"):
            self.assertEqual(localized["categories"][0][key], before["categories"][0][key])
        for key in ("action", "command"):
            self.assertEqual(localized["suggestions"][0][key], before["suggestions"][0][key])

    def test_lists_keep_field_context_and_skip_command_subtrees(self):
        data = [{"title": "Resumen", "messages": [{"message": "Análisis del sistema completado.", "command": {"title": "Resumen"}}]}]
        localized = i18n.localize_data(data)
        self.assertEqual(localized[0]["title"], "Overview")
        self.assertEqual(localized[0]["messages"][0]["message"], "System scan completed.")
        self.assertEqual(localized[0]["messages"][0]["command"], {"title": "Resumen"})
        self.assertEqual(i18n.localize_data(["Resumen", "/home/example/Documentos"]), ["Resumen", "/home/example/Documentos"])

    def test_spanish_data_copy_is_equal_but_independent(self):
        i18n.set_language("es")
        data = {"title": "Resumen", "warnings": ["Sin medir"]}
        result = i18n.localize_data(data)
        self.assertEqual(result, data)
        self.assertIsNot(result["warnings"], data["warnings"])

    def test_inventory_and_raw_output_records_are_opaque(self):
        data = {
            "title": "Resumen",
            "inventory": {"title": "Resumen", "message": "Sin medir"},
            "disabled_snaps": [{"name": "Documentos", "title": "Resumen", "revision": 123}],
            "messages": [{"event": "output", "message": "Resumen", "command": ["echo", "Resumen"]}],
        }
        localized = i18n.localize_data(data)
        self.assertEqual(localized["title"], "Overview")
        for key in ("inventory", "disabled_snaps", "messages"):
            self.assertEqual(localized[key], data[key])

    def test_qt_standard_buttons_are_lazy_and_follow_language(self):
        class FakeTranslator:
            def __init__(self, parent):
                self.parent = parent
        core = types.ModuleType("PyQt5.QtCore")
        core.QTranslator = FakeTranslator
        with mock.patch.dict(sys.modules, {"PyQt5.QtCore": core}):
            translator = i18n.qt_translator()
        self.assertFalse(translator.isEmpty())
        self.assertEqual(translator.translate("QPlatformTheme", "&Cancel"), "&Cancel")
        i18n.set_language("es")
        self.assertEqual(translator.translate("QPlatformTheme", "&Cancel"), "&Cancelar")
        self.assertEqual(translator.translate("QPlatformTheme", "Yes"), "Sí")
        self.assertEqual(translator.translate("UnknownContext", "Cancel"), "")


if __name__ == "__main__":
    unittest.main()

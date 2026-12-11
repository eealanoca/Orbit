"""Installer boundaries and real Desktop Entry argument parsing."""
import json
from pathlib import Path
import shlex
import tempfile
import time
import unittest
from unittest import mock

import install


class InstallerTests(unittest.TestCase):
    def test_ambiguous_or_multiline_launcher_paths_are_rejected(self):
        for value in ("/tmp/bad\npath", "/tmp/bad\rpath", "/tmp/bad\0path", "/tmp/a=b", "/tmp/a%b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                install.quote_exec_arg(value)

    def test_symlinked_ownership_marker_cannot_authorize_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            bundle=root/'Orbit';bundle.mkdir()
            marker=root/'marker.json'
            marker.write_text(json.dumps({'app_id':install.APP_ID}))
            (bundle/'INSTALLATION.json').symlink_to(marker)
            self.assertFalse(install.owned_install(bundle,{install.APP_ID}))

    def test_install_copies_only_app_assets_and_preserves_local_history(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            state=home/'.local/state/orbita';state.mkdir(parents=True)
            history=state/'history.json';history.write_text('["private local fixture"]')
            with mock.patch.object(install.Path,'home',return_value=home), \
                 mock.patch.object(install.os,'geteuid',return_value=1000), \
                 mock.patch.object(install.subprocess,'run'):
                self.assertEqual(install.main(),0)
            target=home/'Applications/Orbit'
            self.assertEqual({p.name for p in (target/'assets').iterdir()},set(install.ICON_FILES))
            self.assertFalse((target/'live-state').exists())
            self.assertFalse((target/'assets/machine-profile.json').exists())
            self.assertEqual(history.read_text(),'["private local fixture"]')
            desktop=(home/'.local/share/applications'/f'{install.APP_ID}.desktop').read_text()
            self.assertIn('Icon='+str(target/'assets/orbita-256.png'),desktop)

    def test_desktop_launcher_preserves_spaces_and_literal_special_characters(self):
        try:
            from gi.repository import Gio
        except ImportError:
            self.skipTest('Optional PyGObject is unavailable')
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for number,part in enumerate(('My Orbit','dollar$test','back`test','quote"test','slash\\test')):
                with self.subTest(part=part):
                    folder=root/part;folder.mkdir()
                    executable=folder/'Orbit';output=root/f'arguments-{number}'
                    executable.write_text('#!/bin/sh\nprintf \'%s\\n\' "$@" > '+shlex.quote(str(output))+'\n')
                    executable.chmod(0o755)
                    desktop=root/f'launcher-{number}.desktop'
                    desktop.write_text('[Desktop Entry]\nType=Application\nName=Orbit\nExec='+install.quote_exec_arg(executable)+' --page home\n')
                    Gio.DesktopAppInfo.new_from_filename(str(desktop)).launch([],None)
                    deadline=time.monotonic()+2
                    while not output.exists() and time.monotonic()<deadline:
                        time.sleep(.01)
                    self.assertEqual(output.read_text(),'--page\nhome\n')

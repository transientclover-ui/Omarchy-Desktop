#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Frankenstein contributors
# SPDX-License-Identifier: MIT
"""Tests for the ExecCondition that keeps a preserved shell service from doubling the bar."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'src/libexec/frankenstein-shell-owner'
DROPIN = ROOT / 'src/systemd/omarchy-shell.service.d/60-frankenstein-shell-owner.conf'

AUTOSTART_46 = '''hl.on("hyprland.start", function()
  hl.exec_cmd("dbus-update-activation-environment --systemd --all")
  hl.exec_cmd("omarchy-launch-shell")
end)
'''
AUTOSTART_45 = '''hl.on("hyprland.start", function()
  hl.exec_cmd("dbus-update-activation-environment --systemd --all")
  -- hl.exec_cmd("omarchy-launch-shell")
end)
'''


class ShellOwnerTests(unittest.TestCase):
    def run_tool(self, desktop, autostart=None, name='autostart.lua'):
        with tempfile.TemporaryDirectory(prefix='frankenstein-shell-owner-') as directory:
            omarchy = Path(directory)
            if autostart is not None:
                path = omarchy / 'default/hypr' / name
                path.parent.mkdir(parents=True)
                path.write_text(autostart)
            env = {key: value for key, value in os.environ.items() if key != 'XDG_CURRENT_DESKTOP'}
            env['OMARCHY_PATH'] = str(omarchy)
            if desktop is not None:
                env['XDG_CURRENT_DESKTOP'] = desktop
            return subprocess.run([str(TOOL)], env=env, capture_output=True, text=True, timeout=5)

    def test_hyprland_with_omarchy_launcher_skips(self):
        result = self.run_tool('Hyprland', AUTOSTART_46)
        self.assertEqual(result.returncode, 1)
        self.assertIn('second bar', result.stderr)

    def test_plasma_keeps_the_service(self):
        for desktop in ('KDE', 'KDE:Plasma'):
            with self.subTest(desktop=desktop):
                self.assertEqual(self.run_tool(desktop, AUTOSTART_46).returncode, 0)

    def test_older_omarchy_keeps_the_service_in_hyprland(self):
        self.assertEqual(self.run_tool('Hyprland', AUTOSTART_45).returncode, 0)
        self.assertEqual(self.run_tool('Hyprland', None).returncode, 0)

    def test_hyprlang_autostart_is_recognised(self):
        self.assertEqual(self.run_tool('Hyprland', 'exec-once = omarchy-launch-shell\n', 'autostart.conf').returncode, 1)
        self.assertEqual(self.run_tool('Hyprland', '# exec-once = omarchy-launch-shell\n', 'autostart.conf').returncode, 0)

    def test_unknown_desktop_keeps_the_service(self):
        self.assertEqual(self.run_tool(None, AUTOSTART_46).returncode, 0)

    def test_dropin_points_at_the_installed_check(self):
        text = DROPIN.read_text()
        self.assertIn('[Service]', text)
        self.assertIn('ExecCondition=/usr/lib/frankenstein/shell-owner', text)


if __name__ == '__main__':
    unittest.main()

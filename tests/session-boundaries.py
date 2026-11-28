#!/usr/bin/env python3
"""Exercise adapter boundaries without touching the session or installation."""
import os
import shlex
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'src/bin/frankenstein-shell-adapter').read_text()
FUNCTIONS = SOURCE[SOURCE.index('capabilities() {'):SOURCE.index('open_terminal() {')]

FUNCTIONS = FUNCTIONS.replace('sibling=$(dirname -- \"${BASH_SOURCE[0]}\")/frankenstein-capabilities', 'sibling=' + shlex.quote(str(Path(__file__).resolve().parents[1] / 'src/bin/frankenstein-capabilities')))

FUNCTIONS = FUNCTIONS.replace('compatibility=$(dirname -- \"${BASH_SOURCE[0]}\")/frankenstein-compatibility',
    'compatibility="${TEST_COMPATIBILITY:?test must supply isolated compatibility fixture}"')

class SessionBoundaries(unittest.TestCase):
    def run_bash(self, desktop, body, display=None):
        env = dict(os.environ, XDG_CURRENT_DESKTOP=desktop)
        env.pop('WAYLAND_DISPLAY', None)
        if display is not None:
            env['WAYLAND_DISPLAY'] = display
        return subprocess.run(['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + '\n' + body], env=env, text=True, capture_output=True)

    def test_profile_launch_accepts_desktop_list(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'plasma.json').write_text('{}')
            launcher = Path(directory, 'quickshell')
            launcher.write_text('#!/bin/sh\nprintf "launched:%s" "$FRANKENSTEIN_SHELL_PROFILE"\n')
            launcher.chmod(0o755)
            # Desktop-token routing is independent of the machine's runtime
            # validation status. Policy behavior has its own fixture tests.
            compatibility = Path(directory, 'compatibility')
            compatibility.write_text('#!/bin/sh\n[ "$#" = 2 ] && [ "$1" = require ] && [ "$2" = filtered-shell ] || exit 2\nexit 0\n')
            compatibility.chmod(0o755)
            body = f'profile_dir={directory}\nshell_dir=/shell\ndisabled_file={directory}/disabled\n' + """
profile_value() {
 case "$2" in
 '.desktop') echo KDE ;;
 '.shell.enabledPlugins | join(",")') echo omarchy.menu ;;
 *) echo 1 ;;
 esac
}
"""
            for desktop, accepted in [('KDE', True), ('KDE:custom', True), ('custom:KDE', True), ('Hyprland', False), ('KDEish', False)]:
                env = dict(os.environ, XDG_CURRENT_DESKTOP=desktop, TEST_COMPATIBILITY=str(compatibility), PATH=directory + ':' + os.environ['PATH'])
                result = subprocess.run(['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + body + '\nrun_shell plasma'], env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                if accepted:
                    self.assertEqual(result.stdout, 'launched:plasma')
                else:
                    # 78 is the unit's RestartPreventExitStatus; 1 would loop.
                    self.assertEqual(result.returncode, 78, result.stderr)
            env = dict(os.environ, XDG_CURRENT_DESKTOP='KDE', TEST_COMPATIBILITY=str(compatibility), PATH=directory + ':' + os.environ['PATH'])
            Path(directory, 'disabled').write_text('')
            result = subprocess.run(['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + body + '\nrun_shell plasma'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 78, result.stderr)
            self.assertEqual(result.stdout, '')
            Path(directory, 'disabled').unlink()
            result = subprocess.run(['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + body + '\nrun_shell missing-profile'], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 78, result.stderr)

    def test_unvalidated_or_missing_checker_does_not_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            compatibility = Path(directory, 'compatibility')
            compatibility.write_text('#!/bin/sh\nexit 78\n')
            compatibility.chmod(0o755)
            launcher = Path(directory, 'quickshell')
            launcher.write_text('#!/bin/sh\necho unexpected-launch\n')
            launcher.chmod(0o755)
            for checker in (compatibility, Path(directory, 'missing')):
                with self.subTest(checker=checker.name):
                    env = dict(os.environ, XDG_CURRENT_DESKTOP='KDE',
                               TEST_COMPATIBILITY=str(checker),
                               PATH=directory + ':' + os.environ['PATH'])
                    result = subprocess.run(
                        ['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + '\nrun_shell plasma'],
                        env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, '')

    def test_profile_detection_uses_desktop_tokens(self):
        for desktop in ('KDE', 'KDE:custom', 'custom:KDE', 'custom:KDE:other'):
            result = self.run_bash(desktop, 'profile_for_desktop')
            self.assertEqual(result.stdout.strip(), 'plasma')
        for desktop in ('Hyprland', 'KDEish'):
            self.assertNotEqual(self.run_bash(desktop, 'profile_for_desktop').returncode, 0)

    def test_filtered_health_plugin_boundaries(self):
        check_function = SOURCE[SOURCE.index('check() {'):SOURCE.index('set_bar_mode() {')]
        mocks = """
service=test.service
shell_dir=/shell
disabled_file=/missing
profile_value() {
 case "$2" in
 '.desktop') echo KDE ;;
 '.shell.panel') echo omarchy ;;
 '.shell.enabledPlugins') echo '[]' ;;
 esac
}
pgrep() { echo 1; }
systemctl() { echo active; }
busctl() { :; }
ipc() {
 case "$*" in
 'shell ping') echo ok ;;
 'shell listPlugins') printf '%s' "$TEST_PLUGINS" ;;
 'shell barStatus') echo '{"loaded":true,"hidden":false}' ;;
 esac
}
"""
        for plugins, healthy in [
            ('[{"id":"omarchy.bar","enabled":true,"firstParty":true}]', True),
            ('[{"id":"hyprland.only","enabled":true,"firstParty":true}]', False),
            ('garbage', False),
            ('', False),
        ]:
            env = dict(os.environ, XDG_CURRENT_DESKTOP='custom:KDE', TEST_PLUGINS=plugins)
            result = subprocess.run(['bash', '-c', 'set -euo pipefail\n' + FUNCTIONS + check_function + mocks + '\ncheck'], env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode == 0, healthy, result.stdout + result.stderr)

    def test_settings_routes_through_capability_provider(self):
        functions = SOURCE[SOURCE.index('open_settings() {'):SOURCE.index('check() {')]
        mocks = '\ncapabilities() { echo "provider:$*"; }\n'
        for page in ('displays', 'shortcuts', 'input'):
            result = self.run_bash('Other:KDE', functions + mocks + f'open_settings {page}')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'provider:action ' + page)
        result = self.run_bash('Other:KDE', functions + mocks + 'open_settings unknown')
        self.assertEqual(result.returncode, 2)

    def test_missing_display_does_not_call_ipc(self):
        result = self.run_bash('KDE', 'timeout() { echo unsafe; }; ipc shell ping')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('unsafe', result.stdout)
        self.assertIn('refusing cross-session IPC', result.stderr)

    def test_explicit_display_is_preserved(self):
        result = self.run_bash('KDE', 'shell_dir=/shell; timeout() { echo "$WAYLAND_DISPLAY"; }; ipc shell ping', 'wayland-7')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'wayland-7')

if __name__ == '__main__':
    unittest.main()

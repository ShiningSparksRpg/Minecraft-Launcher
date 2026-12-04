import unittest
from unittest.mock import Mock, patch

from main import SparkyLauncher


class BackgroundUpdateUiTests(unittest.TestCase):
    def run_check(self, manual=False, release=None, error=None):
        fake = Mock()
        fake._closing = False
        fake._update_check_running = False
        fake.dispatch_ui.side_effect = lambda callback: callback()
        fake._write_update_log.return_value = "update.log"
        def immediate_thread(*args, **kwargs):
            result = Mock()
            result.start.side_effect = kwargs["target"]
            return result
        with patch("main.sys.frozen", True, create=True), \
             patch("main.threading.Thread", side_effect=immediate_thread), \
             patch("update_manager.check_for_updates", return_value=release, side_effect=error), \
             patch("main.messagebox.showerror") as showerror, \
             patch("main.messagebox.showinfo") as showinfo, \
             patch("main.messagebox.askyesno", return_value=False) as ask:
            SparkyLauncher._check_launcher_updates(fake, manual=manual)
            return showerror.call_count, showinfo.call_count, ask.call_count

    def test_background_no_update_is_silent(self):
        self.assertEqual(self.run_check(), (0, 0, 0))

    def test_background_network_error_is_silent(self):
        self.assertEqual(self.run_check(error=OSError("network")), (0, 0, 0))

    def test_manual_network_error_is_visible(self):
        self.assertEqual(self.run_check(manual=True, error=OSError("network")), (1, 0, 0))

    def test_new_release_still_prompts(self):
        self.assertEqual(self.run_check(release={"version": "1.0.13"}), (0, 0, 1))

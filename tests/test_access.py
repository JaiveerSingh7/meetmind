"""The app is open on the owner's computer and locked everywhere else."""
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from core.access import is_local


class LocalTests(TestCase):
    def test_only_a_direct_local_visit_is_local(self):
        for url, ip, expected in (
            ("http://localhost:8501", None, True),
            ("http://127.0.0.1:8501", None, True),
            ("http://[::1]:8501", None, True),
            ("https://meetmind.streamlit.app", None, False),
            ("http://localhost:8501", "203.0.113.5", False),
            ("http://localhost.example.com", None, False),
            (None, None, False),
        ):
            with self.subTest(url=url, ip=ip):
                self.assertEqual(is_local(SimpleNamespace(url=url, ip_address=ip)), expected)


class PasswordTests(TestCase):
    def open_app(self, password):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {
            "MEETMIND_DB_PATH": str(Path(root) / "meetings.sqlite3"), "MEETMIND_PASSWORD": password,
        }))
        self.enterContext(patch("core.access.sleep"))
        return AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()

    def sign_in(self, app, password):
        app.text_input(key="password").set_value(password)
        return app.button[0].click().run()

    def test_hosted_app_without_a_password_stays_locked(self):
        app = self.open_app("")
        self.assertIn("MEETMIND_PASSWORD", app.error[0].value)
        self.assertFalse(app.button)

    def test_wrong_password_shows_nothing(self):
        app = self.sign_in(self.open_app("correct horse é"), "wrong")
        self.assertIn("password", app.error[0].value)
        self.assertEqual([b.label for b in app.button], ["Sign in"])

    def test_correct_password_opens_the_app_for_the_session(self):
        app = self.sign_in(self.open_app("correct horse é"), "correct horse é")
        self.assertFalse(app.exception)
        self.assertIn("New meeting", [b.label for b in app.button])
        self.assertTrue(any("can lose saved meetings" in c.value for c in app.caption))
        self.assertIn("New meeting", [b.label for b in app.run().button])

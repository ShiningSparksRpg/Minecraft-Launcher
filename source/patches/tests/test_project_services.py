import unittest
from unittest.mock import Mock
from urllib.parse import urlsplit

from project_services import ROUTES, open_from_arguments, project_url


class ProjectServicesTests(unittest.TestCase):
    def test_allowed_destinations_use_the_official_browser_origin(self):
        for service in ROUTES:
            url = urlsplit(project_url(service))
            self.assertEqual((url.scheme, url.netloc), ("https", "sparky-project.online"))
            self.assertFalse(url.query)
        for value in ("https://other.invalid", "../profile", "//other.invalid"):
            with self.assertRaises(ValueError):
                project_url(value)

    def test_handoff_opens_existing_identity_page_and_has_no_local_login(self):
        launch = Mock(return_value=True)
        self.assertEqual(open_from_arguments(["--service", "login"], launch), 0)
        launch.assert_called_once_with("https://sparky-project.online/project-telegram-login.html", "login")
        self.assertEqual(open_from_arguments(["--service", "friends"], Mock(return_value=False)), 1)

    def test_server_links_only_use_a_valid_catalog_identifier(self):
        for value in (None, True, 0, -4, "1", "1?token=value"):
            with self.assertRaises(ValueError):
                project_url("server", value)
        self.assertEqual(project_url("server", 1), "https://sparky-project.online/server/1")


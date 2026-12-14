"""Pruebas de configuración sin red ni dependencias externas."""

import os
import unittest
from unittest.mock import patch

from app.config import ConfigurationError, Settings


class ConfigTests(unittest.TestCase):
    @patch("app.config.ZoneInfo", return_value=object())
    @patch.dict(os.environ, {}, clear=True)
    def test_default_ssl_is_required_and_credentials_are_not_implicit(self, _zoneinfo):
        settings = Settings.from_env()
        self.assertEqual(settings.pg_sslmode, "require")
        self.assertEqual(settings.app_timezone, "America/Buenos_Aires")
        with self.assertRaises(ConfigurationError):
            settings.connection_kwargs()

    def test_invalid_config_has_no_secret_in_error(self):
        for field, value in [("PG_PORT", "abc"), ("PG_PORT", "70000"),
                             ("PG_SSLMODE", "anything"), ("APP_TIMEZONE", "Bad/Timezone"),
                             ("DB_STATEMENT_TIMEOUT_MS", "0")]:
            with self.subTest(field=field), patch.dict(os.environ, {field: value, "PG_PASSWORD": "SECRET"}, clear=True):
                with self.assertRaises(ConfigurationError) as raised:
                    Settings.from_env()
                self.assertNotIn("SECRET", str(raised.exception))

    def test_credentials_are_passed_without_url_escaping(self):
        settings = Settings(pg_host="localhost", pg_database="test", pg_user="reader",
                            pg_password="password/@:with?characters")
        kwargs = settings.connection_kwargs()
        self.assertEqual(kwargs["password"], "password/@:with?characters")
        self.assertNotIn("password/@:with?characters", repr(settings))
        self.assertEqual(kwargs["connect_timeout"], 5)


if __name__ == "__main__":
    unittest.main()

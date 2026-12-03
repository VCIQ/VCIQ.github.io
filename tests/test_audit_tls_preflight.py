import ssl
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import audit_tls_preflight as preflight


class TLSPreflightTests(unittest.TestCase):
    def check(self, count=0, directory=False, verify=ssl.CERT_REQUIRED, hostname=True):
        context = SimpleNamespace(cert_store_stats=lambda: {"x509_ca": count},
                                  verify_mode=verify, check_hostname=hostname)
        paths = SimpleNamespace(cafile=None, capath="ca-dir" if directory else None)
        with patch.object(ssl, "get_default_verify_paths", return_value=paths), \
             patch.object(ssl, "create_default_context", return_value=context), \
             patch.object(preflight.Path, "is_dir", return_value=directory):
            return preflight.inspect_trust()

    def test_empty_trust_store(self):
        self.assertEqual(self.check()["status"], "no-trust-anchors")

    def test_loaded_trust_store(self):
        self.assertEqual(self.check(count=123)["status"], "ready")

    def test_lazy_directory_is_not_certified(self):
        self.assertEqual(self.check(directory=True)["status"], "directory-trust-unverified")

    def test_verification_cannot_be_disabled(self):
        self.assertEqual(self.check(count=123, verify=ssl.CERT_NONE)["status"],
                         "unsafe-verification-settings")
        self.assertEqual(self.check(count=123, hostname=False)["status"],
                         "unsafe-verification-settings")

    def test_error_is_sanitized(self):
        with patch.object(ssl, "create_default_context", side_effect=ssl.SSLError("secret")):
            report = preflight.inspect_trust()
        self.assertEqual(report["status"], "context-error")
        self.assertNotIn("secret", str(report))

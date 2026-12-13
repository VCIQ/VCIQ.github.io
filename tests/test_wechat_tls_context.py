"""Offline checks for optional CA augmentation; no network requests."""
import os
import ssl
import sys
import types
import unittest
from unittest.mock import Mock, patch

from tools.social.adapters import wechat_transport as transport


class WeChatTLSContextTests(unittest.TestCase):
    def context(self):
        context = Mock(spec=ssl.SSLContext)
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        return context

    def test_augments_existing_default_context(self):
        context = self.context()
        certifi = types.SimpleNamespace(where=lambda: "/known/cacert.pem")
        with patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, {"certifi": certifi}):
            with patch.object(transport.ssl, "create_default_context", return_value=context) as create:
                result = transport._verified_tls_context()
        create.assert_called_once_with()
        self.assertIs(result, context)
        context.load_verify_locations.assert_called_once_with(cafile="/known/cacert.pem")
        self.assertTrue(result.check_hostname)
        self.assertEqual(result.verify_mode, ssl.CERT_REQUIRED)

    def test_missing_optional_certifi_keeps_system_verification(self):
        context = self.context()
        with patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, {"certifi": None}):
            with patch.object(transport.ssl, "create_default_context", return_value=context):
                result = transport._verified_tls_context()
        self.assertIs(result, context)
        context.load_verify_locations.assert_not_called()
        self.assertTrue(result.check_hostname)
        self.assertEqual(result.verify_mode, ssl.CERT_REQUIRED)

    def test_explicit_ca_environment_does_not_expand_trust(self):
        for name in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
            for value in ("", "/operator/selected/trust"):
                with self.subTest(name=name, value=value):
                    context = self.context()
                    certifi = types.SimpleNamespace(where=Mock())
                    with patch.dict(os.environ, {name: value}, clear=True):
                        with patch.dict(sys.modules, {"certifi": certifi}):
                            with patch.object(transport.ssl, "create_default_context", return_value=context):
                                result = transport._verified_tls_context()
                    self.assertIs(result, context)
                    certifi.where.assert_not_called()
                    context.load_verify_locations.assert_not_called()
                    self.assertTrue(result.check_hostname)
                    self.assertEqual(result.verify_mode, ssl.CERT_REQUIRED)

    def test_malformed_installed_bundle_fails_closed(self):
        context = self.context()
        context.load_verify_locations.side_effect = ssl.SSLError("invalid CA bundle")
        certifi = types.SimpleNamespace(where=lambda: "/known/cacert.pem")
        with patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, {"certifi": certifi}):
            with patch.object(transport.ssl, "create_default_context", return_value=context):
                with self.assertRaises(ssl.SSLError):
                    transport._verified_tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_actual_context_preserves_certificate_and_hostname_verification(self):
        with patch.dict(os.environ, {}, clear=True):
            context = transport._verified_tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(context.protocol, ssl.PROTOCOL_TLS_CLIENT)


if __name__ == "__main__":
    unittest.main()

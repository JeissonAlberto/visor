import ssl
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import core.web_service as web_service
from core.web_service import (
    escanear_por_categorias,
    escanear_servicios_web,
    geolocalizacion_ip,
    verificar_url,
    GEOLOCATION_MAX_RESPONSE,
)


class WebServiceTests(unittest.TestCase):
    def test_geolocation_response_size_is_bounded(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = b"{" * (GEOLOCATION_MAX_RESPONSE + 1)
        with patch("core.web_service.urllib.request.urlopen", return_value=response) as urlopen:
            result = geolocalizacion_ip("8.8.8.8")

        self.assertFalse("ciudad" in result)
        self.assertIn("Respuesta demasiado grande", result["error"])
        response.read.assert_called_once_with(GEOLOCATION_MAX_RESPONSE + 1)
        urlopen.assert_called_once()

    def test_geolocation_waits_for_provider_cooldown_when_quota_is_exhausted(self):
        original_blocked_until = web_service._GEOLOCATION_BLOCKED_UNTIL
        self.addCleanup(
            setattr, web_service, "_GEOLOCATION_BLOCKED_UNTIL", original_blocked_until
        )
        web_service._GEOLOCATION_BLOCKED_UNTIL = 0.0
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = b'{"status":"success","query":"8.8.8.8"}'
        response.headers = {"X-Rl": "0", "X-Ttl": "30"}
        with patch("core.web_service.time.monotonic", return_value=100.0), patch(
            "core.web_service.time.sleep"
        ) as sleep, patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ):
            first = geolocalizacion_ip("8.8.8.8")
            second = geolocalizacion_ip("1.1.1.1")

        self.assertEqual(first["pais"], "?")
        self.assertEqual(second["ip"], "8.8.8.8")
        sleep.assert_called_once_with(30.0)

    def test_geolocation_cooldown_is_bounded_to_provider_rate_window(self):
        original_blocked_until = web_service._GEOLOCATION_BLOCKED_UNTIL
        self.addCleanup(
            setattr, web_service, "_GEOLOCATION_BLOCKED_UNTIL", original_blocked_until
        )
        web_service._GEOLOCATION_BLOCKED_UNTIL = 0.0
        with patch("core.web_service.time.monotonic", return_value=10.0):
            web_service._record_geolocation_rate_limit(
                {"X-Rl": "0", "X-Ttl": "1e300"}
            )

        self.assertEqual(
            web_service._GEOLOCATION_BLOCKED_UNTIL,
            10.0 + web_service.GEOLOCATION_MAX_COOLDOWN_SECONDS,
        )

    def test_geolocation_429_headers_set_provider_cooldown(self):
        original_blocked_until = web_service._GEOLOCATION_BLOCKED_UNTIL
        self.addCleanup(
            setattr, web_service, "_GEOLOCATION_BLOCKED_UNTIL", original_blocked_until
        )
        web_service._GEOLOCATION_BLOCKED_UNTIL = 0.0
        error = HTTPError(
            "http://ip-api.com/json/8.8.8.8", 429, "Too Many Requests",
            hdrs={"X-Rl": "0", "X-Ttl": "12"}, fp=None,
        )
        with patch("core.web_service.time.monotonic", return_value=50.0), patch(
            "core.web_service.urllib.request.urlopen", side_effect=error
        ):
            result = geolocalizacion_ip("8.8.8.8")

        self.assertEqual(result["error"], "El proveedor devolvió HTTP 429")
        self.assertEqual(web_service._GEOLOCATION_BLOCKED_UNTIL, 62.0)

    def test_geolocation_response_within_limit_is_parsed(self):
        payload = b'{"status":"success","query":"8.8.8.8"}'
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = payload
        with patch("core.web_service.urllib.request.urlopen", return_value=response):
            result = geolocalizacion_ip("8.8.8.8")

        self.assertEqual(result["ip"], "8.8.8.8")
        self.assertEqual(result["pais"], "?")

    def test_invalid_ip_is_rejected_without_external_request(self):
        with patch("core.web_service.urllib.request.urlopen") as urlopen:
            result = geolocalizacion_ip("not-an-ip")

        self.assertEqual(result, {"ip": "not-an-ip", "privada": False, "error": "IP inválida"})
        urlopen.assert_not_called()

    def test_geolocation_rejects_non_object_json_provider_responses(self):
        for payload in (b"null", b"[]", b'"unexpected"'):
            with self.subTest(payload=payload):
                response = Mock()
                response.__enter__ = Mock(return_value=response)
                response.__exit__ = Mock(return_value=None)
                response.read.return_value = payload
                with patch("core.web_service.urllib.request.urlopen", return_value=response):
                    result = geolocalizacion_ip("8.8.8.8")

                self.assertEqual(result, {
                    "ip": "8.8.8.8",
                    "privada": False,
                    "error": "Respuesta inválida del proveedor de geolocalización",
                })

    def test_geolocation_rejects_json_number_provider_responses(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = b"42"
        with patch("core.web_service.urllib.request.urlopen", return_value=response):
            result = geolocalizacion_ip("8.8.8.8")

        self.assertEqual(result["error"], "Respuesta inválida del proveedor de geolocalización")
        self.assertEqual(result["ip"], "8.8.8.8")

    def test_geolocation_provider_errors_do_not_echo_urls_or_remote_details(self):
        secret = "query=203.0.113.8&token=do-not-leak"
        cases = (
            (URLError(secret), "No fue posible consultar el proveedor de geolocalización"),
            (HTTPError(
                "http://ip-api.com/json/203.0.113.8?" + secret,
                429, "remote reason: " + secret, hdrs=None, fp=None,
            ), "El proveedor devolvió HTTP 429"),
        )
        for error, expected in cases:
            with self.subTest(error=type(error).__name__), patch(
                "core.web_service.urllib.request.urlopen", side_effect=error
            ):
                result = geolocalizacion_ip("8.8.8.8")

            self.assertEqual(result["error"], expected)
            self.assertNotIn(secret, repr(result))

    def test_geolocation_invalid_json_returns_stable_error(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = b'{"malformed":'
        with patch("core.web_service.urllib.request.urlopen", return_value=response):
            result = geolocalizacion_ip("8.8.8.8")

        self.assertEqual(
            result["error"], "Respuesta inválida del proveedor de geolocalización"
        )

    def test_non_global_ipv6_is_not_sent_to_geolocation_provider(self):
        with patch("core.web_service.urllib.request.urlopen") as urlopen:
            result = geolocalizacion_ip("fd00::1")

        self.assertTrue(result["privada"])
        self.assertIn("sin geolocalización", result["info"])
        urlopen.assert_not_called()

    def test_probe_error_message_omits_untrusted_exception_text(self):
        secret = "authorization=bearer-do-not-leak"
        with patch("core.web_service.socket.create_connection"), patch(
            "core.web_service.urllib.request.urlopen", side_effect=URLError(secret)
        ):
            result = verificar_url("https://example.test")

        self.assertFalse(result["online"])
        self.assertEqual(result["error"], "Error de conexión")
        self.assertNotIn(secret, result["error"])

    def test_http_error_message_uses_status_not_remote_reason(self):
        secret = "authorization=bearer-do-not-leak"
        error = HTTPError(
            "https://example.test", 500, secret, hdrs=None, fp=None
        )
        with patch("core.web_service.socket.create_connection"), patch(
            "core.web_service.urllib.request.urlopen", side_effect=error
        ):
            result = verificar_url("https://example.test")

        self.assertFalse(result["online"])
        self.assertEqual(result["error"], "HTTP 500")
        self.assertNotIn(secret, result["error"])

    def test_probe_result_redacts_credentials_and_url_details(self):
        url = "https://alice:password123@example.test/private/path?access_token=secret-123#fragment-secret"
        response = Mock(status=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        with patch("core.web_service.socket.create_connection"), patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ) as urlopen:
            result = verificar_url(url)

        self.assertEqual(result["url"], "https://example.test/…")
        for secret in ("alice", "password123", "private/path", "secret-123", "fragment-secret"):
            self.assertNotIn(secret, repr(result))
        self.assertEqual(urlopen.call_args.args[0].full_url, url)

    def test_invalid_url_error_does_not_echo_credentials(self):
        result = verificar_url(
            "https://alice:password123@example.test:not-a-port/path?token=secret-123"
        )

        self.assertEqual(result["url"], "<URL inválida>")
        self.assertNotIn("password123", repr(result))
        self.assertNotIn("secret-123", repr(result))

    def test_default_service_name_does_not_echo_credentialed_url(self):
        url = "https://alice:password123@example.test/private?token=secret-123"
        with patch("core.web_service.verificar_url", return_value={
            "url": "https://example.test/…", "online": True
        }):
            results = escanear_servicios_web([{"url": url}])

        self.assertEqual(results[0]["nombre"], "https://example.test/…")
        self.assertNotIn("password123", repr(results))
        self.assertNotIn("secret-123", repr(results))

    def test_failed_tcp_connect_closes_socket(self):
        sock = Mock()
        with patch("core.web_service.socket.create_connection", return_value=sock) as connect, patch(
            "core.web_service.urllib.request.urlopen",
            side_effect=URLError("web unavailable"),
        ):
            result = verificar_url("http://example.test", timeout=1)

        self.assertFalse(result["online"])
        connect.assert_called_once_with(("example.test", 80), timeout=1)
        sock.close.assert_called_once_with()

    def test_socket_close_error_does_not_skip_http_probe(self):
        sock = Mock()
        sock.close.side_effect = OSError("close failed")
        response = Mock(status=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)

        with patch("core.web_service.socket.create_connection", return_value=sock), patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ) as urlopen:
            result = verificar_url("http://example.test")

        self.assertTrue(result["online"])
        self.assertEqual(result["http"], 200)
        sock.close.assert_called_once_with()
        urlopen.assert_called_once()

    def test_malformed_url_returns_result_without_network_request(self):
        with patch("core.web_service.socket.create_connection") as connect, patch(
            "core.web_service.urllib.request.urlopen"
        ) as urlopen:
            result = verificar_url("https://example.test:not-a-port")

        self.assertFalse(result["online"])
        self.assertEqual(result["estado"], "DOWN")
        self.assertIsNone(result["latencia"])
        self.assertIn("URL inválida", result["error"])
        connect.assert_not_called()
        urlopen.assert_not_called()

    def test_invalid_timeouts_return_a_stable_error_without_network_request(self):
        for timeout in (0, -1, "bad", None, True, float("inf"), 60.1):
            with self.subTest(timeout=timeout), patch(
                "core.web_service.socket.create_connection"
            ) as connect, patch("core.web_service.urllib.request.urlopen") as urlopen:
                result = verificar_url("http://example.test", timeout=timeout)

            self.assertFalse(result["online"])
            self.assertIsNone(result["latencia"])
            self.assertIn("Timeout inválido", result["error"])
            connect.assert_not_called()
            urlopen.assert_not_called()

    def test_fractional_timeout_is_supported(self):
        response = Mock(status=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        with patch("core.web_service.socket.create_connection") as connect, patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ) as urlopen:
            result = verificar_url("http://example.test", timeout=0.5)

        self.assertTrue(result["online"])
        connect.assert_called_once_with(("example.test", 80), timeout=0.5)
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 0.5)

    def test_malformed_http_request_errors_return_stable_result(self):
        invalid_unicode_url = "https://" + chr(0xD800) + ".example"
        from http.client import InvalidURL
        cases = (
            ("https://exa mple.com", InvalidURL("invalid hostname")),
            (invalid_unicode_url, UnicodeEncodeError("idna", chr(0xD800), 0, 1, "invalid")),
        )
        for url, error in cases:
            with self.subTest(url=repr(url)), patch(
                "core.web_service.socket.create_connection"
            ), patch("core.web_service.urllib.request.urlopen", side_effect=error):
            
                result = verificar_url(url)

            self.assertFalse(result["online"])
            self.assertEqual(result["estado"], "DOWN")
            self.assertEqual(result["error"], "Respuesta inválida")

    def test_unsupported_scheme_returns_result_without_network_request(self):
        with patch("core.web_service.socket.create_connection") as connect, patch(
            "core.web_service.urllib.request.urlopen"
        ) as urlopen:
            result = verificar_url("ftp://example.test/file")

        self.assertFalse(result["online"])
        self.assertIn("http(s)", result["error"])
        connect.assert_not_called()
        urlopen.assert_not_called()

    def test_https_context_verifies_certificate_chain(self):
        web_service._SSL_CONTEXT = None
        web_service._SSL_CONTEXT_HOSTNAME = None
        context = web_service._ssl_ctx()
        hostname_context = web_service._ssl_ctx(check_hostname=True)

        self.assertFalse(context.check_hostname)
        self.assertTrue(hostname_context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(hostname_context.verify_mode, ssl.CERT_REQUIRED)

    def test_domain_url_uses_hostname_verification(self):
        web_service._SSL_CONTEXT = None
        web_service._SSL_CONTEXT_HOSTNAME = None
        response = Mock(status=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        with patch("core.web_service.socket.create_connection") as connect, patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ) as urlopen:
            result = verificar_url("https://example.test")

        self.assertTrue(result["online"])
        context = urlopen.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        connect.assert_called_once_with(("example.test", 443), timeout=5)

    def test_ip_literal_url_also_uses_identity_verification(self):
        for url in ("https://192.0.2.1", "https://[2001:db8::1]"):
            with self.subTest(url=url):
                web_service._SSL_CONTEXT = None
                web_service._SSL_CONTEXT_HOSTNAME = None
                response = Mock(status=200)
                response.__enter__ = Mock(return_value=response)
                response.__exit__ = Mock(return_value=None)
                with patch("core.web_service.socket.create_connection"), patch(
                    "core.web_service.urllib.request.urlopen", return_value=response
                ) as urlopen:
                    result = verificar_url(url)

                self.assertTrue(result["online"])
                self.assertTrue(urlopen.call_args.kwargs["context"].check_hostname)
                self.assertEqual(urlopen.call_args.kwargs["context"].verify_mode, ssl.CERT_REQUIRED)

    def test_ipv6_url_uses_dual_stack_tcp_connection(self):
        response = Mock(status=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        sock = Mock()
        with patch("core.web_service.socket.create_connection", return_value=sock) as connect, patch(
            "core.web_service.urllib.request.urlopen", return_value=response
        ):
            result = verificar_url("http://[2001:db8::1]")

        self.assertTrue(result["online"])
        connect.assert_called_once_with(("2001:db8::1", 80), timeout=5)
        sock.close.assert_called_once_with()

    def test_unexpected_http_error_is_not_hidden(self):
        with patch("core.web_service.socket.create_connection"), patch(
            "core.web_service.urllib.request.urlopen",
            side_effect=RuntimeError("unexpected test failure"),
        ):
            with self.assertRaises(RuntimeError):
                verificar_url("https://example.test")

    def test_service_scan_ignores_malformed_entries_without_aborting(self):
        with patch("core.web_service.verificar_url", return_value={
            "url": "https://example.test", "online": True
        }) as verify:
            results = escanear_servicios_web([
                None,
                {"nombre": "Sin URL", "url": None},
                {"nombre": "Puerto inválido", "url": 443},
                {"nombre": "Vacío", "url": "  "},
                {"nombre": "Servicio válido", "url": " https://example.test "},
            ])

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["error"], "URL inválida")
        self.assertEqual(results[0]["nombre"], "Puerto inválido")
        verify.assert_called_once_with("https://example.test")

    def test_category_scan_skips_malformed_configured_services(self):
        response = {"url": "https://example.test", "online": True}
        with patch.object(
            web_service,
            "SERVICIOS_WEB",
            [None, {"url": None}, {"url": " https://example.test "}],
        ), patch("core.web_service.verificar_url", return_value=response) as verify:
            categories = escanear_por_categorias()

        self.assertEqual(len(categories["Mis Servicios"]), 1)
        self.assertEqual(categories["Mis Servicios"][0]["url"], "https://example.test")
        verify.assert_any_call("https://example.test")


if __name__ == "__main__":
    unittest.main()

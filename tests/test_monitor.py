import contextlib
import io
import unittest
from unittest.mock import patch

from core.monitor import (
    _descubrir_dispositivos_red,
    _rango_desde_mascara,
    _rango_desde_rutas,
    _resolver_direccion,
    escanear_dispositivos,
    monitoreo_continuo,
)


class MonitorTests(unittest.TestCase):
    def test_detects_most_specific_connected_route(self):
        routes = """
        default via 192.168.10.1 dev eth0
        192.168.0.0/16 dev eth0 scope link src 192.168.10.42
        192.168.10.0/23 dev eth0 proto kernel scope link src 192.168.10.42
        """
        self.assertEqual(
            _rango_desde_rutas("192.168.10.42", routes), "192.168.10.0/23"
        )

    def test_builds_network_from_windows_subnet_mask(self):
        self.assertEqual(
            _rango_desde_mascara("10.20.3.44", "255.255.255.192"),
            "10.20.3.0/26",
        )
        self.assertIsNone(_rango_desde_mascara("not-an-ip", "255.255.255.0"))

    def test_resolver_ignores_non_text_addresses(self):
        with patch("core.monitor.buscar_ip_por_mac") as by_mac, patch(
            "core.monitor.resolver_host"
        ) as resolve:
            address, method = _resolver_direccion({"ip": 123, "mac": None})

        self.assertIsNone(address)
        self.assertEqual(method, "Sin dirección")
        by_mac.assert_not_called()
        resolve.assert_not_called()

    def test_discovery_ignores_invalid_or_oversized_range(self):
        with patch("core.monitor.detectar_red_local", return_value=(
            "10.0.0.10", "10.0.0.1", "10.0.0.0/8"
        )), patch("core.monitor.escanear_rango", side_effect=ValueError("rango demasiado grande")):
            devices = _descubrir_dispositivos_red()

        self.assertEqual([device["ip"] for device in devices], ["10.0.0.1", "10.0.0.10"])

    def test_auto_discovery_does_not_mutate_caller_list(self):
        configured = [{"nombre": "Gateway", "ip": "192.0.2.1"}]
        discovered = [{"nombre": "Host", "ip": "192.0.2.2"}]
        with patch("core.monitor.detectar_red_local", return_value=(
            "192.0.2.10", "192.0.2.1", "192.0.2.0/24"
        )), patch("core.monitor._descubrir_dispositivos_red", return_value=discovered), patch(
            "core.monitor.hacer_ping", return_value=(False, None)
        ):
            results = escanear_dispositivos(configured, auto_descubrir=True)

        self.assertEqual(len(configured), 1)
        self.assertEqual(len(results), 2)
        self.assertEqual([r["ip"] for r in results], ["192.0.2.1", "192.0.2.2"])

    def test_zero_latency_is_preserved_for_online_device(self):
        with patch("core.monitor.detectar_red_local", return_value=(
            "192.0.2.10", "192.0.2.1", "192.0.2.0/24"
        )), patch("core.monitor.hacer_ping", return_value=(True, 0.0)):
            results = escanear_dispositivos(
                [{"nombre": "Gateway", "ip": "192.0.2.1"}], auto_descubrir=False
            )

        self.assertEqual(results[0]["estado"], "UP")
        self.assertEqual(results[0]["latencia"], 0.0)

    def test_continuous_monitor_displays_zero_latency(self):
        output = io.StringIO()
        with patch("core.monitor.DISPOSITIVOS", [{"ip": "192.0.2.1"}]), patch(
            "core.monitor.escanear_dispositivos", return_value=[{
                "nombre": "Gateway", "ip": "192.0.2.1", "online": True,
                "estado": "UP", "latencia": 0.0,
            }]
        ), patch("core.web_service.escanear_por_categorias", return_value={}), patch(
            "time.sleep", side_effect=KeyboardInterrupt
        ), contextlib.redirect_stdout(output):
            monitoreo_continuo(intervalo=1)

        self.assertIn("0.0ms", output.getvalue())

    def test_continuous_monitor_duration_uses_monotonic_clock(self):
        output = io.StringIO()
        with patch("core.monitor.DISPOSITIVOS", [{"ip": "192.0.2.1"}]), patch(
            "core.monitor.escanear_dispositivos", return_value=[]
        ), patch(
            "core.web_service.escanear_por_categorias", return_value={}
        ), patch("time.monotonic", side_effect=[10.0, 12.4]), patch(
            "time.time", side_effect=AssertionError("wall clock used for duration")
        ), patch("time.sleep", side_effect=KeyboardInterrupt), contextlib.redirect_stdout(output):
            monitoreo_continuo(intervalo=1)

        self.assertIn("Escaneo completado en 2.4s", output.getvalue())

    def test_web_monitor_error_does_not_print_exception_details(self):
        output = io.StringIO()
        with (
            patch("core.monitor.DISPOSITIVOS", [{"ip": "192.0.2.1"}]),
            patch("core.monitor.escanear_dispositivos", return_value=[]),
            patch(
                "core.web_service.escanear_por_categorias",
                side_effect=RuntimeError("api_key=do-not-leak"),
            ),
            patch("time.sleep", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(output),
        ):
            monitoreo_continuo(intervalo=1)

        self.assertIn(
            "Servicios web: error (RuntimeError; detalle omitido)", output.getvalue()
        )
        self.assertNotIn("do-not-leak", output.getvalue())

    def test_malformed_device_entries_are_skipped(self):
        with patch("core.monitor.detectar_red_local", return_value=(
            "127.0.0.1", None, "192.168.1.0/24"
        )), patch("core.monitor.hacer_ping", return_value=(False, None)):
            results = escanear_dispositivos(
                [None, {"ip": 123, "mac": None}], auto_descubrir=False
            )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["metodo"], "Sin dirección")


if __name__ == "__main__":
    unittest.main()

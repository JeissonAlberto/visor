import unittest
from unittest.mock import Mock, patch

from core.topology import _local_ip, build_topology, render_topology_dot, render_topology_text


class LocalIPDetectionTests(unittest.TestCase):
    @patch("core.topology.socket.gethostname", return_value="visor-host")
    @patch("core.topology.socket.gethostbyname", return_value="192.0.2.25")
    @patch("core.topology.socket.socket", side_effect=OSError("socket unavailable"))
    def test_socket_creation_failure_falls_back_to_hostname_resolution(
        self, _socket, gethostbyname, _gethostname
    ):
        self.assertEqual(_local_ip(), "192.0.2.25")
        gethostbyname.assert_called_once_with("visor-host")

    @patch("core.topology.socket.socket")
    def test_socket_close_failure_does_not_discard_detected_ip(self, socket_factory):
        sock = Mock()
        sock.getsockname.return_value = ("192.0.2.10", 0)
        sock.close.side_effect = OSError("close failed")
        socket_factory.return_value = sock

        self.assertEqual(_local_ip(), "192.0.2.10")
        sock.close.assert_called_once_with()


class TopologyTests(unittest.TestCase):
    def setUp(self):
        self.devices = [
            {
                "ip": "192.168.1.1",
                "mac": "AA:BB:CC:00:00:01",
                "hostname": "router",
                "vendor": "MikroTik",
                "tipo": "Router",
                "activo": True,
                "puertos": [80, 8291],
                "riesgo": "🟡 MEDIO",
            },
            {
                "ip": "192.168.1.20",
                "mac": "AA:BB:CC:00:00:20",
                "hostname": "servidor",
                "vendor": "VMware",
                "tipo": "Servidor",
                "activo": True,
                "puertos": [22],
            },
        ]

    def discover(self, rango=None, scan_ports=True):
        return self.devices

    def trace(self, target):
        return [
            {"hop": 1, "ip": "192.168.1.1", "hostname": "router", "lat_ms": 1.2, "timeout": False},
            {"hop": 2, "ip": "203.0.113.1", "hostname": "isp-hop", "lat_ms": 12.5, "timeout": False},
        ]

    @staticmethod
    def ping(host, count=1, timeout=2):
        return True, 1.0

    @patch("core.topology.detectar_gateway", return_value="192.168.1.1")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_merges_lan_and_traceroute_without_inventing_host_links(self, _local, _gateway):
        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=self.discover,
            traceroute_fn=self.trace,
            ping_fn=self.ping,
        )

        self.assertEqual(result["gateway"], "192.168.1.1")
        self.assertEqual(result["resumen"]["equipos_lan"], 1)
        self.assertGreaterEqual(result["resumen"]["saltos_l3"], 1)
        ips = {node["ip"] for node in result["nodos"]}
        self.assertIn("192.168.1.20", ips)
        self.assertIn("203.0.113.1", ips)

        # No se conecta artificialmente el servidor con el router u otro host LAN.
        node_by_ip = {node["ip"]: node for node in result["nodos"]}
        server_id = node_by_ip["192.168.1.20"]["id"]
        router_id = node_by_ip["192.168.1.1"]["id"]
        self.assertFalse(any(
            {edge["source"], edge["target"]} == {server_id, router_id}
            for edge in result["conexiones"]
        ))

        gateway_edges = [
            edge for edge in result["conexiones"]
            if "default_route" in edge.get("relaciones", [])
        ]
        self.assertTrue(gateway_edges)
        self.assertTrue(gateway_edges[0]["verificado"])

    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_timeout_is_not_marked_as_verified(self, _local, _gateway):
        def partial_trace(target):
            return [{"hop": 1, "ip": "192.168.1.1", "lat_ms": None, "timeout": True}]

        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=partial_trace,
            ping_fn=lambda *args, **kwargs: (False, None),
        )
        trace_edges = [edge for edge in result["conexiones"] if edge["relation"] == "l3_path"]
        self.assertTrue(trace_edges)
        self.assertFalse(trace_edges[0]["verificado"])

    @patch("core.topology.detectar_gateway", return_value="192.168.1.1")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_marks_wifi_clients_from_ap_association_table(self, _local, _gateway):
        wifi_mac = "AA:BB:CC:00:00:20"
        result = build_topology(
            trace_targets=[],
            discover_fn=self.discover,
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=lambda: {
                "disponible": True,
                "router": "192.168.1.1",
                "fuente": "mikrotik_registration_table",
                "clientes": [{
                    "mac": wifi_mac,
                    "interfaz": "wifi1",
                    "senal": "-54dBm",
                    "tx_rate": "300Mbps",
                    "rx_rate": "240Mbps",
                    "uptime": "1h",
                    "fuente": "routeros_wifi",
                }],
            },
        )
        server = next(node for node in result["nodos"] if node.get("mac") == wifi_mac)
        self.assertEqual(server["medio"], "wifi")
        self.assertEqual(server["wifi"]["interfaz"], "wifi1")
        self.assertIn("tabla_asociacion_wifi", server["evidencia"])
        self.assertTrue(any("wifi_association" in edge["relation"] for edge in result["conexiones"]))
        self.assertEqual(result["resumen"]["equipos_wifi"], 1)

    @patch("core.topology.detectar_gateway", return_value="192.168.1.1")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_includes_wifi_client_without_lan_ip(self, _local, _gateway):
        result = build_topology(
            trace_targets=[],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=lambda: {
                "router": "192.168.1.1",
                "clientes": [{"mac": "AA:BB:CC:00:00:99", "interfaz": "wifi2"}],
            },
        )
        client = next(node for node in result["nodos"] if node.get("mac") == "AA:BB:CC:00:00:99")
        self.assertEqual(client["rol"], "wifi_client")
        self.assertEqual(client["medio"], "wifi")
        self.assertEqual(client["ip"], "")

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_malformed_traceroute_hops_are_omitted_and_target_link_stays_unverified(
        self, _local, _gateway, _wifi
    ):
        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: [
                {"hop": 1, "ip": "203.0.113.1", "timeout": False},
                None,
            ],
            ping_fn=self.ping,
            wifi_provider=lambda: {},
        )

        self.assertEqual(len(result["trazas"][0]["saltos"]), 1)
        self.assertIn("saltos mal formados", result["trazas"][0]["error"])
        target = next(node for node in result["nodos"] if node["ip"] == "198.51.100.20")
        target_edges = [
            edge for edge in result["conexiones"]
            if target["id"] in (edge["source"], edge["target"])
            and "l3_path" in edge["relaciones"]
        ]
        self.assertEqual(len(target_edges), 1)
        self.assertFalse(target_edges[0]["verificado"])

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_non_list_traceroute_result_is_reported_without_crashing(self, _local, _gateway, _wifi):
        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: {"unexpected": "shape"},
            ping_fn=lambda *args, **kwargs: (False, None),
            wifi_provider=lambda: {},
        )

        self.assertEqual(result["trazas"][0]["saltos"], [])
        self.assertIn("se esperaba una lista", result["trazas"][0]["error"])
        self.assertIn("198.51.100.20", {node["ip"] for node in result["nodos"]})

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_traceroute_error_details_are_redacted(self, _local, _gateway, _wifi):
        def failing_trace(target):
            raise RuntimeError("credential=must-not-appear")

        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=failing_trace,
            ping_fn=lambda *args, **kwargs: (False, None),
            wifi_provider=lambda: {},
        )

        self.assertEqual(
            result["trazas"][0]["error"], "RuntimeError (detalle omitido)"
        )
        self.assertNotIn("must-not-appear", str(result["trazas"]))

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_optional_wifi_provider_failure_does_not_abort_report(self, _local, _gateway, _wifi):
        def failing_provider():
            raise RuntimeError("provider unavailable")

        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=failing_provider,
        )

        self.assertIn("No se pudo consultar la telemetría Wi-Fi opcional.", result["advertencias"])
        self.assertEqual(result["wifi"]["clientes"], [])
        self.assertIn("198.51.100.20", {node["ip"] for node in result["nodos"]})

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_wifi_query_warning_is_sanitized_and_added_to_report(self, _local, _gateway, _wifi):
        result = build_topology(
            trace_targets=[],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=lambda: {
                "clientes": [],
                "advertencia": "credential=do-not-leak",
            },
        )

        self.assertIn(
            "No se pudo consultar la tabla de asociaciones Wi-Fi opcional.",
            result["advertencias"],
        )
        self.assertNotIn("do-not-leak", str(result["advertencias"]))

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_discovery_failure_after_legacy_fallback_does_not_abort_report(self, _local, _gateway, _wifi):
        def failing_discovery(*args, **kwargs):
            if kwargs:
                raise TypeError("legacy signature")
            raise RuntimeError("scanner unavailable")

        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=failing_discovery,
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=lambda: {},
        )

        self.assertEqual(result["evidencia"]["descubrimiento_lan"], "No se pudo completar el descubrimiento LAN.")
        self.assertIn("198.51.100.20", {node["ip"] for node in result["nodos"]})

    @patch("core.topology.local_wifi_context", return_value={})
    @patch("core.topology.detectar_gateway", return_value="")
    @patch("core.topology._local_ip", return_value="192.168.1.10")
    def test_invalid_wifi_records_are_ignored(self, _local, _gateway, _wifi):
        result = build_topology(
            trace_targets=["198.51.100.20"],
            discover_fn=lambda **kwargs: [],
            traceroute_fn=lambda target: [],
            ping_fn=self.ping,
            wifi_provider=lambda: {
                "clientes": [
                    {"mac": "AA:BB:CC:00:00:99"},
                    "mac-missing",
                    {"mac": None},
                    {"mac": 123},
                    {"mac": "not-a-mac"},
                ]
            },
        )

        self.assertEqual(len(result["wifi"]["clientes"]), 1)
        self.assertIn("Se ignoraron registros Wi-Fi con formato inválido.", result["advertencias"])

    def test_renderers_include_evidence_and_verification(self):
        result = {
            "ts": "now",
            "local": {"ip": "192.168.1.10", "hostname": "noc"},
            "gateway": "192.168.1.1",
            "subred": "192.168.1.0/24",
            "resumen": {"nodos": 1, "conexiones": 0, "conexiones_verificadas": 0},
            "nodos": [{
                "id": "ip:192.168.1.10", "ip": "192.168.1.10", "mac": "", "hostname": "noc",
                "vendor": "Desconocido", "tipo": "Host", "rol": "local", "puertos": [],
                "riesgo": "NO EVALUADO", "evidencia": ["interfaz_local"],
                "verificaciones": ["IP local detectada"], "confianza": "alta",
            }],
            "conexiones": [], "trazas": [], "advertencias": ["Solo evidencia observada."],
        }
        self.assertIn("EQUIPOS DESCUBIERTOS", render_topology_text(result))
        self.assertIn("192.168.1.10", render_topology_dot(result))


if __name__ == "__main__":
    unittest.main()

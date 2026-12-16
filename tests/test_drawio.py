import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from core.topology import render_topology_drawio, save_topology_reports


class DrawioTopologyTests(unittest.TestCase):
    def sample(self):
        return {
            "nodos": [
                {"id": "ip:192.168.1.10", "ip": "192.168.1.10", "tipo": "Estación", "rol": "local", "medio": "wifi", "wifi": {"senal": "-54dBm"}},
                {"id": "ip:192.168.1.1", "ip": "192.168.1.1", "tipo": "Gateway", "rol": "gateway", "medio": "lan_no_clasificado"},
            ],
            "conexiones": [{
                "source": "ip:192.168.1.10", "target": "ip:192.168.1.1",
                "relation": "default_route", "evidencia": ["icmp"], "verificado": True,
            }],
        }

    def test_generates_valid_drawio_xml(self):
        xml = render_topology_drawio(self.sample())
        root = ET.fromstring(xml)
        self.assertEqual(root.tag, "mxfile")
        self.assertIsNotNone(root.find('.//mxCell[@id="title"]'))
        self.assertIsNotNone(root.find('.//mxCell[@id="lane_lan"]'))
        self.assertIsNotNone(root.find('.//mxCell[@id="lane_wan"]'))
        self.assertIsNotNone(root.find('.//mxCell[@id="legend"]'))
        self.assertIsNotNone(root.find('.//mxCell[@id="node_0"]'))
        self.assertIsNotNone(root.find('.//mxCell[@id="edge_0"]'))

    def test_large_topology_layout_expands_without_overlapping_node_positions(self):
        topology = {
            "ts": "2026-12-15T21:24:00",
            "subred": "192.168.1.0/24",
            "resumen": {"nodos": 28, "equipos_wifi": 7},
            "nodos": [
                {"id": f"lan:{i}", "ip": f"192.168.1.{i + 2}", "rol": "wifi_client" if i < 7 else "host", "medio": "wifi" if i < 7 else "lan_no_clasificado"}
                for i in range(20)
            ] + [
                {"id": f"hop:{i}", "ip": f"203.0.113.{i + 1}", "rol": "route_hop", "medio": "wan"}
                for i in range(8)
            ],
            "conexiones": [],
        }

        root = ET.fromstring(render_topology_drawio(topology))
        graph = root.find(".//mxGraphModel")
        page_width = int(graph.attrib["pageWidth"])
        page_height = int(graph.attrib["pageHeight"])
        geometries = [
            (cell, cell.find("mxGeometry"))
            for cell in root.findall('.//mxCell[@vertex="1"]')
            if cell.get("id", "").startswith("node_")
        ]
        positions = [(int(geometry.attrib["x"]), int(geometry.attrib["y"])) for _, geometry in geometries]
        self.assertEqual(len(positions), 28)
        self.assertEqual(len(set(positions)), len(positions))
        for cell, geometry in geometries:
            self.assertLessEqual(int(geometry.attrib["x"]) + int(geometry.attrib["width"]), page_width)
            self.assertLessEqual(int(geometry.attrib["y"]) + int(geometry.attrib["height"]), page_height)

        lan_geometry = root.find('.//mxCell[@id="lane_lan"]/mxGeometry')
        legend_geometry = root.find('.//mxCell[@id="legend"]/mxGeometry')
        self.assertGreater(int(legend_geometry.attrib["y"]), int(lan_geometry.attrib["y"]) + int(lan_geometry.attrib["height"]))
        self.assertGreater(page_height, 900)
        self.assertGreater(page_width, 1600)

    def test_untrusted_node_and_edge_labels_are_html_escaped(self):
        topology = {
            "nodos": [
                {"id": "local", "ip": "192.168.1.10", "rol": "local", "hostname": '<img src=x onerror="alert(1)">', "evidencia": ["<script>bad()</script>"]},
                {"id": "gateway", "ip": "192.168.1.1", "rol": "gateway"},
            ],
            "conexiones": [{
                "source": "local", "target": "gateway", "relation": '<svg onload="alert(1)">',
                "evidencia": ["<script>edge()</script>"], "verificado": True,
            }],
        }

        root = ET.fromstring(render_topology_drawio(topology))
        node_value = root.find('.//mxCell[@id="node_0"]').attrib["value"]
        edge_value = root.find('.//mxCell[@id="edge_0"]').attrib["value"]
        self.assertIn("&lt;img", node_value)
        self.assertIn("&lt;script&gt;", node_value)
        self.assertIn("&lt;svg", edge_value)
        self.assertNotIn("<img", node_value)
        self.assertNotIn("<svg", edge_value)

    def test_invalid_xml10_controls_in_untrusted_labels_are_removed(self):
        topology = {
            "nodos": [
                {"id": "local", "ip": "192.168.1.10", "rol": "local", "hostname": "router" + chr(1) + "name"},
                {"id": "gateway", "ip": "192.168.1.1", "rol": "gateway"},
            ],
            "conexiones": [{
                "source": "local", "target": "gateway", "relation": "route" + chr(0) + "edge",
                "evidencia": ["icmp" + chr(11) + "check"], "verificado": True,
            }],
        }

        root = ET.fromstring(render_topology_drawio(topology))
        node_value = root.find('.//mxCell[@id="node_0"]').attrib["value"]
        edge_value = root.find('.//mxCell[@id="edge_0"]').attrib["value"]
        self.assertIn("routername", node_value)
        self.assertIn("routeedge", edge_value)
        self.assertIn("icmpcheck", edge_value)

    def test_saves_drawio_alongside_other_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = save_topology_reports(self.sample(), Path(directory))
            self.assertIn("drawio", paths)
            self.assertTrue(Path(paths["drawio"]).exists())


if __name__ == "__main__":
    unittest.main()

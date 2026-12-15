import contextlib
import io
import unittest
from unittest.mock import patch

import ui.menu as menu


class MainMenuRouteTests(unittest.TestCase):
    def test_each_menu_shortcut_dispatches_to_its_tool(self):
        routes = {
            "1": "_menu_monitoreo",
            "2": "_escaneo_unico",
            "3": "_menu_web",
            "4": "_menu_internet",
            "5": "_menu_rango",
            "6": "_ver_reporte",
            "7": "_info_interfaces",
            "8": "_geolocalizacion_manual",
            "9": "_menu_auditoria_seguridad",
            "A": "_menu_arsenal",
            "B": "_menu_salud_red",
            "C": "_menu_raptor_eye",
            "G": "_menu_guardian_ai",
            "M": "_menu_medusa_shield",
            "I": "_menu_infraestructura_l3",
            "L": "_menu_lan_vision",
            "O": "_menu_orchestrator",
            "T": "_menu_topology",
            "W": "_menu_aircrack",
            "V": "abrir_test_ipv6",
        }
        sequence = list(routes) + ["P", "", "", "0"]
        with contextlib.ExitStack() as stack:
            mocks = {
                key: stack.enter_context(patch.object(menu, name))
                for key, name in routes.items()
            }
            stack.enter_context(patch("builtins.input", side_effect=sequence))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            menu.menu_principal()

        for key, mocked in mocks.items():
            with self.subTest(option=key):
                mocked.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()

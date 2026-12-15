import contextlib
import io
import unittest
from unittest.mock import patch

from ui.menu import _menu_guardian_ai, _menu_web


class GuardianMenuTests(unittest.TestCase):
    def test_renders_actual_spanish_remediation_plan_without_crashing(self):
        plan = [{
            "puerto": 8291, "servicio": "Winbox MikroTik", "riesgo": "ALTO",
            "descripcion": "Puerto observado",
            "remediacion": ["Limitar acceso"],
            "comandos": ["comando de ejemplo"],
        }]
        output = io.StringIO()
        with patch("builtins.input", side_effect=["192.0.2.10", ""]), \
             patch("core.raptor_eye.hunt_vulnerabilities", return_value=[{"port": 8291}]), \
             patch("core.guardian_ai.generate_remediation_plan", return_value=plan), \
             contextlib.redirect_stdout(output):
            _menu_guardian_ai()
        shown = output.getvalue()
        self.assertIn("Winbox MikroTik", shown)
        self.assertIn("Limitar acceso", shown)
        self.assertIn("Comandos sugeridos", shown)
        self.assertIn("no ejecutados", shown)

    def test_dns_section_explains_service_checks_are_not_local_resolvers(self):
        output = io.StringIO()
        with patch("core.web_service.escanear_por_categorias", return_value={}), \
             patch("utils.reportes.guardar_reporte", return_value=None), \
             patch("builtins.input", return_value=""), \
             contextlib.redirect_stdout(output):
            _menu_web()
        self.assertIn("no las IP DNS configuradas", output.getvalue())
        self.assertIn("opción 7", output.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Pruebas del verificador de planes de demo, sobre archivos reales y sin red."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL_DIR / "assets" / "demo-plan-template.md"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_demo_plan


def run_cli(plan_path):
    """Corre el CLI y devuelve (exit code, stdout, stderr)."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = check_demo_plan.main([str(plan_path)])
    return exit_code, stdout.getvalue(), stderr.getvalue()


def messages(text):
    problems, _ = check_demo_plan.check_plan(text)
    return " | ".join(problem.message for problem in problems)


class TemplateTests(unittest.TestCase):
    def test_template_is_a_complete_plan_and_summarizes_states(self):
        exit_code, stdout, stderr = run_cli(TEMPLATE)
        self.assertEqual(exit_code, 0, stderr)
        self.assertIn("En vivo: Confirmar un horario libre, Aviso de notificación enviada", stdout)
        self.assertIn("Con evidencia previa: Horario ocupado", stdout)
        self.assertIn("Pendiente: Cancelar la reserva", stdout)


class PlanRuleTests(unittest.TestCase):
    def setUp(self):
        self.template = TEMPLATE.read_text(encoding="utf-8")

    def test_flags_placeholder_and_missing_ficha_fields(self):
        text = self.template.replace(
            "| Build y ambiente | Build 1.4.2 (abc1234) contra el ambiente de test, región sur. |",
            "| Build y ambiente | <build> |",
        ).replace("| Contingencia | Si falla la confirmación, cuenta demo-reservas-02 preparada o la grabación del 2026-12-08. |\n", "")
        found = messages(text)
        self.assertIn("«Build y ambiente» está vacío o es un placeholder", found)
        self.assertIn("falta el campo «Contingencia»", found)

    def test_rejects_unknown_state_and_requires_provenance(self):
        text = self.template.replace(
            "| Confirmar un horario libre | verificado en prueba | Ensayo 2026-12-10, build 1.4.2 |",
            "| Confirmar un horario libre | verificado en prueba | Lo probé ayer |",
        ).replace("| Horario ocupado | evidencia previa |", "| Horario ocupado | listo |")
        found = messages(text)
        self.assertIn("«Confirmar un horario libre»: la evidencia necesita fecha", found)
        self.assertIn("«Horario ocupado»: estado «listo» no válido", found)

    def test_requires_declared_fixture_and_contingency_except_for_pending(self):
        text = self.template.replace(
            "| Aviso de notificación enviada | fixture aislado | Notificaciones simuladas solo para demo-reservas-01 | Grabación 2026-12-08, build 1.4.1 |",
            "| Aviso de notificación enviada | fixture aislado | | |",
        )
        found = messages(text)
        self.assertIn("declará qué dependencia se simuló", found)
        self.assertIn("«Aviso de notificación enviada»: falta la contingencia", found)
        self.assertNotIn("«Cancelar la reserva»", found)

    def test_checks_script_moments_and_opening_length(self):
        text = self.template.replace("| 45 s |", "| 2 min |").replace(
            "| Cierre | Lo observado, lo pendiente (cancelar) y la decisión sobre el aviso. | 15 s |\n", ""
        )
        found = messages(text)
        self.assertIn("la apertura dura 120 s", found)
        self.assertIn("falta el momento «Cierre»", found)

    def test_opening_length_comes_from_the_time_column_only(self):
        lines = self.template.splitlines()
        index = next(i for i, line in enumerate(lines) if line.startswith("| Apertura |"))
        lines[index] = "| Apertura | Mostrar cómo reservar en 5 segundos. | 45 s |"
        self.assertNotIn("apertura", messages("\n".join(lines)))
        lines[index] = "| Apertura | Contar el problema en 45 segundos. | 2 min |"
        self.assertIn("la apertura dura 120 s", messages("\n".join(lines)))
        lines[index] = "| Apertura | Contar el problema en 45 segundos. | |"
        self.assertIn("no declara su duración en la columna «Tiempo»", messages("\n".join(lines)))

    def test_plan_without_routes_or_sections_fails_with_exit_one(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder) / "plan.md"
            plan.write_text("# Plan sin completar\n", encoding="utf-8")
            exit_code, _, stderr = run_cli(plan)
        self.assertEqual(exit_code, 1)
        self.assertIn("falta la sección «## Ficha»", stderr)
        self.assertIn("no hay recorridos", stderr)

    def test_missing_file_reports_path_without_traceback(self):
        exit_code, _, stderr = run_cli(SKILL_DIR / "no-existe.md")
        self.assertEqual(exit_code, 1)
        self.assertIn("no se pudo leer", stderr)
        self.assertNotIn("Traceback", stderr)


if __name__ == "__main__":
    unittest.main()

"""Perfiles de filtro, selección múltiple y menús: los dos kits los cumplen y cada falla cambia una sola regla.

`list_demo.py` y `steps_demo.py` dibujan las pantallas rotas, que el kit no puede producir."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import unittest

import test_audit
from test_lint import MAXIMUM_WORKERS, needs_pty

TESTS = Path(__file__).resolve().parent
PROMPTS = TESTS.parent
KITS = {"python": lambda name: [sys.executable, TESTS / f"{name}_demo.py"], "node": lambda name: ["node", TESTS / f"{name}-demo.mjs"]}
EXAMPLES = ([sys.executable, PROMPTS / "python/example.py"], ["node", PROMPTS / "node/example.mjs"])
MENU, LIST = "¿Qué querés hacer?", "¿Qué hacemos?"
IN_ALL = ("--step", MENU, "ctrl_r", "--at", "Buscar en todo")
FILTER = ("search", "--query", "re", "--match", "Crear recurso", "--absent", "Quitar", "--first", "Crear recurso", "--answer")
MARKS = ("multiselect", "--query", "ge", "--minimum", "2", "--answer")
FILTER_RULES = {"CLI031", "CLI071", "CLI072", "CLI075", "CLI076", "CLI077", "CLI078", "CLI079", "CLI081", "CLI091", "VIS042", "VIS043"}
# Cada corrida espera casi todo el tiempo a que la pantalla se asiente.
WORKERS = min(8, MAXIMUM_WORKERS)


@needs_pty
class MenuAuditTest(unittest.TestCase):
    run_audit = test_audit.AuditTest.run_audit

    def check(self, cases):
        """Corre en paralelo `(argumentos, comando, reglas que pasan, reglas que fallan)`."""
        def audit(case):
            arguments, command, passed, failed = case
            report = self.run_audit("--profile", *arguments, "--", *command, status=int(bool(failed)))
            return case, set(report["passed"]), {finding["rule"] for finding in report["findings"]}
        with ThreadPoolExecutor(WORKERS) as pool:
            for (arguments, command, passed, failed), found, broken in pool.map(audit, cases):
                with self.subTest(arguments=arguments, command=[str(part) for part in command[1:]]):
                    self.assertLessEqual(set(passed), found)
                    self.assertEqual(broken, set(failed))

    def check_failures(self, *scenarios):
        """Cada escenario es `(argumentos, lista, {falla: reglas}, reglas que pasan sin fallas)`."""
        cases = []
        for arguments, kind, failures, passed in scenarios:
            demo = [sys.executable, TESTS / "list_demo.py", kind]
            cases.append(((*arguments, "--at", LIST), demo, passed, ()))
            cases += [((*arguments, "--at", LIST), [*demo, "--roto", name], (), rules) for name, rules in failures.items()]
        self.check(cases)

    def test_both_kits_filter_a_list(self):
        exact = ("search", *IN_ALL, "--query", "rec", "--match", "Crear recurso", "--absent", "Quitar acceso", "--first", "Crear recurso",
                 "--typo", "crera", "--answer")
        self.check([case for demo in KITS.values() for case in (
            (exact, demo("menu"), FILTER_RULES | {"CLI074"}, ()),
            (("search", *IN_ALL, "--query", "vdr", "--match", "Ver documentación"), demo("menu"), {"CLI073", "VIS042"}, ()),
            (("search", *IN_ALL, "--query", "mex", "--match", "México"), demo("menu"), {"CLI079"}, ()))])

    def test_both_kits_answer_go_back_and_search_everything(self):
        self.check([case for demo in KITS.values() for case in (
            (("answer", "--answer", "--at", "Acción"), demo("mouse"), {"CLI085", "CLI086"}, ()),
            (("answer", "--answer", "--at", MENU), demo("menu"), {"CLI085"}, ()),
            (("back", "--back-to", MENU, "--step", MENU, "enter", "--step", "Recursos", "enter", "--at", "Nombre"), demo("menu"), {"CLI087"}, ()),
            (("search-all", "--at", MENU), demo("menu"), {"CLI088"}, ()),
            (("numbered", "--answer", "--at", "Acción"), demo("mouse"), {"CLI089"}, ()),
            (("multiselect", "--answer", "--query", "es", "--step", "Acción", "enter", "--at", "Zonas"), demo("mouse"), {"CLI082", "CLI083", "CLI091"}, ()))])

    def test_both_kits_keep_the_window_centered_and_survive_few_rows(self):
        reach = ("--step", "¿A qué entorno", "enter", "--at", "¿Qué servicios")
        self.check([case for example in EXAMPLES for case in (
            (("choices", "--rows", "12", *reach), example, {"CLI091", "VIS044"}, ()), (("short", *reach), example, {"CLI090"}, ()))])

    def test_each_filter_failure_breaks_its_rule(self):
        self.check_failures((FILTER, "select", {
            "no-filtra": {"CLI071"}, "acentos": {"CLI079"}, "escapes": {"CLI077"}, "vacio-guardado": {"CLI075"}, "foco": {"CLI076"},
            "digitos": {"CLI078"}, "resaltado": {"VIS042"}, "subrayado": {"VIS042"}, "escrito": {"VIS043"}, "inicio": {"CLI078", "CLI091"}, "fin": {"CLI091"}}, FILTER_RULES))

    def test_order_initials_and_counter_need_their_own_query(self):
        self.check_failures(
            (("search", "--query", "p", "--match", "Producción", "--first", "Producción"), "select", {"orden": {"CLI072"}}, {"CLI072"}),
            (("search", "--query", "mr", "--match", "Modificar recurso"), "select", {"subcadena": {"CLI073"}}, {"CLI073"}),
            (("search", "--query", "zona 1", "--match", "Zona 1"), "larga", {"contador": {"CLI080"}, "sin-contador": {"CLI080"}}, {"CLI080"}),
            (("search", "--query", "zona 19", "--match", "Zona 19"), "larga", {}, {"CLI031", "CLI080"}))

    def test_each_mark_failure_breaks_its_rule(self):
        self.check_failures((MARKS, "multi", {"posicion": {"CLI082"}, "espacio": {"CLI082", "CLI083"}, "minimo": {"CLI083"},
                                          "desordena": {"CLI083"}, "todas": {"CLI084"}, "fin": {"CLI091"}}, {"CLI082", "CLI083", "CLI084", "CLI091"}))
        demo = [sys.executable, TESTS / "list_demo.py", "multi", "--minimo", "3"]
        self.check([(("multiselect", "--query", "ge", "--minimum", "3", "--answer", "--at", LIST), demo, {"CLI082", "CLI083"}, ())])
        commas, city = [sys.executable, TESTS / "list_demo.py", "multi", "--comas"], ("multiselect", "--query", "wash", "--answer", "--at", LIST)
        self.check([(city, commas, {"CLI082", "CLI083"}, ()), (city, [*commas, "--roto", "desordena"], (), {"CLI083"})])

    def test_each_choice_failure_breaks_its_rule(self):
        self.check_failures(
            (("answer", "--answer"), "select", {"elige-primera": {"CLI085"}, "restos": {"CLI086"}}, {"CLI085", "CLI086"}),
            (("choices", "--tinted", "Producción"), "select", {"tinte": {"VIS046"}}, {"VIS046", "CLI092"}),
            (("choices",), "larga", {"ventana": {"VIS044"}, "avisos": {"VIS044"}}, {"VIS044", "CLI091"}),
            (("detail",), "detail", {"margen": {"VIS045"}, "pierde-foco": {"VIS045"}}, {"VIS045"}),
            (("recent", "--answer"), "recent", {"olvida": {"CLI093"}, "archivo": {"CLI012", "CLI093"}, "agente": {"CLI121"}}, {"CLI093", "CLI121"}))
        self.check([(("recent", "--answer", "--at", LIST), [sys.executable, TESTS / "list_demo.py", "recent", "--lento"], {"CLI093"}, ())])
        self.check([(("choices", "--at", LIST), [sys.executable, TESTS / "list_demo.py", "uno"], (), {"CLI092"})])

    def test_each_step_failure_breaks_its_rule(self):
        demo = [sys.executable, TESTS / "steps_demo.py"]
        cases = [(("back", "--step", "Nombre", "enter", "--at", "Edad"), "pasos", "CLI087"),
                 (("loop", "--answer", "--at", "¿Agregar otra?"), "otra", "CLI094"),
                 (("numbered", "--answer", "--at", "Elegí una"), "numerado", "CLI089")]
        self.check([(arguments, [*demo, kind, *extra], () if extra else {rule}, {rule} if extra else ())
                    for arguments, kind, rule in cases for extra in ((), ("--roto",))]
                   + [(("search-all", "--at", LIST), [sys.executable, TESTS / "list_demo.py", "select"], (), {"CLI088"}),
                      (("numbered", "--answer", "--step", "Área", "enter", "--at", "Elegí una"), [*demo, "numerados"], {"CLI089"}, ()),
                      (("short", "--at", "Zona"), [*demo, "corto"], (), {"CLI090"})])
        report = self.run_audit("--profile", "menu", "--step", "Área", "enter", "--step", "Equipo", "enter", "--at", "Zona",
                                "--", *demo, "menus", status=1)
        self.assertIn("CLI095", [finding["rule"] for finding in report["findings"]])

    def test_profiles_that_confirm_need_explicit_consent(self):
        for profile in ("answer", "loop", "recent"):
            with self.subTest(profile=profile):
                with self.assertRaisesRegex(AssertionError, "--answer"):
                    self.run_audit("--profile", profile, "--at", LIST, "--", sys.executable, "-c", "raise SystemExit('se ejecutó')")


if __name__ == "__main__":
    unittest.main()

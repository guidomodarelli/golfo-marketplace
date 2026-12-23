"""Pruebas del contrato público de render, sin red."""
from contextlib import redirect_stderr, redirect_stdout
import html
import io
import json
from pathlib import Path
import re
import runpy
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_deck
import deck_components

VALID_CAPTURE = {"method": "GET", "status": 200, "environment": "test",
                 "captured_at": "2030-01-15T18:04:00+00:00", "body_retained": True, "body_received": True}


def run_check_cli(deck_dir):
    """Corre el CLI del verificador y devuelve (exit code, stdout, stderr)."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = check_deck.main([str(deck_dir)])
    return exit_code, stdout.getvalue(), stderr.getvalue()


def render_offline_deck(output):
    """Genera el deck del ejemplo offline en `output`, igual que desde la terminal."""
    example = SKILL_DIR / "examples" / "offline_deck.py"
    with patch.object(sys, "argv", [str(example), str(output)]):
        runpy.run_path(str(example), run_name="__main__")


class EvidencePanelTests(unittest.TestCase):
    def test_real_uses_capture_status_and_labels_block_as_attempt(self):
        capture = {"method": "GET", "status": 403, "environment": "test",
                   "captured_at": "2030-01-15T18:04:00+00:00", "body_retained": False, "body_received": True}
        panel = deck_components.response_panel("200 OK", "", "ocultar contenido", "real", capture=capture)
        for expected in ("HTTP 403", "Intento bloqueado", "GET", "test", "2030-01-15", "Cuerpo omitido"):
            self.assertIn(expected, panel)
        self.assertNotIn("200 OK", panel)
        self.assertNotIn("ocultar contenido", panel)

    def test_real_accepts_utc_suffix_and_every_supported_method(self):
        for method in deck_components.HTTP_METHODS:
            capture = {**VALID_CAPTURE, "method": method, "captured_at": "2030-01-15T18:04:00Z"}
            panel = deck_components.response_panel("", "", "{}", "real", capture=capture)
            self.assertIn(f"Real · {method} · test · 2030-01-15", panel)

    def test_real_rejects_incomplete_or_naive_capture_naming_the_problem(self):
        incomplete = {key: value for key, value in VALID_CAPTURE.items() if key != "body_retained"}
        with self.assertRaisesRegex(ValueError, "response_panel: faltan campos.*body_retained"):
            deck_components.response_panel("", "", "{}", "real", capture=incomplete)
        naive = {**VALID_CAPTURE, "captured_at": "2030-01-15T18:04:00"}
        with self.assertRaisesRegex(ValueError, "zona horaria"):
            deck_components.response_panel("", "", "{}", "real", capture=naive)
        with self.assertRaisesRegex(ValueError, "entorno no admitido.*'prod'"):
            deck_components.response_panel("", "", "{}", "real", capture={**VALID_CAPTURE, "environment": "prod"})

    def test_status_color_treats_redirects_as_success_and_client_errors_as_failure(self):
        redirect = deck_components.response_panel("302 Found", "", "", "contract")
        missing = deck_components.response_panel("404 Not Found", "", "{}", "contract")
        empty = deck_components.response_panel("empty", "", "", "contract")
        self.assertIn('class="st ok"', redirect)
        self.assertIn('class="st err"', missing)
        self.assertIn("sin respuesta", empty)

    def test_real_requires_capture_but_contract_does_not(self):
        with self.assertRaises(ValueError):
            deck_components.response_panel("200 OK", "", "{}", "real")
        panel = deck_components.response_panel("200 OK", "", "{}", "contract")
        self.assertIn("Contrato", panel)


class ComponentTests(unittest.TestCase):
    def test_flow_numbers_steps_and_marks_only_new_outcome(self):
        flow = deck_components.flow_overview(
            [deck_components.FlowStep("Listar <horarios>", "Agenda", "GET /slots")],
            "¿Hay horario?",
            [deck_components.FlowOutcome("warn", "Ocupado", "Repetir", "Horarios", is_new=True),
             deck_components.FlowOutcome("ok", "Disponible", "Guardar", "Confirmación")],
        )
        self.assertIn('<span class="num">1</span>', flow)
        self.assertIn("Listar &lt;horarios&gt;", flow)
        self.assertEqual(flow.count(">Nuevo<"), 1)
        self.assertIn("Confirmación", flow)

    def test_tables_preserve_evidence_and_track_kind(self):
        endpoint = deck_components.Endpoint("1", "Listar", "GET", "/slots?test=1&offset=0", "Agenda", "contract")
        table = deck_components.endpoint_map([endpoint])
        self.assertIn(">/slots?test=1&amp;offset=0</span>", table)
        self.assertIn(">Contrato<", table)
        self.assertIn('<th scope="col">Evidencia</th>', table)
        track = deck_components.Track("/demo/redirect", "Evento", "<confirmar>", is_new=True)
        telemetry = deck_components.telemetry_table([track])
        self.assertIn("<td>Evento</td><td>&lt;confirmar&gt;</td>", telemetry)
        self.assertIn(">Nuevo<", telemetry)

    def test_request_copies_posix_command_without_changing_json_or_headers(self):
        body = '{"nombre":"d’Água y d\'Ávila"}'
        url = "https://reservas.example.invalid/v1/slots?x=1&y=2"
        panel = deck_components.request_panel("POST", url, iter([("Content-Type", "application/json")]), body)
        encoded = re.search(r'data-curl="([^"]+)"', panel).group(1)
        pasted = " ".join(line.removesuffix(chr(92)).strip() for line in html.unescape(encoded).splitlines())
        self.assertEqual(shlex.split(pasted), [
            "curl", "-sS", "-X", "POST", url, "-H", "Content-Type: application/json", "-d", body,
        ])
        self.assertIn("Headers", panel)
        with self.assertRaises(ValueError):
            deck_components.request_panel("NO HTTP", url, [])

    def test_capture_component_embeds_jpeg_and_escapes_control_text(self):
        skill_dir = Path(__file__).resolve().parents[1]
        capture = deck_components.device_screenshot(
            skill_dir / "assets" / "sample-screen.jpg", 200, [(1, 0.1, 0.2)], "Captura & prueba"
        )
        display = deck_components.annotated_screen(
            capture, [deck_components.ScreenControl(1, "Abrir", "<texto>", primary=True)]
        )
        self.assertIn("data:image/jpeg;base64,", display)
        self.assertIn("left:10.0%;top:20.0%", display)
        self.assertIn("exit main", display)
        self.assertIn("&lt;texto&gt;", display)

    def test_request_accepts_url_without_path_and_rejects_relative_url(self):
        panel = deck_components.request_panel("HEAD", "https://api.example.invalid", [])
        self.assertIn('<span class="h">https://api.example.invalid</span>', panel)
        with self.assertRaisesRegex(ValueError, "split_url: se esperaba una URL"):
            deck_components.request_panel("GET", "/v1/slots", [])

    def test_pretty_quotes_non_string_keys_in_multiline_objects(self):
        value = {200: "Successful response with the reservation identifier and confirmation status", 404: "Not found"}
        rendered = deck_components.pretty(value)
        self.assertIn("\n", rendered)
        self.assertEqual(json.loads(rendered), {"200": value[200], "404": "Not found"})

    def test_head_command_uses_curl_head_option(self):
        command = deck_components.curl_text("HEAD", "https://api.example.invalid/v1/slots", [], None)
        self.assertEqual(shlex.split(command.replace("\\\n", " ")),
                         ["curl", "-sS", "--head", "https://api.example.invalid/v1/slots"])
        self.assertNotIn("-X HEAD", command)

    def test_screenshot_rejects_files_that_are_not_jpeg(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "captura.png"
            image.write_bytes(b"\x89PNG\r\n\x1a\n")
            with self.assertRaisesRegex(ValueError, "debe ser un JPEG"):
                deck_components.device_screenshot(image, 200)

    def test_offline_example_generates_self_contained_deck(self):
        with tempfile.TemporaryDirectory() as output:
            render_offline_deck(output)
            root = Path(output)
            slides = sorted((root / "slides").glob("*.html"))
            titles = json.loads((root / "titles.json").read_text(encoding="utf-8"))
            self.assertEqual(len(slides), len(titles))
            self.assertEqual(len(slides), 7)
            for slide, title in zip(slides, titles):
                rendered = slide.read_text(encoding="utf-8")
                self.assertIn(f"<title>{title}</title>", rendered)
                self.assertEqual(rendered.count("<section"), 1)
                self.assertNotIn('src="https://', rendered)
                self.assertNotIn(">Ejemplo real<", rendered)
            self.assertIn("Captura de una pantalla sintética", slides[2].read_text(encoding="utf-8"))
            data_slide = slides[5].read_text(encoding="utf-8")
            for expected in ("De dónde sale cada dato", "slots[].id", "body.slot_id", "reservation_id"):
                self.assertIn(expected, data_slide)

    def test_data_flow_lists_source_and_target_of_each_value(self):
        table = deck_components.data_flow([
            deck_components.DataLink("slot_id", "GET /v1/slots · slots[].id", "POST /v1/reservations · body.slot_id"),
            deck_components.DataLink("status", "POST · respuesta", "Decisión", note="<b>409</b> vuelve a la lista"),
        ])
        self.assertIn("<th scope=\"col\">Sale de</th>", table)
        self.assertIn("<td>POST /v1/reservations · body.slot_id</td>", table)
        self.assertIn("&lt;b&gt;409&lt;/b&gt;", table)
        with self.assertRaisesRegex(ValueError, "deck_components.data_flow"):
            deck_components.data_flow([])


class CheckDeckTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        render_offline_deck(self.root)
        self.first_slide = sorted((self.root / "slides").glob("*.html"))[0]

    def inject(self, fragment):
        rendered = self.first_slide.read_text(encoding="utf-8")
        self.first_slide.write_text(rendered.replace("</section>", fragment + "</section>"), encoding="utf-8")

    def test_offline_deck_passes_and_cli_exits_zero(self):
        self.assertEqual(check_deck.check_deck(self.root), [])
        exit_code, stdout, _ = run_check_cli(self.root)
        self.assertEqual(exit_code, 0)
        self.assertIn("7 slides autocontenidas", stdout)

    def test_flags_real_secrets_but_accepts_placeholders(self):
        panel = deck_components.request_panel(
            "GET", "https://api.example.invalid/v1/me",
            [("Authorization", "Bearer <TOKEN>"), ("Cookie", "$SESSION")],
        )
        self.inject(panel)
        self.assertEqual(check_deck.check_deck(self.root), [])
        leaked = deck_components.request_panel(
            "GET", "https://bucket.example.invalid/a.pdf?X-Amz-Signature=abc123",
            [("Authorization", "Bearer 9f8e7d6c5b4a")],
        )
        self.inject(leaked)
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("token Bearer", messages)
        self.assertIn("URL firmada", messages)
        self.assertEqual(messages.count("token Bearer"), 1)
        exit_code, _, stderr = run_check_cli(self.root)
        self.assertEqual(exit_code, 1)
        self.assertNotIn("9f8e7d6c5b4a", stderr)

    def test_flags_visible_header_secret_when_custom_curl_uses_placeholder(self):
        panel = deck_components.request_panel(
            "GET", "https://api.example.invalid/v1/me",
            [("X-Api-Key", "live-secret-for-demonstration")],
            curl="curl -sS https://api.example.invalid/v1/me -H 'X-Api-Key: $API_KEY'",
        )
        self.inject(panel)
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("header de API key", messages)

    def test_accepts_cookie_placeholders_per_pair_and_flags_real_values(self):
        sanitized = deck_components.request_panel(
            "GET", "https://api.example.invalid/v1/me",
            [("Cookie", "session=<SESSION>; theme=$THEME")],
        )
        self.inject(sanitized)
        self.assertEqual(check_deck.check_deck(self.root), [])
        leaked = deck_components.request_panel(
            "GET", "https://api.example.invalid/v1/me", [("Cookie", "session=<SESSION>; csrf=a1b2c3d4")],
        )
        self.inject(leaked)
        messages = [problem.message for problem in check_deck.check_deck(self.root)]
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("header Cookie: a1b2", messages[0])

    def test_flags_quoted_cookie_values(self):
        for header in ("Cookie", "Set-Cookie"):
            with self.subTest(header=header):
                rendered = self.first_slide.read_text(encoding="utf-8")
                self.inject(deck_components.request_panel(
                    "GET", "https://api.example.invalid/v1/me", [(header, 'session="real-session-secret"')],
                ))
                messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
                self.assertIn("header Cookie: real", messages)
                self.first_slide.write_text(rendered, encoding="utf-8")
        self.inject(deck_components.request_panel(
            "GET", "https://api.example.invalid/v1/me", [("Cookie", 'session="<SESSION>"')],
        ))
        self.assertEqual(check_deck.check_deck(self.root), [])

    def test_signed_url_placeholders_pass_and_real_signatures_fail(self):
        base = "https://storage.example.invalid/demo.jpg?X-Amz-Date=20261211&X-Amz-Signature="
        for placeholder in ("$SIGNATURE", "redacted"):
            with self.subTest(placeholder=placeholder):
                rendered = self.first_slide.read_text(encoding="utf-8")
                self.inject(deck_components.request_panel("GET", base + placeholder, []))
                self.assertEqual(check_deck.check_deck(self.root), [])
                self.first_slide.write_text(rendered, encoding="utf-8")
        self.inject(deck_components.request_panel("GET", base + "9f86d081884c7d659a2feaa0c55ad015", []))
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("URL firmada: 9f86", messages)

    def test_escaped_payload_examples_are_not_resources(self):
        self.inject(deck_components.response_panel("200 OK", "", '{"html": "<img src=local.jpg>"}', "contract"))
        self.assertEqual(check_deck.check_deck(self.root), [])

    def test_flags_local_resources_that_are_not_embedded(self):
        for fragment, label in (
            ('<img src="missing-logo.jpg" alt="">', "recurso en src sin incrustar"),
            ('<script src="missing.js"></script>', "recurso en src sin incrustar"),
            ('<link rel="stylesheet" href="missing.css">', "<link> a un archivo o URL"),
            ('<div style="background:url(fondo.png)"></div>', "url() de CSS sin incrustar"),
        ):
            with self.subTest(fragment=fragment):
                rendered = self.first_slide.read_text(encoding="utf-8")
                self.inject(fragment)
                messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
                self.assertIn(label, messages)
                self.first_slide.write_text(rendered, encoding="utf-8")
        self.assertEqual(check_deck.check_deck(self.root), [])

    def test_srcset_accepts_embedded_images_and_flags_the_rest(self):
        png = "data:image/png;base64,iVBORw0KGgo="
        webp = "data:image/webp;base64,UklGRg=="
        rendered = self.first_slide.read_text(encoding="utf-8")
        self.inject(f'<picture><source srcset="{webp} 1x, {png} 2x"><img src="{png}" srcset="{png} 640w" alt=""></picture>')
        self.assertEqual(check_deck.check_deck(self.root), [])
        for srcset, expected in (
            (f"{png} 1x, https://cdn.example.invalid/logo@2x.png 2x", "srcset con un recurso sin incrustar (https://cdn"),
            ("logo.png 1x", "srcset con un recurso sin incrustar (logo.png)"),
            ("data:text/html;base64,PGI+ 1x", "formato no soportado"),
        ):
            with self.subTest(srcset=srcset):
                self.first_slide.write_text(rendered, encoding="utf-8")
                self.inject(f'<img src="{png}" srcset="{srcset}" alt="">')
                messages = [problem.message for problem in check_deck.check_deck(self.root)]
                self.assertEqual(len(messages), 1, messages)
                self.assertIn(expected, messages[0])
        self.first_slide.write_text(rendered, encoding="utf-8")
        self.inject(deck_components.response_panel("200 OK", "", '{"html": "<img srcset=local.jpg>"}', "contract"))
        self.assertEqual(check_deck.check_deck(self.root), [])

    def test_srcset_text_inside_other_attributes_is_not_checked(self):
        self.inject(deck_components.request_panel(
            "POST", "https://api.example.invalid/v1/pages", [("Content-Type", "application/json")],
            body='{"html": "<img srcset=local.jpg>"}',
        ))
        self.assertEqual(check_deck.check_deck(self.root), [])

    def test_flags_header_secrets_written_as_json_keys(self):
        self.inject(deck_components.response_panel(
            "200 OK", "", deck_components.pretty({"X-Api-Key": "private-key-123456", "Cookie": "session=private-session"}),
            "contract",
        ))
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("header de API key", messages)
        self.assertIn("header Cookie: priv", messages)

    def test_srcset_urls_follow_the_html_parsing_rules(self):
        self.assertEqual(
            check_deck.srcset_urls("data:image/png;base64,AAA= 1x, a.jpg,b.jpg 2x,c.jpg"),
            ["data:image/png;base64,AAA=", "a.jpg,b.jpg", "c.jpg"],
        )

    def test_flags_remote_resources_and_title_mismatch(self):
        self.inject('<img src="https://cdn.example.invalid/x.png" alt="">')
        (self.root / "titles.json").write_text('["Otro título"]', encoding="utf-8")
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("recurso en src sin incrustar", messages)
        self.assertIn("no coincide con los <title>", messages)

    def test_flags_wrong_counter_and_empty_folder(self):
        rendered = self.first_slide.read_text(encoding="utf-8")
        self.first_slide.write_text(rendered.replace(">1 / 7<", ">1 / 4<"), encoding="utf-8")
        messages = " ".join(problem.message for problem in check_deck.check_deck(self.root))
        self.assertIn("se esperaba 1 / 7", messages)
        with tempfile.TemporaryDirectory() as empty:
            self.assertIn("no hay slides", check_deck.check_deck(Path(empty))[0].message)


class FocusTests(unittest.TestCase):
    def test_focus_highlights_the_explained_key_and_row(self):
        body = deck_components.pretty({"id": "demo-1", "status": "confirmed"}, inline_limit=0)
        panel = deck_components.response_panel("200", "", body, "contract", focus=("status",))
        self.assertEqual(panel.count('class="focus"'), 1)
        self.assertIn("status", panel.split('class="focus"')[1].split("\n")[0])
        rows = deck_components.endpoint_map([deck_components.Endpoint("1", "Listar", "GET", "/a", "A", "contract"),
                                  deck_components.Endpoint("2", "Guardar", "POST", "/b", "B", "contract", focus=True)])
        self.assertEqual(rows.count('<tr class="focus">'), 1)

    def test_focus_rejects_a_key_that_is_not_in_the_body(self):
        with self.assertRaisesRegex(ValueError, "response_panel: focus nombra una clave"):
            deck_components.response_panel("200", "", "{}", "contract", focus=("estado",))

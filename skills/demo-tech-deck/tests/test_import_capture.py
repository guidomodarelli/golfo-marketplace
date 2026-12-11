"""Pruebas del importador de capturas HAR, con el archivo sintético del ejemplo y sin red."""
from contextlib import redirect_stderr, redirect_stdout
import base64
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parents[1]
SAMPLE_HAR = SKILL_DIR / "examples" / "sample-capture.har"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import deck_components
import import_capture


def run_cli(*arguments):
    """Corre el CLI y devuelve (exit code, stdout, stderr)."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        exit_code = import_capture.main([str(argument) for argument in arguments])
    return exit_code, stdout.getvalue(), stderr.getvalue()


class ImportCaptureTests(unittest.TestCase):
    def setUp(self):
        self.har = json.loads(SAMPLE_HAR.read_text(encoding="utf-8"))

    def test_extract_keeps_only_allowed_fields_and_feeds_a_real_panel(self):
        extract = import_capture.import_capture(
            self.har, "test", "POST /v1/reservations", ["reservation_id", "status"],
        )
        serialized = json.dumps(extract)
        for dropped in ("synthetic-session-not-real", "Cookie", "trace=", "persona@example.invalid", "customer"):
            self.assertNotIn(dropped, serialized)
        self.assertEqual(extract["request"]["url"], "https://reservas.example.invalid/v1/reservations")
        self.assertEqual(extract["excerpt"], {"reservation_id": "demo-42", "status": "confirmed"})
        panel = deck_components.response_panel(
            "", "", deck_components.pretty(extract["excerpt"]), "real", capture=extract["capture"],
        )
        self.assertIn("Real · POST · test · 2030-01-15", panel)
        self.assertIn("HTTP 201", panel)
        request = deck_components.request_panel(extract["request"]["method"], extract["request"]["url"], extract["request"]["headers"])
        self.assertIn("Idempotency-Key", request)

    def test_without_keep_the_body_is_marked_as_omitted(self):
        extract = import_capture.import_capture(self.har, "qa", "GET /v1/slots")
        self.assertEqual(extract["excerpt"], {})
        self.assertFalse(extract["capture"]["body_retained"])
        self.assertTrue(extract["capture"]["body_received"])
        self.assertNotIn("synthetic-demo-token-not-real", json.dumps(extract))

    def test_nested_paths_index_lists(self):
        extract = import_capture.import_capture(self.har, "test", "GET /v1/slots", ["slots.0.id"])
        self.assertEqual(extract["excerpt"], {"slots.0.id": "demo-10-30"})

    def test_rejects_production_unknown_fields_and_ambiguous_files(self):
        for arguments, expected in (
            (("prod", "GET /v1/slots"), "entorno 'prod' no admitido"),
            (("test", None), "elegí una con --match"),
            (("test", "DELETE /v1/slots"), "ninguna entrada coincide"),
            (("test", "GET /v1/slots", ["slots.5.id"]), "no tiene el campo 'slots.5.id'"),
        ):
            with self.subTest(arguments=arguments):
                with self.assertRaisesRegex(import_capture.CaptureError, expected):
                    import_capture.import_capture(self.har, *arguments)

    def test_rejects_an_excerpt_that_carries_a_secret(self):
        har = copy.deepcopy(self.har)
        har["log"]["entries"][1]["response"]["content"]["text"] = json.dumps({"token": "Bearer 9f8e7d6c5b4a3210"})
        with self.assertRaisesRegex(import_capture.CaptureError, "parece contener un secreto"):
            import_capture.import_capture(har, "test", "POST /v1/reservations", ["token"])

    def test_request_url_drops_user_credentials(self):
        har = copy.deepcopy(self.har)
        har["log"]["entries"][1]["request"]["url"] = "https://demo:private-password@reservas.example.invalid:8443/v1/reservations?x=1#f"
        extract = import_capture.import_capture(har, "test", "POST /v1/reservations")
        self.assertEqual(extract["request"]["url"], "https://reservas.example.invalid:8443/v1/reservations")
        self.assertNotIn("private-password", json.dumps(extract))

    def test_rejects_structured_header_secrets_in_the_excerpt(self):
        har = copy.deepcopy(self.har)
        har["log"]["entries"][1]["response"]["content"]["text"] = json.dumps(
            {"headers": {"X-Api-Key": "private-key-123456", "Cookie": "session=private-session"}})
        with self.assertRaisesRegex(import_capture.CaptureError, "header de API key.*header Cookie|header Cookie.*header de API key"):
            import_capture.import_capture(har, "test", "POST /v1/reservations", ["headers"])

    def test_decodes_base64_bodies_and_reports_invalid_encoding(self):
        har = copy.deepcopy(self.har)
        content = har["log"]["entries"][1]["response"]["content"]
        content["text"] = base64.b64encode(content["text"].encode("utf-8")).decode("ascii")
        content["encoding"] = "base64"
        extract = import_capture.import_capture(har, "test", "POST /v1/reservations", ["reservation_id"])
        self.assertEqual(extract["excerpt"], {"reservation_id": "demo-42"})
        content["text"] = "no es base64 válido!"
        with self.assertRaisesRegex(import_capture.CaptureError, "no se pudo decodificar"):
            import_capture.import_capture(har, "test", "POST /v1/reservations", ["reservation_id"])

    def test_body_sizes_mark_an_omitted_body_as_received(self):
        har = copy.deepcopy(self.har)
        response = har["log"]["entries"][1]["response"]
        response["content"] = {"mimeType": "application/json", "size": 120}
        extract = import_capture.import_capture(har, "test", "POST /v1/reservations")
        self.assertTrue(extract["capture"]["body_received"])
        panel = deck_components.response_panel("", "", "", "real", capture=extract["capture"])
        self.assertIn("Cuerpo omitido de la captura.", panel)
        response["content"] = {"mimeType": "application/json", "size": 0}
        response["bodySize"] = 0
        self.assertFalse(import_capture.import_capture(har, "test", "POST /v1/reservations")["capture"]["body_received"])

    def test_cli_writes_the_extract_and_reports_errors_without_traceback(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "extracto.json"
            exit_code, _, stderr = run_cli(SAMPLE_HAR, "--environment", "test", "--match", "POST /v1/reservations",
                                           "--keep", "reservation_id", "--output", output)
            self.assertEqual(exit_code, 0, stderr)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["capture"]["status"], 201)
        exit_code, _, stderr = run_cli(SKILL_DIR / "no-existe.har", "--environment", "test")
        self.assertEqual(exit_code, 1)
        self.assertIn("no se pudo leer", stderr)
        exit_code, _, stderr = run_cli(SAMPLE_HAR, "--environment", "test")
        self.assertEqual(exit_code, 1)
        self.assertNotIn("Traceback", stderr)


if __name__ == "__main__":
    unittest.main()

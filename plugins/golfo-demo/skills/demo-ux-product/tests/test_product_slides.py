import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from product_slides import render


class ProductSlidesTest(unittest.TestCase):
    def setUp(self):
        self.slide = {
            "kind": "success",
            "es": {"title": "Reserva", "body": "Confirmada", "reason": "Sin permiso"},
            "pt-BR": {"title": "Reserva", "body": "Confirmada", "reason": "Sem permissão"},
        }

    def test_missing_translation(self):
        del self.slide["pt-BR"]["body"]
        with self.assertRaisesRegex(ValueError, "pt-BR.body"):
            render([self.slide])

    def test_outcomes_require_evidence_or_reason(self):
        del self.slide["es"]["reason"]
        for kind in ("success", "error"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "es.reason"):
                render([dict(self.slide, kind=kind)])

    def test_rejects_unusable_capture(self):
        with self.assertRaisesRegex(ValueError, "PNG o JPEG"):
            render([dict(self.slide, image=__file__)])

    def test_action_requires_both_languages(self):
        self.slide["es"]["action"] = "Ver agenda"
        with self.assertRaisesRegex(ValueError, "pt-BR.action"):
            render([self.slide])

    def test_choices_require_distinct_existing_destinations(self):
        for target in (0, 1, 3, True, "2"):
            choice = {"target": target, "es": "Seguir", "pt-BR": "Continuar"}
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "destino"):
                render([dict(self.slide, choices=[choice]), self.slide])

    def test_choices_require_both_languages(self):
        with self.assertRaisesRegex(ValueError, "pt-BR"):
            render([dict(self.slide, choices=[{"target": 2, "es": "Seguir"}]), self.slide])

    def test_points_require_an_image(self):
        choice = {"target": 2, "es": "Seguir", "pt-BR": "Continuar", "point": [0.5, 0.3]}
        with self.assertRaisesRegex(ValueError, "point"):
            render([dict(self.slide, choices=[choice]), self.slide])

    def test_empty_deck(self):
        with self.assertRaisesRegex(ValueError, "diapositiva"):
            render([])

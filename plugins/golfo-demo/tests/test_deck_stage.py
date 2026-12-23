"""Armado compartido de las presentaciones, bloques y skill spatial-slide-deck."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[1]
SKILLS = PLUGIN / "skills"
sys.path.insert(0, str(PLUGIN / "tools"))
sys.path.insert(0, str(SKILLS / "spatial-slide-deck" / "scripts"))
sys.path.insert(0, str(SKILLS / "demo-ux-product" / "scripts"))
import check_presentation  # noqa: E402
import deck_blocks  # noqa: E402
import deck_stage  # noqa: E402
import product_slides  # noqa: E402
from deck_stage import Sheet  # noqa: E402

EXAMPLES = {
    "demo-tech-deck": ("offline_deck.py", "deck", "deck/deck.html"),
    "demo-ux-product": ("offline_demo.py", "product.html", "product.html"),
    "spatial-slide-deck": ("sunlight.py", "talk.html", "talk.html"),
}


def build_examples(folder):
    """Genera el ejemplo de cada skill como lo haría una persona y devuelve sus HTML."""
    pages = {}
    for skill, (script, argument, page) in EXAMPLES.items():
        subprocess.run([sys.executable, "-B", "-I", str(SKILLS / skill / "examples" / script), str(Path(folder) / argument)],
                       check=True, capture_output=True)
        pages[skill] = Path(folder) / page
    return pages


class SharedSystemTests(unittest.TestCase):
    def test_every_skill_embeds_the_same_shared_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            for skill, page in build_examples(folder).items():
                content = page.read_text(encoding="utf-8")
                with self.subTest(skill=skill):
                    self.assertIn(deck_stage.styles(), content)
                    self.assertIn(deck_stage.read_asset("stage.js"), content)
                    self.assertEqual(check_presentation.check_deck(page), [])

    def test_skills_keep_no_copy_of_the_shared_files(self):
        shared = {path.name for folder in ("assets", "tools") for path in (PLUGIN / folder).rglob("*") if path.is_file()}
        copies = [str(path.relative_to(PLUGIN)) for path in SKILLS.rglob("*")
                  if path.is_file() and path.name in shared and "__pycache__" not in path.parts]
        self.assertEqual(copies, [])


class DocumentTests(unittest.TestCase):
    def test_relation_sets_the_depth_of_each_sheet(self):
        relations = ("advance", "detail", "advance", "return", "advance")
        content = deck_stage.document([Sheet(f"Idea {relation}", relation=relation) for relation in relations], brand="Prueba")
        levels = [part[0] for part in content.split('data-level="')[1:]]
        self.assertEqual(levels, ["0", "1", "1", "0", "0"])

    def test_rejects_impossible_relations_naming_the_sheet(self):
        for sheets, message in (
            ([], "al menos una lámina"),
            ([Sheet("Uno", relation="detail")], "primera lámina"),
            ([Sheet("Uno"), Sheet("Dos", relation="return")], "lámina 2, return"),
            ([Sheet("Uno"), Sheet("Dos", relation="zoom")], "lámina 2, relación no admitida.*zoom"),
            ([Sheet(" ")], "necesita un título"),
            ([Sheet("Uno", tone="neon")], "tono no admitido"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                deck_stage.document(sheets, brand="Prueba")

    def test_escapes_the_title_and_the_brand(self):
        content = deck_stage.document([Sheet('<b>"Hola"</b>')], brand="<i>")
        self.assertIn("<title>&lt;b&gt;", content)
        self.assertNotIn("<b>\"Hola\"", content)
        self.assertIn("&lt;i&gt;", content)

    def test_content_that_looks_like_a_placeholder_stays_literal(self):
        self.assertIn("usá {{title}}", deck_stage.document([Sheet("Plantillas", body="<p>usá {{title}}</p>")], brand="Prueba"))

    def test_shared_keys_are_unique_unless_they_are_automatic(self):
        repeated = deck_stage.keep("caja", "a") + deck_stage.keep("caja", "b")
        with self.assertRaisesRegex(ValueError, "lámina 1 repite.*caja"):
            deck_stage.document([Sheet("Uno", body=repeated)], brand="Prueba")
        with self.assertRaisesRegex(ValueError, "minúsculas"):
            deck_stage.keep("Mi clave", "a")
        bars = deck_blocks.bars([("Sur", 1)])
        content = deck_stage.document([Sheet("Uno", body=bars + bars)], brand="Prueba")
        self.assertEqual(content.count('data-morph="auto-bar'), 1)


class IdentityTests(unittest.TestCase):
    def test_accent_is_darkened_only_when_it_cannot_be_read(self):
        self.assertEqual(deck_stage.readable_accent("#1D4ED8"), "#1D4ED8")
        self.assertNotEqual(deck_stage.readable_accent("#FFD400"), "#FFD400")
        for wrong in ("azul", "#FFF", None):
            with self.subTest(color=wrong), self.assertRaisesRegex(ValueError, "#RRGGBB"):
                deck_stage.readable_accent(wrong)

    def test_cover_art_is_decorative_and_belongs_to_a_cover(self):
        content = deck_stage.document([Sheet("Uno", tone="bold", art=deck_blocks.emblem("8′"))], brand="Prueba")
        self.assertIn('<div class="cover-art" data-bleed aria-hidden="true">', content)
        with self.assertRaisesRegex(ValueError, "lámina 1, art va en una portada"):
            deck_stage.document([Sheet("Uno", art=deck_blocks.emblem("8"))], brand="Prueba")

    def test_focus_marks_only_what_is_explained(self):
        self.assertEqual(deck_blocks.table(["a"], [["1"], ["2"]], focus=2).count('class="focus"'), 1)
        self.assertIn('uno\n<span class="focus">dos\n</span>tres', deck_blocks.code_block("uno\ndos\ntres", focus=[2]))


class BlockTests(unittest.TestCase):
    def test_bars_start_at_zero_and_keep_proportion(self):
        content = deck_blocks.bars([("Norte", 50), ("Sur", 12.5)], unit="%", highlight=["Sur"])
        self.assertIn("width:100.00%", content)
        self.assertIn("width:25.00%", content)
        self.assertIn("12,5 %", content)
        self.assertEqual(content.count("bar-row strong"), 1)

    def test_blocks_escape_text(self):
        for content in (deck_blocks.points([("<b>", "&")]), deck_blocks.timeline([("<b>", "&")]),
                        deck_blocks.layers([("<b>", "&")]), deck_blocks.table(["<b>"], [["&"]]),
                        deck_blocks.metric("<b>", "&"), deck_blocks.quote("<b>", "&")):
            self.assertIn("&lt;b&gt;", content)
            self.assertIn("&amp;", content)

    def test_blocks_reject_data_that_cannot_be_read_or_trusted(self):
        for build, message in (
            (lambda: deck_blocks.bars([("Sur", -1)]), "mayor o igual a cero"),
            (lambda: deck_blocks.bars([("Sur", 1)], highlight=["Norte"]), "no existen"),
            (lambda: deck_blocks.points([("a", "b")] * 5), "hasta 4"),
            (lambda: deck_blocks.layers([]), "al menos un elemento"),
            (lambda: deck_blocks.table(["a", "b"], [["c"]]), "2 celdas"),
            (lambda: deck_blocks.quote("Hola", " "), "falta la fuente"),
            (lambda: deck_blocks.table(["a"], [["1"]], focus=2), "fila de 1 a 1"),
            (lambda: deck_blocks.code_block("uno", focus=[3]), "líneas de 1 a 1"),
            (lambda: deck_blocks.emblem("largo"), "1 a 3 caracteres"),
            (lambda: deck_blocks.drawing("<img>"), "<svg>"),
            (lambda: deck_blocks.figure("foto.jpg", ""), "texto alternativo"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                build()


class TechDeckOutputTests(unittest.TestCase):
    def test_navigable_deck_must_match_the_loose_slides(self):
        with tempfile.TemporaryDirectory() as folder:
            deck = build_examples(folder)["demo-tech-deck"]
            deck.write_text(deck.read_text(encoding="utf-8").replace('data-title="Confirmación de reserva"', 'data-title="Otra"'),
                            encoding="utf-8")
            problems = check_presentation.check_deck(deck.parent)
        self.assertEqual(len(problems), 1)
        self.assertIn("no coinciden con slides/", problems[0].message)


class EmbeddedResourceTests(unittest.TestCase):
    def test_script_comparisons_are_not_tags_but_external_files_are(self):
        page = '<h1>Uno</h1><script>if (first < last) image.src = slide.image; if (last > 1) show();</script>{}'
        self.assertEqual(check_presentation._content_problems("deck.html", page.format("")), [])
        for tag in ('<script src="motion.js"></script>', '<img src="foto.png">'):
            with self.subTest(tag=tag):
                self.assertIn("sin incrustar", check_presentation._content_problems("deck.html", page.format(tag))[0].message)


class CaseBoardTests(unittest.TestCase):
    @staticmethod
    def slide(kind, **options):
        copy = {"title": kind, "body": "Texto", "reason": "Sin ensayo"}
        return {"kind": kind, "es": copy, "pt-BR": copy, **options}

    def test_board_accepts_cases_of_both_outcomes_with_their_mode(self):
        content = product_slides.render([self.slide("cases"), self.slide("step"), self.slide("success", mode="live"), self.slide("error")])
        self.assertIn('"mode": "live"', content)

    def test_board_rejects_expectations_it_cannot_show(self):
        for kinds, message in ((("cases", "success"), "al menos uno de éxito y uno de error"),
                               (("success", "cases", "success", "error"), "antes de los casos"),
                               (("cases", "success", "cases", "error"), "un solo tablero"),
                               (("cases", *["success"] * 11, "error"), "11 casos .* admite 10")):
            with self.subTest(kinds=kinds), self.assertRaisesRegex(ValueError, message):
                product_slides.render([self.slide(kind) for kind in kinds])
        for slide in (self.slide("success", mode="vivo"), self.slide("step", mode="live")):
            with self.assertRaisesRegex(ValueError, "Slide 1: mode"):
                product_slides.render([slide])


if __name__ == "__main__":
    unittest.main()

import math
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import demo_ribbon  # noqa: E402

WIDTH, HEIGHT = 360, 720


class GeometryTests(unittest.TestCase):
    def test_band_crosses_the_corner_past_both_edges(self):
        for width, height in ((882, 1762), (1920, 1080), (360, 720)):
            geometry = demo_ribbon.ribbon_geometry(width, height)
            corner = round(min(width, height) * demo_ribbon.CORNER_DISTANCE_RATIO)
            half = geometry["length"] / 2
            self.assertGreaterEqual(half / math.sqrt(2), corner + geometry["thickness"] / 2)
            center_x = geometry["x"] + geometry["rotated"] / 2
            center_y = geometry["y"] + geometry["rotated"] / 2
            self.assertEqual((center_x, center_y), (width - corner, corner))

    def test_label_keeps_its_size_while_the_band_grows(self):
        # A phone demo delivered at 450 px wide: the band went from 32 to 46 px, the
        # label stays at the 18 px it had.
        geometry = demo_ribbon.ribbon_geometry(450, 1000)
        self.assertEqual((geometry["thickness"], geometry["font_size"]), (46, 18))
        self.assertLess(geometry["font_size"], geometry["thickness"] / 2)
        self.assertEqual(demo_ribbon.ribbon_geometry(100, 200)["font_size"],
                         demo_ribbon.TEXT_MINIMUM_SIZE)

    def test_band_is_translucent_and_the_label_outlined(self):
        for mode in ("mock", "e2e"):
            graph = demo_ribbon.ribbon_filter(mode, WIDTH, HEIGHT, "/f.ttf")
            self.assertIn(f":borderw={demo_ribbon.TEXT_OUTLINE_WIDTH}:bordercolor=", graph)
            self.assertNotIn(":box=1", graph)
        self.assertIn(f":a={round(demo_ribbon.BAND_OPACITY * 255)}",
                      demo_ribbon.ribbon_filter("mock", WIDTH, HEIGHT, "/f.ttf"))
        self.assertIn(f"colorchannelmixer=aa={demo_ribbon.BAND_OPACITY}",
                      demo_ribbon.ribbon_filter("e2e", WIDTH, HEIGHT, "/f.ttf"))

    def test_filter_escapes_the_font_path(self):
        graph = demo_ribbon.ribbon_filter("mock", WIDTH, HEIGHT, "C:/Windows/Fonts/arial bd.ttf")
        self.assertIn("fontfile='C\\:/Windows/Fonts/arial bd.ttf'", graph)
        self.assertIn("text='MOCK'", graph)
        self.assertIn("geq=", graph)
        self.assertNotIn("geq=", demo_ribbon.ribbon_filter("e2e", WIDTH, HEIGHT, "/f.ttf"))


    def test_commit_line_sits_toward_the_corner_and_inside_the_band(self):
        graph = demo_ribbon.ribbon_filter("e2e", 450, 1000, "/f.ttf", commit="abc1234*")
        self.assertIn("text='abc1234*'", graph)
        self.assertEqual(graph.count("drawtext="), 2)
        geometry = demo_ribbon.ribbon_geometry(450, 1000)
        offsets = demo_ribbon.line_offsets(geometry)
        # Negative is the band's top edge, which faces the corner once rotated.
        self.assertLess(offsets["commit"], 0)
        self.assertGreater(offsets["label"], 0)
        self.assertLess(geometry["commit_font_size"], geometry["font_size"])
        half = geometry["thickness"] / 2
        label_edge = offsets["label"] + geometry["font_size"] * demo_ribbon.CAP_HEIGHT_RATIO / 2
        commit_edge = -offsets["commit"] + geometry["commit_font_size"] * demo_ribbon.CAP_HEIGHT_RATIO / 2
        self.assertLess(max(label_edge, commit_edge) + demo_ribbon.TEXT_OUTLINE_WIDTH, half)
        self.assertNotIn("abc1234", demo_ribbon.ribbon_filter("e2e", 450, 1000, "/f.ttf"))


if __name__ == "__main__":
    unittest.main()

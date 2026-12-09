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

    def test_filter_escapes_the_font_path(self):
        graph = demo_ribbon.ribbon_filter("mock", WIDTH, HEIGHT, "C:/Windows/Fonts/arial bd.ttf")
        self.assertIn("fontfile='C\\:/Windows/Fonts/arial bd.ttf'", graph)
        self.assertIn("text='MOCK'", graph)
        self.assertIn("geq=", graph)
        self.assertNotIn("geq=", demo_ribbon.ribbon_filter("e2e", WIDTH, HEIGHT, "/f.ttf"))


if __name__ == "__main__":
    unittest.main()

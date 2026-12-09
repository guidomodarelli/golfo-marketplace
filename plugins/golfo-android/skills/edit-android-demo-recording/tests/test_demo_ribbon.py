import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import demo_ribbon  # noqa: E402

WIDTH, HEIGHT, FRAMES = 360, 720, 12
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def pixel(video, frame, x, y):
    # yuv420p crops need even sizes and offsets: read a 2x2 block and keep its first pixel.
    x, y = x - x % 2, y - y % 2
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                                   f"select=eq(n\\,{frame}),crop=2:2:{x}:{y}", "-frames:v", "1",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    return tuple(raw[:3])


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


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class StampTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.source = self.root / "demo.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c=0x808080:s={WIDTH}x{HEIGHT}:r=30", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-frames:v", str(FRAMES),
                        "-shortest", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.source)],
                       check=True)
        self.font = demo_ribbon.find_bold_font()

    def tearDown(self):
        self.directory.cleanup()

    def stamp(self, mode):
        output = self.root / f"{mode}.mp4"
        demo_ribbon.stamp(self.source, output, mode, self.font)
        return output

    def test_output_keeps_size_frames_and_audio(self):
        output = self.stamp("e2e")
        streams = subprocess.check_output(
            ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
             "stream=codec_type,width,height,nb_read_frames", "-of", "csv=p=0", str(output)],
            text=True).split()
        self.assertIn(f"video,{WIDTH},{HEIGHT},{FRAMES}", streams)
        self.assertTrue(any(line.startswith("audio") for line in streams))

    def test_band_color_on_the_corner_and_the_rest_untouched(self):
        corner = round(min(WIDTH, HEIGHT) * demo_ribbon.CORNER_DISTANCE_RATIO)
        geometry = demo_ribbon.ribbon_geometry(WIDTH, HEIGHT)
        # A point on the band's axis (it runs down and to the right), past the label.
        along = 2 * geometry["thickness"]
        on_band = (WIDTH - corner + along, corner + along)
        red, green, blue = pixel(self.stamp("e2e"), 5, *on_band)
        self.assertTrue(blue > 150 and red < 80, (red, green, blue))
        red, green, blue = pixel(self.stamp("mock"), 5, *on_band)
        self.assertTrue(red > 200 and blue < 120, (red, green, blue))
        for mode in ("mock", "e2e"):
            self.assertTrue(all(abs(channel - 128) < 8
                                for channel in pixel(self.root / f"{mode}.mp4", 5, 20, HEIGHT - 20)))

    def test_refuses_to_overwrite_the_input(self):
        completed = subprocess.run([sys.executable, str(SCRIPTS / "demo_ribbon.py"), str(self.source),
                                    str(self.source), "--mode", "mock"], capture_output=True, text=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("new file", completed.stderr)


if __name__ == "__main__":
    unittest.main()

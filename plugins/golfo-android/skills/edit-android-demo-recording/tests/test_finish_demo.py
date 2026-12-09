from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from constants import DELIVERY_MINIMUM_SSIM  # noqa: E402
import demo_ribbon  # noqa: E402
import finish_demo  # noqa: E402
import skill_version  # noqa: E402

WIDTH, HEIGHT, FRAMES = 360, 720, 12
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def pixel(video, frame, x, y):
    # yuv420p crops need even sizes and offsets: read a 2x2 block and keep its first pixel.
    x, y = x - x % 2, y - y % 2
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-vf",
                                   f"select=eq(n\\,{frame}),crop=2:2:{x}:{y}", "-frames:v", "1",
                                   "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    return tuple(raw[:3])


def blend(color, background=128):
    """The color a pixel of the translucent band takes over a flat gray background."""
    return tuple(demo_ribbon.BAND_OPACITY * channel + (1 - demo_ribbon.BAND_OPACITY) * background
                 for channel in color)


def close_to(actual, expected, tolerance=14):
    # yuv420p shares chroma between 2x2 pixels, so colors come back a few levels off.
    return all(abs(got - want) <= tolerance for got, want in zip(actual, expected))


class TileTests(unittest.TestCase):
    def test_tiles_cover_the_frame_with_even_equal_boxes(self):
        for width, height in ((882, 1762), (1920, 1080), (360, 720), (100, 70)):
            boxes = finish_demo.tile_boxes(width, height)
            sizes = {(box[2], box[3]) for box in boxes}
            self.assertEqual(len(sizes), 1)
            tile_width, tile_height = sizes.pop()
            self.assertEqual((tile_width % 2, tile_height % 2), (0, 0))
            for x, y, _, _ in boxes:
                self.assertTrue(x % 2 == 0 and y % 2 == 0 and x + tile_width <= width
                                and y + tile_height <= height)
            self.assertGreaterEqual(max(x for x, *_ in boxes) + tile_width, width - 1)
            self.assertGreaterEqual(max(y for _, y, *_ in boxes) + tile_height, height - 1)

    def test_fit_box_scales_down_either_orientation_and_stays_even(self):
        self.assertEqual(finish_demo.fit_box(1080, 2400), (450, 1000))
        self.assertEqual(finish_demo.fit_box(1920, 1080), (1760, 990))
        self.assertEqual(finish_demo.fit_box(2400, 1080), (1760, 792))
        self.assertEqual(finish_demo.fit_box(1280, 720), (1280, 720))
        self.assertEqual(finish_demo.fit_box(360, 720), (360, 720))
        self.assertEqual(finish_demo.fit_box(1080, 2400, None), (1080, 2400))
        for width, height, box in ((1081, 2401, (541, 999)), (7, 5, (3, 3)), (100, 1, (50, 50))):
            fitted_width, fitted_height = finish_demo.fit_box(width, height, box)
            self.assertEqual((fitted_width % 2, fitted_height % 2), (0, 0))
            self.assertLessEqual(fitted_width, max(2, box[0]))
            self.assertGreaterEqual(fitted_height, 2)

    def test_view_size_is_no_larger_than_the_delivery_box(self):
        self.assertEqual(finish_demo.view_size(1080, 2400), (450, 1000))
        self.assertEqual(finish_demo.view_size(450, 1000), (450, 1000))
        self.assertEqual(finish_demo.view_size(360, 720), (360, 720))

    def test_scales_before_the_ribbon_when_the_size_changes(self):
        graph = finish_demo.delivery_filter("mock", 540, 1200, "/f.ttf", 30,
                                            source_size=(1080, 2400))
        self.assertTrue(graph.startswith("[0:v]scale=540:1200:flags=lanczos[scaledvideo];"))
        self.assertIn("[scaledvideo][ribbon]overlay", graph)
        self.assertEqual(finish_demo.delivery_filter("none", 540, 1200, None, 30, "[1:v]",
                                                     "[reference]", source_size=(1080, 2400)),
                         "[1:v]scale=540:1200:flags=lanczos[scaledreference];"
                         "[scaledreference]format=yuv420p[reference]")
        self.assertEqual(finish_demo.delivery_filter("none", WIDTH, HEIGHT, None, 30,
                                                     source_size=(WIDTH, HEIGHT)),
                         "[0:v]format=yuv420p[video]")

    def test_no_ribbon_only_sets_the_pixel_format(self):
        self.assertEqual(finish_demo.delivery_filter("none", WIDTH, HEIGHT, None, 30),
                         "[0:v]format=yuv420p[video]")
        self.assertIn("text='MOCK'",
                      finish_demo.delivery_filter("mock", WIDTH, HEIGHT, "/f.ttf", 30))


@unittest.skipUnless(HAS_FFMPEG, "requires FFmpeg and FFprobe on PATH")
class FinishTests(unittest.TestCase):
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

    def finish(self, ribbon):
        output = self.root / f"{ribbon}.mp4"
        result = finish_demo.finish(self.source, output, ribbon, font_file=self.font)
        return output, result

    def test_output_keeps_size_frames_and_audio_and_reports_quality(self):
        output, result = self.finish("e2e")
        streams = subprocess.check_output(
            ["ffprobe", "-v", "error", "-count_frames", "-show_entries",
             "stream=codec_type,width,height,nb_read_frames", "-of", "csv=p=0", str(output)],
            text=True).split()
        self.assertIn(f"video,{WIDTH},{HEIGHT},{FRAMES}", streams)
        self.assertTrue(any(line.startswith("audio") for line in streams))
        self.assertGreaterEqual(result["ssim"], DELIVERY_MINIMUM_SSIM)

    def test_delivery_carries_the_provenance_mark_with_skill_and_ribbon_versions(self):
        for ribbon in ("mock", "none"):
            output, _ = self.finish(ribbon)
            comment = subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of",
                 "default=nw=1:nk=1", str(output)], text=True).strip()
            self.assertEqual(skill_version.parse_provenance(comment), {
                "skill": skill_version.installed_skill_version(), "ribbon": ribbon,
                "ribbon_version": str(demo_ribbon.RIBBON_VERSION)})

    def test_band_color_on_the_corner_and_the_rest_untouched(self):
        corner = round(min(WIDTH, HEIGHT) * demo_ribbon.CORNER_DISTANCE_RATIO)
        # A point on the band's axis (it runs down and to the right), past the label and
        # just inside the right edge, where the frame cuts the band.
        along = corner - 2
        on_band = (WIDTH - corner + along, corner + along)
        # The band is translucent: the gray background shows through it in a known blend.
        e2e_pixel = pixel(self.finish("e2e")[0], 5, *on_band)
        self.assertTrue(close_to(e2e_pixel, blend(demo_ribbon.RIBBON_STYLES["e2e"]["band"])),
                        e2e_pixel)
        self.assertFalse(close_to(e2e_pixel, demo_ribbon.RIBBON_STYLES["e2e"]["band"]), e2e_pixel)
        mock_style = demo_ribbon.RIBBON_STYLES["mock"]
        mock_pixel = pixel(self.finish("mock")[0], 5, *on_band)
        # Stripes alternate band and stripe colors, and a pixel near their edge mixes both.
        band_blend, stripe_blend = blend(mock_style["band"]), blend(mock_style["stripe"])
        self.assertTrue(all(min(low, high) - 14 <= got <= max(low, high) + 14
                            for got, low, high in zip(mock_pixel, band_blend, stripe_blend)),
                        mock_pixel)
        self.assertFalse(close_to(mock_pixel, mock_style["band"]), mock_pixel)
        plain = self.finish("none")[0]
        for video in (self.root / "mock.mp4", self.root / "e2e.mp4", plain):
            self.assertTrue(all(abs(channel - 128) < 8 for channel in pixel(video, 5, 20, HEIGHT - 20)))
        self.assertTrue(all(abs(channel - 128) < 8 for channel in pixel(plain, 5, *on_band)))

    def test_tall_source_is_scaled_to_the_delivery_box(self):
        wide = self.root / "wide.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=1080x2400:r=30", "-frames:v", "6", "-pix_fmt", "yuv420p",
                        "-c:v", "libx264", "-crf", "10", str(wide)], check=True)
        scaled, kept = self.root / "scaled.mp4", self.root / "kept.mp4"
        # testsrc2 is busier than any phone screen: this test checks the size, not the
        # quality threshold, so any SSIM passes.
        result = finish_demo.finish(wide, scaled, "e2e", font_file=self.font, minimum_ssim=0)
        self.assertEqual((result["width"], result["height"]), (450, 1000))
        self.assertEqual(finish_demo.video_stream(scaled)[:2], (450, 1000))
        finish_demo.finish(wide, kept, "none", minimum_ssim=0, box=None)
        self.assertEqual(finish_demo.video_stream(kept)[:2], (1080, 2400))
        self.assertLess(scaled.stat().st_size, kept.stat().st_size)

    def test_small_local_damage_fails_the_tile_check(self):
        # A cursor-sized smudge barely moves a full-frame score; its tile must catch it.
        damaged = self.root / "damaged.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.source), "-vf",
                        "drawbox=x=150:y=300:w=24:h=24:color=0x202020:t=fill",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "0", str(damaged)],
                       check=True)
        reference = finish_demo.delivery_filter("none", WIDTH, HEIGHT, None, 30,
                                                "[1:v]", "[reference]")
        self.assertLess(finish_demo.worst_tile_ssim(damaged, self.source, reference,
                                                    WIDTH, HEIGHT), DELIVERY_MINIMUM_SSIM)
        self.assertGreater(finish_demo.worst_tile_ssim(self.source, self.source, reference,
                                                       WIDTH, HEIGHT), 0.999)

    def test_measures_ssim_when_the_temporary_path_has_a_colon(self):
        # Windows temp paths carry a drive colon (C:/...), which FFmpeg reads as an
        # option separator unless it is escaped.
        colon_root = self.root / "C:drive"
        colon_root.mkdir()
        reference = finish_demo.delivery_filter("none", WIDTH, HEIGHT, None, 30,
                                                "[1:v]", "[reference]")
        previous = tempfile.tempdir
        tempfile.tempdir = str(colon_root)
        try:
            ssim = finish_demo.worst_tile_ssim(self.source, self.source, reference, WIDTH, HEIGHT)
        finally:
            tempfile.tempdir = previous
        self.assertGreater(ssim, 0.999)

    def run_script(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPTS / "finish_demo.py"), *map(str, arguments)],
                              capture_output=True, text=True)

    def test_refuses_to_overwrite_the_input(self):
        completed = self.run_script(self.source, self.source, "--ribbon", "mock")
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("new file", completed.stderr)

    def test_reports_when_nothing_fits_the_size_limit(self):
        output = self.root / "tiny.mp4"
        completed = self.run_script(self.source, output, "--ribbon", "none", "--max-mb", "0.0001",
                                    "--font", self.font)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("raise --max-mb", completed.stderr)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()

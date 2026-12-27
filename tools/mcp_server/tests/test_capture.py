import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from lasttour_mcp.capture import pixel_diff, run_and_capture


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "screens"

    def test_pixels_include_alpha_and_handle_dimensions(self):
        a, b = self.root / "a.png", self.root / "b.png"
        image = Image.new("RGBA", (2, 2), "red")
        image.save(a)
        self.assertTrue(pixel_diff(a, a).identical)
        image.putpixel((0, 0), (255, 0, 0, 0))
        image.putpixel((1, 0), (0, 0, 255, 255))
        image.save(b)
        diff = pixel_diff(a, b)
        self.assertEqual((diff.changed_pixels, diff.changed_fraction), (2, 0.5))
        image.resize((2, 3)).save(b)
        diff = pixel_diff(a, b)
        self.assertFalse(diff.identical)
        self.assertIsNone(diff.changed_pixels)

    @patch("lasttour_mcp.capture.subprocess.run")
    def test_capture_and_compare(self, run):
        def render(command, **kwargs):
            self.assertIn("res://tools/capture_scenes.gd", command)
            captures = Path(kwargs["env"]["XDG_DATA_HOME"]) / "codex_scene_captures"
            captures.mkdir()
            for name in ("day_exploration", "night_td", "ending_ceremony", "ending_outcome"):
                color = "white" if name == "night_td" else "black"
                Image.new("RGB", (2, 2), color).save(captures / f"{name}.png")
            return subprocess.CompletedProcess(command, 0, b"", b"")

        run.side_effect = render
        baseline = self.root / "reference.png"
        Image.new("RGB", (2, 2), "black").save(baseline)
        result = run_and_capture(self.root, self.output, reference=baseline)
        self.assertFalse(result.passed)
        self.assertEqual(result.diff.changed_pixels, 4)
        self.assertEqual(len(result.screenshots), 4)
        self.assertTrue((self.output / result.screenshots["night_td"]).is_file())

    @patch("lasttour_mcp.capture.subprocess.run")
    def test_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired("godot", 2, stderr=b"hung")
        result = run_and_capture(self.root, self.output, timeout_seconds=2)
        self.assertEqual(run.call_args.kwargs["timeout"], 2)
        self.assertTrue(result.timed_out)
        self.assertFalse(result.passed)
        self.assertIsNone(result.exit_code)
        self.assertEqual(result.stderr, "hung")

    @patch("lasttour_mcp.capture.subprocess.run")
    def test_nonzero_exit_and_script_errors(self, run):
        run.return_value = subprocess.CompletedProcess([], 2, b"", b"SCRIPT ERROR: bad scene")
        result = run_and_capture(self.root, self.output)
        self.assertFalse(result.passed)
        self.assertEqual(result.exit_code, 2)
        self.assertIn("SCRIPT ERROR: bad scene", result.errors)

    @patch("lasttour_mcp.capture.subprocess.run")
    def test_headless_only_passes_when_requested(self, run):
        log = b"""CAPTURE_SKIPPED headless
SCENE_LOADED main_day_exploration
SCENE_LOADED night_td
SCENE_LOADED ending_ceremony
SCENE_LOADED ending_outcome
"""
        run.return_value = subprocess.CompletedProcess([], 0, log, b"")
        self.assertFalse(run_and_capture(self.root, self.output).passed)
        result = run_and_capture(self.root, self.output, headless=True)
        self.assertTrue(result.passed)
        self.assertTrue(result.capture_skipped)
        self.assertEqual(result.screenshots, {})

    @patch("lasttour_mcp.capture.subprocess.run")
    def test_stale_files_do_not_count(self, run):
        stale = self.output / "codex_scene_captures"
        stale.mkdir(parents=True)
        Image.new("RGB", (1, 1)).save(stale / "night_td.png")
        run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
        result = run_and_capture(self.root, self.output)
        self.assertFalse(result.passed)
        self.assertEqual(result.screenshots, {})
        self.assertIn("Missing capture: night_td", result.errors)

"""Bounded Godot runner and exact decoded-pixel comparisons."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Literal, get_args

from PIL import Image, ImageChops
from pydantic import BaseModel, Field

Frame = Literal["day_exploration", "night_td", "ending_ceremony", "ending_outcome"]
DEFAULT_FRAME: Frame = "night_td"

# The GDScript uses a different label for its headless day load.
_LOAD_NAMES = {"main_day_exploration", "night_td", "ending_ceremony", "ending_outcome"}


class PixelDiff(BaseModel):
    identical: bool
    actual_size: tuple[int, int]
    reference_size: tuple[int, int]
    changed_pixels: int | None
    changed_fraction: float | None


def pixel_diff(actual: Path, reference: Path) -> PixelDiff:
    """Compare 8-bit RGBA channels exactly. Unequal dimensions are incomparable."""
    with Image.open(actual, formats=["PNG"]) as a, Image.open(reference, formats=["PNG"]) as b:
        if a.size != b.size:
            return PixelDiff(
                identical=False, actual_size=a.size, reference_size=b.size,
                changed_pixels=None, changed_fraction=None,
            )
        diff = ImageChops.difference(a.convert("RGBA"), b.convert("RGBA"))
        red, green, blue, alpha = diff.split()
        maximum = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
        total = a.width * a.height
        changed = total - maximum.histogram()[0]
        return PixelDiff(
            identical=changed == 0, actual_size=a.size, reference_size=b.size,
            changed_pixels=changed, changed_fraction=changed / total,
        )


class CaptureResult(BaseModel):
    passed: bool = False
    timed_out: bool = False
    exit_code: int | None = None
    stderr: str = ""
    errors: list[str] = Field(default_factory=list)
    capture_skipped: bool = False
    loaded_scenes: list[str] = Field(default_factory=list)
    screenshots: dict[Frame, str] = Field(default_factory=dict)
    diff: PixelDiff | None = None


def _tail(log: bytes | None) -> str:
    return (log or b"")[-8192:].decode("utf-8", errors="replace")


def _collect_images(storage: Path, output: Path, result: CaptureResult) -> None:
    # Only accept files created under this run's user:// directory.
    run = Path(mkdtemp(dir=output, prefix="run-"))
    for name in get_args(Frame):
        source = next(storage.glob(f"**/codex_scene_captures/{name}.png"), None)
        if source is None:
            result.errors.append(f"Missing capture: {name}")
            continue
        try:
            with Image.open(source, formats=["PNG"]) as image:
                image.load()
            target = source.rename(run / source.name)
            result.screenshots[name] = target.relative_to(output).as_posix()
        except (OSError, SyntaxError) as exc:
            result.errors.append(f"{name}: {exc}")


def run_and_capture(
    project: Path,
    output: Path,
    *,
    godot: str = "godot",
    timeout_seconds: float = 90,
    headless: bool = False,
    reference: Path | None = None,
    frame: Frame = DEFAULT_FRAME,
) -> CaptureResult:
    """Run capture_scenes.gd in isolated Linux user storage and retain fresh PNGs."""
    if not 0 < timeout_seconds <= 600:
        raise ValueError("timeout_seconds must be in (0, 600]")
    if headless and reference is not None:
        raise ValueError("Headless scene loads cannot compare screenshots")
    if frame not in get_args(Frame):
        raise ValueError("Unknown frame")
    command = [
        godot, "--path", str(project.resolve()), "--audio-driver", "Dummy",
        "--fixed-fps", "60", "--script", "res://tools/capture_scenes.gd",
    ]
    if headless:
        command.append("--headless")

    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as storage:
        env = {**os.environ, "XDG_DATA_HOME": storage}
        env.pop("OPENAI_API_KEY", None)
        try:
            proc = subprocess.run(
                command, capture_output=True, timeout=timeout_seconds, env=env, check=False
            )
        except subprocess.TimeoutExpired as exc:
            return CaptureResult(timed_out=True, stderr=_tail(exc.stderr), errors=["Godot timed out"])
        except OSError as exc:
            return CaptureResult(errors=[str(exc)])

        result = CaptureResult(
            exit_code=proc.returncode, stderr=_tail(proc.stderr),
            capture_skipped=b"CAPTURE_SKIPPED" in proc.stdout,
        )
        result.errors = [
            line[:512] for line in proc.stderr.decode("utf-8", errors="replace").splitlines()
            if "ERROR:" in line
        ][:30]
        if proc.returncode:
            result.errors.append(f"Godot exited with code {proc.returncode}")
        if headless:
            result.loaded_scenes = [
                line.removeprefix("SCENE_LOADED ").strip()
                for line in proc.stdout.decode("utf-8", errors="replace").splitlines()
                if line.startswith("SCENE_LOADED ")
            ]
            if not result.capture_skipped or set(result.loaded_scenes) != _LOAD_NAMES:
                result.errors.append("Incomplete headless scene load")
        elif result.capture_skipped:
            result.errors.append("Rendering unavailable. Use a display or Xvfb")
        elif proc.returncode == 0:
            _collect_images(Path(storage), output, result)
            if reference is not None and frame in result.screenshots:
                try:
                    result.diff = pixel_diff(output / result.screenshots[frame], reference)
                except (OSError, SyntaxError) as exc:
                    result.errors.append(f"Comparison failed: {exc}")

        result.passed = not result.errors and (result.diff is None or result.diff.identical)
        return result

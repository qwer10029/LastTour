"""FastMCP stdio entrypoint. Tool callers cannot supply commands or provider URLs."""

import asyncio
import os
from pathlib import Path
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from PIL import Image
from pydantic import Field

from . import capture, judge, scene, validation, vlm

_REPO = Path(__file__).resolve().parents[3]
PROJECT = Path(os.environ.get("LASTTOUR_PROJECT", _REPO / "game")).resolve()
CAPTURES = Path(
    os.environ.get("LASTTOUR_CAPTURES", PROJECT.parent / "tools/mcp_server/captures")
).resolve()
GODOT = os.environ.get("GODOT_BIN", "godot")
mcp = FastMCP("LastTour")


def _file(root: Path, name: str, extensions: tuple[str, ...]) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in extensions or not path.is_file():
        raise ValueError(f"Expected an existing {' or '.join(extensions)} file under {root}")
    return path


@mcp.tool()
def inspect_scene_tree(path: str) -> scene.SceneTree:
    """Read a project-relative or res:// .tscn/.tres file without Godot.

    Return root-relative node paths and parents, instances, attached scripts,
    resource declarations and local overrides as unevaluated Godot expressions.
    """
    source = _file(PROJECT, path.removeprefix("res://"), (".tscn", ".tres"))
    return scene.inspect_scene_tree(source)


@mcp.tool()
def validate_project_data() -> validation.ValidationResult:
    """Check game data offline. Return the validator name, file count and per-file issues."""
    return validation.validate_project_data(PROJECT)


@mcp.tool()
async def run_and_capture(
    timeout_seconds: Annotated[float, Field(gt=0, le=600)] = 90,
    headless: bool = False,
    reference: str | None = None,
    frame: capture.Frame = capture.DEFAULT_FRAME,
) -> capture.CaptureResult:
    """Run the four Godot capture scenes and return PNG paths, exit status and stderr.

    Set headless for load-only checks without images. To compare one rendered
    frame exactly, supply a reference PNG path relative to the capture directory.
    """
    baseline = _file(CAPTURES, reference, (".png",)) if reference is not None else None
    return await asyncio.to_thread(
        capture.run_and_capture, PROJECT, CAPTURES, godot=GODOT,
        timeout_seconds=timeout_seconds, headless=headless, reference=baseline, frame=frame,
    )


@mcp.tool()
async def judge_screenshot(screenshot: str) -> judge.Verdict:
    """Send one capture-relative PNG to the configured VLM for a strict visual verdict.

    Check black frames, clipping, UI overlap and text readability. Invalid responses
    are tool errors. A valid failure includes severity and actionable defects.
    """
    path = _file(CAPTURES, screenshot, (".png",))
    with Image.open(path, formats=["PNG"]) as png:
        png.verify()
    return await asyncio.to_thread(judge.judge_screenshot, path.read_bytes(), vlm.review_png)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

# LastTour inspection tools v2

This Python package provides four typed tools over FastMCP stdio. It runs the
existing [Godot capture script](../../game/tools/capture_scenes.gd) directly.
The separate [X11 automation helper](../x11_automation.py) remains available
for interactive key, click and desktop screenshot workflows. This checkout
has no combined Python launcher or VLM client, so v2 supplies the process
runner and an injectable OpenAI-compatible reviewer.

## Install and run

From the repository root, use Python 3.10 or newer.

```sh
python -m venv tools/mcp_server/.venv
. tools/mcp_server/.venv/bin/activate
python -m pip install -e tools/mcp_server
(cd tools/mcp_server && python -m unittest discover -s tests -v)
```

After installation the tests run offline without Godot, a display, an MCP
connection or an API key. To start the server, configure an MCP client to
launch the absolute path to `tools/mcp_server/.venv/bin/lasttour-mcp` with
no arguments. The equivalent command in the activated environment is
`python -m lasttour_mcp.server`. It waits for MCP messages on stdin.

| Server environment variable | Default or purpose |
| --- | --- |
| `LASTTOUR_PROJECT` | Absolute directory containing `project.godot`. Defaults to this checkout's `game/` for editable installs. Set it explicitly for wheel installs. |
| `LASTTOUR_CAPTURES` | PNG and reference directory. Defaults to `tools/mcp_server/captures/` alongside the project. |
| `GODOT_BIN` | `godot` on PATH, or an absolute executable path. Use Godot 4.6 for this project. |
| `OPENAI_API_KEY` | Required only for live screenshot review. Supply via the server environment. |
| `OPENAI_BASE_URL`, `OPENAI_MODEL` | Default to `https://api.openai.com/v1` and `gpt-4o-mini`. The model must support images and strict JSON Schema via Chat Completions. |

Launch only against trusted projects. Godot executes their scripts. Tool
arguments cannot override the executable, project root or model endpoint.
Only `judge_screenshot` sends image data to a provider.

## Tool contracts

FastMCP publishes input and output schemas and returns JSON in
`structuredContent`. Check MCP errors before reading the result. Bad
arguments, unreadable scene files and invalid model replies are tool errors.
Validation failures, capture failures and visual defects are ordinary results
with `passed: false`.

| Tool | Example arguments | Result |
| --- | --- | --- |
| `inspect_scene_tree` | `{"path":"res://scenes/menu/main_menu.tscn"}` | Flat `nodes` with root-relative `path` and `parent`, type, instance, script and properties. Also returns external paths, subresources and the main resource for a `.tres`. |
| `validate_project_data` | `{}` | `passed`, validator name, file count and issues with project-relative paths. |
| `run_and_capture` | `{"timeout_seconds":90,"frame":"night_td","reference":"baselines/night_td.png"}` | Exit code, timeout status, stderr tail, errors, skipped flag, headless scene names, PNG path map and optional diff. Use `{}` for a first render. |
| `judge_screenshot` | `{"screenshot":"run-abc/night_td.png"}` | Pass the actual path from `screenshots.night_td`. Returns a validated verdict for that image. |

The scene reader accepts project-relative paths or `res://`. The scene root
is `.` with a null parent. Child paths such as `Overlay/TitleLabel` can be
joined to their parents without relying on unique names. Properties are the
serialized local assignments, including multiline Godot expressions.
The reader resolves external script and instance IDs but does not execute
GDScript, expand inherited scenes or infer runtime defaults.

No standalone data validator is present. The integrity check parses
`data/**/*.json`, requires nonempty objects, verifies dialogue entry points
and checks the loot fallback item. To integrate a future validator, pass a
callable taking the project directory and returning `ValidationResult` as
the `validator` argument of `validation.validate_project_data` in the server.

### Capture in Linux CI

Import assets after checkout or asset changes with
`godot --headless --path game --import` from the repository root.

* With no display, call `run_and_capture({"headless":true})`. The existing
  script loads four scenes and skips rendering. A successful result has
  `capture_skipped: true` and an empty screenshot map. References are invalid
  in this mode.
* For images, run the server under a real display or a virtual one with
  OpenGL support, for example `xvfb-run -a lasttour-mcp`. Leave `headless`
  false. Each run uses a temporary Linux `XDG_DATA_HOME` for Godot's
  `user://` and keeps fresh 1280×720 PNGs in a unique capture subdirectory.
  Archive the required files before cleaning up CI artifacts.
* The script always captures `day_exploration`, `night_td`, `ending_ceremony`
  and `ending_outcome`. The optional `frame` selects which one to compare
  against `reference` and defaults to `night_td`. Both the reference and
  judge input must be PNGs under the capture directory.
* The timeout is in seconds, greater than zero and at most 600. Timeout or
  launch failure gives a null exit code. The runner retains the last 8 KiB
  of stderr and extracts up to 30 error lines. Script errors and missing
  captures fail a render even when Godot exits with zero.
* Pixel comparison counts each changed RGBA pixel once and reports a fraction
  from 0 to 1. Any difference fails the comparison. Unequal dimensions report
  both sizes and null counts. Pin engine, renderer, fonts and scene state
  before using exact equality as a gate. Fixed FPS alone cannot remove
  randomness or animation differences. In two Godot 4.6.3 runs the night
  and ending images matched exactly while `day_exploration` varied. Use
  load checks or visual review for daytime until its state is controlled.

### Visual verdict

```json
{
  "passed": false,
  "severity": "high",
  "defects": [{
    "category": "ui_overlap",
    "location": "upper-right HUD",
    "description": "The timer covers the fuel count.",
    "suggested_fix": "Place the timer in its own layout row."
  }]
}
```

Categories are `black_frame`, `clipping`, `ui_overlap`, `text_readability` and
`other`. A pass requires severity `none` and an empty defect list. A failure
requires at least one defect and severity `low`, `medium`, `high` or `critical`.
The provider receives the schema generated from the same Pydantic model
used for local validation. Extra fields, coerced booleans, empty details
and contradictory results are rejected.

## Why separate these checks?

A GUI Computer Use session can explore input, focus, transitions and
unexpected paths. It depends on window placement and timing, and a screenshot
alone cannot identify a missing script binding or an invalid dialogue ID.
Static checks identify these issues before launching Godot. Load checks can
run on a worker without graphics. Rendered comparisons give CI a reproducible
measurement for stable scenes, but a changed pixel cannot explain whether
a label is illegible. A separate model call can describe the defect and
suggest a fix. Its judgment can vary and incurs network cost, so CI can
reserve it for selected images and retain the PNGs for human review.

Only `lasttour_mcp/server.py` imports MCP. The parser, integrity checks,
pixel comparison and verdict validation are callable directly from Python.
The process runner lives in `capture.py`, and `vlm.py` isolates HTTP from
the injectable reviewer in `judge.py`. The tests exercise both boundaries
using fixtures and mocks.

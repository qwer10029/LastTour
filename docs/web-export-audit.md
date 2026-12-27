# End Journey · single-threaded Godot 4 Web export audit

**Verdict — add a Web preset before building.** The renderer and shader already
fit WebGL 2.0. The highest runtime risks are an unbounded scene-loading loop,
missing Chinese glyphs and unreliable save recovery. Verify all three before
release.

Static inspection of revision `40f8d00` covered `game/project.godot`,
`game/export_presets.cfg`, 91 runtime GDScripts, 16 scenes, 25 JSON files,
the shader and tracked asset import settings. Paths below are repository-relative.
No export or browser test was run. Runtime risks below are predictions from
the code, and all fixes are proposed changes.

## Export configuration

| Priority | Evidence | Action |
| --- | --- | --- |
| Build blocker | `game/export_presets.cfg:1-11` defines only Windows Desktop with an EXE output. There is no Web target for the export command. | Install export templates matching the Godot 4.6 editor build. Add a separate **Web** preset, disable **Thread Support** (`variant/thread_support=false`), leave extensions disabled and export to `index.html` outside `game/`. Start with all resources to cover dynamic loads. |
| Compatible | `game/project.godot:13-15,60-69` starts `game/scenes/menu/main_menu.tscn` and sets the default and mobile rendering methods to `gl_compatibility`. The D3D12 driver override is Windows-specific. Jolt is a 3D physics setting in this 2D game. | Keep Compatibility and require WebGL 2.0. No renderer or physics migration is indicated. |
| Compatible | `game/shaders/bottom_fade.gdshader:1-10`, loaded by `game/scripts/menu/opening_prologue.gd:48-54`, uses a `canvas_item` fragment, UV, alpha blending and one float uniform. No Forward+, Mobile-only, compute or RenderingDevice dependency surfaced. | Keep the shader in the package. Check the dark gradient behind the prologue text. |
| Compatible | `game/project.godot:18-27` registers eight GDScript autoloads. No C# source, .NET project, GDExtension, native library, explicit Thread, WorkerThreadPool or threaded scene group was found. | Use standard Web templates. Keep Python, capture and baking tools offline. The scene loaders below need separate review. |

## High-priority runtime risks

### Scene transitions can wait indefinitely

- `game/scripts/menu/day_night_loading.gd:52,189-232` starts a threaded
  request in `_ready()`, retries if it did not start, then polls even if the
  retry failed. It compares the request's `Error` with a status enum. The loop
  exits on loaded or failed and misses `THREAD_LOAD_INVALID_RESOURCE`.
- `game/scripts/menu/run_loading.gd:222-249` already returns on request
  failure, but its poll loop also misses invalid status. Both loops yield
  frames. A single-threaded build can still execute loading synchronously,
  so these calls alone do not establish a hang.

**Fix.** On `OS.has_feature("web")` with threading disabled, skip the early
request as well as both poll loops. Draw the loading page first, yield a
frame, then load and check the target as a `PackedScene` or use the existing
direct scene handoff. Preserve the night sprite warmup and the tutorial
target. `game/scripts/autoload/game_manager.gd:182-210,464-475` already
supports both preloaded and direct transitions. Check scene-change errors
and return to a usable menu if the resource is missing. On the threaded
path, test the request against `OK`, handle invalid and failed statuses and
bound the wait.

### Chinese UI may be unreadable

No font file is tracked under `game/`. `game/scripts/menu/opening_prologue.gd:92`,
`game/scripts/night_td/night_td_field.gd:47`, `game/scripts/ui/hud_theme.gd:442`
and `game/scripts/day_topdown_render.gd:1761` use `ThemeDB.fallback_font`.
Browser system font access and glyph coverage vary. Missing glyphs could hide
menu choices, story text and map labels.

**Fix.** Bundle a licensed Simplified Chinese font with punctuation and the
menu symbols, or supply a symbol fallback. Set the project theme font and
use the same font for manual drawing and the prologue FontVariation. Check
`继续游戏`, `出口`, S-09 dialogue, `⚙` and `◈` in a browser without local CJK
fonts. If subsetting, include strings from JSON as well as scripts and scenes.

### Save success and persistence can diverge

| File | Finding |
| --- | --- |
| `game/scripts/autoload/save_manager.gd:29-60` | Writes `user://run_save.json`, reports success after closing the file and deletes via DirAccess. Open failure is handled, but closing does not confirm IndexedDB persistence. |
| `game/scripts/autoload/meta_manager.gd:67-84` | A failed open of `user://meta.json` silently drops progress such as encounter unlocks. |
| `game/scripts/autoload/settings_manager.gd:20-55` | Ignores the result of saving `user://settings.cfg` and writes on slider changes. |
| `game/scripts/menu/main_menu.gd:82-108`, `game/scripts/day_exploration.gd:60-66` | Continue is enabled by file existence. If loading returns an empty dictionary, exploration starts a fresh run. A damaged or old save can look like lost progress. |

**Fix.** Keep `user://`. Check `OS.is_userfs_persistent()` on Web and warn
when storage is temporary. Treat this check as advisory because private
browsing, embedding policies and storage eviction can affect IndexedDB.
Check write and save errors, debounce settings writes, and show a recoverable
error for invalid saves before leaving the menu. Save at explicit checkpoints
while the page is open. Verify reload, deletion and a second browser session
on the same origin, plus a storage-denied run.

## Packaging, startup and memory

**Runtime data.** All 25 files under `game/data/` parsed as JSON. Several
readers use `FileAccess` with paths resolved at runtime. A scene-dependency
export can miss these. The empty include filter in the Windows preset alone
does not prove a missing file. Keep all resources for the first Web build,
ensure raw `*.json` is included if filtering, and verify reads from the
exported pack. For example, check for eight starting parts and the 31-event
demo wave. Built-in fallbacks can hide omissions.

| Reader | Data to verify |
| --- | --- |
| `game/scripts/autoload/game_manager.gd:256`, `game/scripts/items/item_defs.gd:81`, `game/scripts/items/player_survival.gd:13` | `game/data/run_config.json`, `game/data/item_defs.json`, `game/data/survival_config.json` |
| `game/scripts/autoload/story_data.gd:18-20`, `game/scripts/story/npc_dialogue_runner.gd:363-367` | `game/data/stories.json` and its seven dialogue paths, including `game/data/dialogues/sentinel_s09.json` |
| `game/scripts/night_td/night_td_defs.gd:216-236`, `game/scripts/night_td/night_td_wave_design.gd:17-34` | `game/data/night_td/tower_defs.json`, `game/data/night_td/enemy_defs.json` and dynamically selected plans such as `game/data/night_td/waves/night_wave_demo.json` |

Treat packaged `res://` as read-only. The wave writer in
`game/scripts/night_td/night_td_wave_design.gd:169-175` accepts any path.
No runtime caller was found. Restrict future player-authored exports to
`user://` or an explicit browser download. Keep
`game/tools/bake_night_td_sprites.gd` as a pre-export step.

**Asset inventory.** Tracked source files under `game/assets/` total
71.12 MiB. These numbers exclude repository-level reference art. Measure
the exported PCK, compressed transfer and browser memory separately.

| Source | Risk and concrete fix |
| --- | --- |
| 102 PNGs, 54.70 MiB on disk | PNGs are compressed. Decoding all at once to RGBA8 would take about 302.23 MiB before mipmaps or copies. Actual peak usage depends on which textures stay resident. The largest dimensions are 1536 × 1024, or 6 MiB per RGBA8 image, including `game/assets/prologue/startpicture2.png` and `game/assets/ui/tutorial/prepare_for_night.png`. Load slides on demand, release old textures and test smaller Web imports at the target viewport. |
| `game/assets/prologue/startpicture1-backup.png`, `game/assets/prologue/startpicture2-backup.png`, `game/assets/prologue/startpicture3-backup.png`, `game/assets/prologue/startpicture4-backup.png` | These imported backups total 7.23 MiB of source data. `game/scripts/opening_prologue_defs.gd:8-32` references only the regular slides. Exclude `assets/prologue/*-backup.png` in the Web preset and verify the package contents. |
| Seven WAVs, 13.58 MiB of PCM, plus four MP3s, 2.83 MiB | `game/assets/music/menu_main.wav`, `game/assets/music/opening_prologue.wav` and `game/assets/music/final_choice.wav` are each 2.69 MiB, stereo 16-bit at 22,050 Hz. All seven WAV import sidecars, including `game/assets/music/menu_main.wav.import`, set `compress/mode=2`. Measure imported sizes before transcoding. Avoid packing duplicate raw WAVs. Trim unused cues or compare compressed loops if the download is too large. |

**Main-thread cost.** `game/scripts/menu/run_loading.gd:195-211` calls
`game/scripts/menu/run_bootstrap.gd` to preload art and synchronously generate
a 24 × 18 map through `game/scripts/world_map_data.gd:45`. A progress callback
cannot repaint mid-call. Split long work into batches with frame yields.
`game/scripts/art_asset_loader.gd:224-461` and
`game/scripts/items/item_icon_factory.gd:188-295` read textures and visit
pixels on the CPU. Precompute alpha and scaled icons offline. Preserve the
18 baked sprites loaded by `game/scripts/night_td/night_td_sprites.gd:85-118`,
including `game/assets/sprites/night_td/baked/tower_cannon.png` for the
sniper. Missing bakes can trigger expensive runtime processing. Profile
`game/scripts/night_td/night_td_controller.gd:726-769,1484-1495` during
heavy waves before adjusting the existing flow-field rebuild cooldown.

## Browser audio, fullscreen and input

- **Audio unlock.** `game/scripts/menu/main_menu.gd:19-21` requests
  `day_exploration` in `_ready()` before a gesture. Browsers can suspend
  audio. Start or resume playback on the first click or key and verify an
  audible loop. `game/scripts/autoload/music_manager.gd:125-156,211-241`
  crossfades two players and tries globalized disk paths before its imported
  resource fallback. Prefer `ResourceLoader.load(path)` on Web. Keep the Web
  Sample playback default initially and test MP3/WAV loops, stingers, fades,
  Master and Music mute. No custom audio effects or microphone input surfaced.
- **Fullscreen.** `game/scripts/autoload/settings_manager.gd:15-18,38-41,75-77`
  reapplies the saved window mode at startup. Browsers can reject fullscreen
  outside a gesture. Request it directly from the toggle in
  `game/scripts/ui/settings_overlay.gd:223-228`, permit fullscreen on the
  hosting iframe and resync the checkbox after rejection or Escape.
- **Input and resizing.** `game/scripts/main.gd:819-843` binds movement,
  interaction, backpack and night entry to keys. Focus the canvas on user
  input, prevent page scrolling while playing and advertise P for pause
  because Escape can leave fullscreen. `game/project.godot:31-32` uses
  canvas-item stretching with expand. `game/scenes/menu/main_menu.tscn`
  reserves 200 logical pixels above five 58-pixel buttons with four 24-pixel
  gaps. Test the resulting 586-pixel minimum against short embedded layouts
  and reduce offsets or spacing when needed.

## Verification after changes

With a preset named `Web` and matching templates installed, run from the
repository root in a disposable checkout.

```sh
mkdir -p build/web
godot --headless --path game --import
godot --headless --path game --export-release Web ../build/web/index.html
```

1. Serve all generated files together over HTTPS or localhost with
   `application/wasm` for WASM. Test on a host without cross-origin isolation.
   A single-threaded build should run without SharedArrayBuffer or COOP/COEP.
2. In Chromium and Firefox, cold-load the menu, unlock audio, resize, toggle
   fullscreen, read the prologue and complete the tutorial. Check the console
   for missing resources, shader errors and invalid load requests.
3. Start a run, open the S-09 dialogue, enter night defense and return to day.
   Verify sprites, HUD text and input after each transition. Repeat with a
   heavy raid and record the longest frame and peak memory.
4. Save, reload, Continue, confirm the paused state and check retained journal
   and settings. Repeat with storage blocked to verify a visible warning.

See the Godot 4.6 guides on [Web export](https://docs.godotengine.org/en/4.6/tutorials/export/exporting_for_web.html)
and [export resource filters](https://docs.godotengine.org/en/4.6/tutorials/export/exporting_projects.html).

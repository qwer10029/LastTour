# LastTour · 终末旅行

Single-player 2D survival and tower defense (TD). Use Godot **4.6.x**, GDScript and GL Compatibility. Run commands from the repository root. Godot's `res://` starts at `game/`. Check `godot --version` first.

## Repository map and runtime flow

- `game/project.godot` declares the entry scene and eight autoloads. `game/scenes/` supplies node trees. Most behavior and much of the UI live in `game/scripts/`. Short script paths below start there.
- `autoload/game_manager.gd` routes `res://scenes/menu/main_menu.tscn` through prologue → difficulty → squad → run loading → `res://scenes/day_exploration.tscn`. `menu/run_bootstrap.gd` prepares textures and the first map. `RunTransition` covers scene changes. Continue loads a save and pauses. `tutorial/` has a fixed map and its own progression.
- `day_exploration.gd` extends `main.gd`. The base registers input in `_ensure_input_actions()`, coordinates driving, interiors, HUD, saves and endings. `world_map_data.gd` owns generation and serialized cells. `systems/foot_movement.gd` handles collision. `day_topdown_render.gd`, `minimap_view.gd` and `ui/` draw the world, both maps and overlays.
- `systems/time_system.gd` emits `night_setup_started`. Day exports `RunState` through `GameManager` to `res://scenes/night_td/night_td_standalone.tscn`. Its `night_td/night_td_root.gd` instantiates `night_td.tscn`. Controller, field and HUD split simulation, grid/input and controls. `session_finished` returns a result to `GameManager.apply_night_result_and_continue()`. The capture tool uses `res://scenes/main.tscn`, which embeds TD via `systems/night_defense_system.gd`.
- `game/assets/` and `game/shaders/` ship with the project. Root `assets/` holds references and originals. `docs/`, `game/docs/`, `最终游戏报告.md`, `ideas/` and `剧情/` contain design and writing history. Check current loaders and tests before following old plans.

## Edit data at its source

Loaders read `game/data/` with `FileAccess` and `JSON.parse_string`. Restart after edits to clear static caches. Missing files can silently disable content or activate defaults.

| Files | Runtime contract |
| --- | --- |
| `run_config.json`, `survival_config.json` | GameManager reads difficulty names, squad dictionaries and starting items (defaults → squad overrides → difficulty adjustments). `items/player_survival.gd` reads stamina maximum and decay. |
| `item_defs.json`, `armory_sites.json` | `items/item_defs.gd` reads ID-keyed items, building loot arrays, repair and crafting costs. `armory_site_data.gd` uses string layer keys, site records and a blueprint pool. `blueprint:armory` rolls a specific `blueprint:<id>` at pickup. |
| `stories.json`, `dialogues/*.json`, `journal_encounters.json` | StoryData indexes `stories[]` by `story_id`. `story/story_controller.gd` delegates each `dialogue_path` to `story/npc_dialogue_runner.gd`. Follow `start_node` through keyed `nodes`, `next`, options, conditions and actions. Resolve item aliases and journal mappings. JournalData indexes encounters and merges truth requirements. Keep `required_for_truth` (encounters) and `required_stories_for_truth` (stories) synchronized across files. |
| `night_td/` | NightTdDefs reads `towers` and `enemies` dictionaries in `tower_defs.json` and `enemy_defs.json`. `energy.json` sets reactor and danger weights. NightTdUpgrades applies item deltas from `tower_upgrades.json`. BlueprintCatalog reads roster, effects and weights from `blueprint_catalog.json`. Ignore `blueprint_catalog_draft.json` at runtime. |
| `night_td/waves/*.json` | NightTdWavePlan loads `waves[].entries[]`. NightTdWaveScheduler expands enemy ID, count, interval, delay, speed and `spawn_side`. Normal plans change on days 3 and 6. Tutorial and Thunder supply overrides. |

## Verify safely

After pulling assets or on first use, import before launching with `godot --path game`. Example Linux checks use a fresh writable profile per invocation because scripts can overwrite saves.

```sh
godot --headless --path game --import
XDG_DATA_HOME="$(mktemp -d)" godot --headless --path game --script res://tools/run_state_carry_checks.gd
XDG_DATA_HOME="$(mktemp -d)" godot --headless --path game --script res://tools/capture_scenes.gd
```

- Choose targeted `game/tools/*_checks.gd` scripts. Require exit 0, the expected `_OK` or `PASS`, and clean error logs. `td_feature_checks.gd` can print success after a script error. Headless capture prints `CAPTURE_SKIPPED` and four `SCENE_LOADED` lines. For PNGs, remove `--headless` on a rendering display. Inspect fresh files under `user://codex_scene_captures/`.
- Root `tools/x11_automation.py` drives an already focused window on an isolated X11 `DISPLAY` via Python 3, libX11 and libXtst. For example, `python3 tools/x11_automation.py --key b --sleep 0.3`. All key taps precede all absolute left clicks (`--click X Y`), then one sleep. Optional `--screenshot PATH` calls `xwd -root` on the **whole display** and attempts PNG conversion. It asserts nothing. See the [audit](docs/audit-and-roadmap.md) for the decoder defect.

## Conventions and do-not-break rules

- Use UTF-8, LF, tabs in GDScript, typed signatures, `snake_case` files/functions/signals, `_private_helpers`, `PascalCase` classes/nodes and `UPPER_SNAKE_CASE` constants. Preserve Chinese UI copy, signal signatures, `$` paths and `%` unique names. Keep MusicManager before SettingsManager and JournalData before StoryData in autoload order.
- Keep `RunState` serializable and node-free. Round-trip new fields through `main.gd` and `run_state.gd`, including `layer_extra`. Apply `final_backpack_dict` once. Preserve IDs and formats under `user://` for SaveManager (`run_save.json` v2), MetaManager (`meta.json` v1) and SettingsManager (`settings.cfg`). Keep run journal counts separate from terminal archive progress. A Thunder kill can win a partial defense if the vehicle survives.
- Preserve reachable doors and loot, collected spawn keys and hidden caches under either fog setting. Stop stamina drain during covers and frozen clocks. Closing menus must respect terminal freezes. Keep normal TD selection empty initially, tutorial preselection and the 450 ms placement guard.
- Preserve software rendering, cached textures and fallbacks. Keep tracked `.uid` and `.import` sidecars paired with sources. Never commit `.godot/`, profiles or exports. Python tools in `game/tools/` process assets. Run them only for intended asset changes. Use `--script res://tools/bake_night_td_sprites.gd -- --verify` for comparison only. Omitting `--verify` writes sprites.

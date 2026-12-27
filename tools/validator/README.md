# LastTour game data validator

Run from the repository root with Python 3.9 or later. The CLI uses only the
standard library, reads the checkout without starting Godot, and needs no network
access. Tests modify temporary copies of the data.

```sh
python3 tools/validator/validate_data.py
python3 tools/validator/validate_data.py --json
python3 -m unittest discover -s tools/validator -v
```

The default root comes from the script location. Use
`--root /path/to/LastTour` to validate another tree containing `game/data/`
against this toolkit's schemas. Run Python with `-BS` to disable bytecode
writes and site packages.

## Reading the report

The CLI exits with **0** on success, **1** for validation errors, and **2**
for incorrect CLI arguments. With `--json` it prints one object to stdout.
For example, setting the first demo enemy to an undefined ID gives this report.

```json
{
  "ok": false,
  "files": 25,
  "errors": [
    {
      "file": "game/data/night_td/waves/night_wave_demo.json",
      "path": "/waves/0/entries/0/enemy",
      "code": "reference",
      "message": "unknown enemy 'ghost'"
    }
  ]
}
```

`files` counts discovered files. Errors sort by repository-relative filename,
JSON Pointer, code, and message. Array indices start at zero. An empty pointer
means the whole file. Codes are `missing`, `unknown`, `io`, `parse`, `schema`,
`resource`, `reference`, and `domain`. Fix parse and schema errors first.
Malformed documents are omitted from the cross-file checks so a broken
definition table does not generate a long list of misleading missing IDs.

## Coverage and sources

The [Draft 2020-12 schemas](../../schemas/) describe the current authoring
format. Each field has a description or references a local definition.
`required` lists mandatory fields. Other declared fields are optional.
Records reject extra fields. ID maps constrain both the keys and values.
The following paths are relative to `game/data/` and `game/scripts/`.

| Data | Schema basename | Main readers and consumers |
| --- | --- | --- |
| `run_config.json` | `run_config` | `autoload/game_manager.gd`, `menu/squad_select.gd` |
| `survival_config.json` | `survival_config` | `items/player_survival.gd` |
| `item_defs.json` | `item_defs` | `items/item_defs.gd` |
| `armory_sites.json` | `armory_sites` | `armory_site_data.gd`, `world_map_data.gd` |
| `stories.json` | `stories` | `autoload/story_data.gd`, `story/story_controller.gd`, `menu/run_bootstrap.gd` |
| `journal_encounters.json` | `journal_encounters` | `autoload/journal_data.gd` |
| `dialogues/*.json` | `dialogue` | `story/npc_dialogue_runner.gd`, `story/story_controller.gd` |
| `night_td/tower_defs.json`, `night_td/enemy_defs.json` | `tower_defs`, `enemy_defs` | `night_td/night_td_defs.gd`, `night_td/night_td_controller.gd` |
| `night_td/energy.json` | `energy` | `night_td/night_td_energy.gd`, `night_td/night_td_controller.gd` |
| `night_td/tower_upgrades.json` | `tower_upgrades` | `night_td/night_td_upgrades.gd` |
| `night_td/blueprint_catalog.json`, `night_td/blueprint_catalog_draft.json` | `blueprint_catalog` | `night_td/blueprint_catalog.gd` reads the live catalog |
| `night_td/waves/*.json` | `wave` | `night_td/night_td_wave_design.gd`, `night_td/night_td_wave_scheduler.gd`, `night_td/night_td_controller.gd`, `main.gd`, `tutorial/tutorial_day.gd` |

All 25 shipped JSON files are in scope, including the review draft and
`night_wave_final_terminal.json` even though the scripts do not directly load
those two files. The fixed tables and six shipped wave plans are required.
Story paths determine required dialogues. New dialogue and wave files are
discovered automatically. Other unrecognized files under `game/data/` fail
validation. Editor settings, scenes, imported assets, export presets, and
runtime `user://` saves are outside the data inventory.

## Authoring rules

Godot supplies defaults and clamps some invalid values. This validator flags
missing core fields and out-of-range input before those fallbacks take effect.
It targets the shipped JSON layouts. Old save aliases and unused legacy
story or unlock formats are outside the schemas.

- **Numbers and text.** Use UTF-8 JSON with unique object keys and finite
  numbers. Booleans cannot stand in for counts. Integral numbers such as
  `2.0` are integers under JSON Schema. Count fields use an upper limit of
  `2^53 − 1` for exact representation in Godot unless a smaller cap is given.
  Bounds are inclusive except for `exclusiveMinimum` and `exclusiveMaximum`.
  A missing bound means no additional limit on that side. Named colors are
  excluded in favor of the shipped `#RRGGBB` format.
- **Resources.** Strings beginning with `res://` must resolve to files under
  `game/`. Absolute components, traversal, and symlink escapes fail. The
  current path field, `dialogue_path`, points directly into `data/dialogues/`.
  Each graph must identify the story that points to it.
- **Economy.** Item references include loot, recipes' material maps, loadouts,
  quest pickups, rewards, upgrades, and dialogue actions. The live catalog
  supplies generated `blueprint:<id>` items. `blueprint:armory` is a generic
  roll. Armory layer ranges must be ordered and fit the site list. Each
  site supplies one or two base pickups before squad scaling.
- **Story.** Truth lists resolve to stories and journal entries. Journal NPC
  IDs match canonical story NPCs. A dialogue can use a local label such as
  `S-09`. Quest counts must match distinct indoor positions, with
  `0 ≤ x < 392` and `0 ≤ y < 280` pixels. Quest graphs need the controller's
  `quest_remind` and `return_start` entry points. Empty line `next` ends a
  session. Options, conditions, item aliases, reward buckets and variable-based
  journal branches must resolve. Silent system lines may have empty text.
- **Defense.** HP, speeds, and attack intervals for repeating damage towers
  must be positive. Passive towers may use zero intervals. Reactor charge
  cannot exceed capacity. A wave entry may omit speed or delay. The scheduler
  enforces a 0.05 second minimum interval. Optional route metadata uses the
  field's 28 by 18 grid and the plan's five-second standby limit. The current
  scheduler uses spawn sides and ignores route and day-scaling metadata.
- **Blueprints.** Each catalog has its own unique roster and blueprint IDs.
  Starter flags must agree with the starter list. Buff targets resolve to
  roster members, supported global groups, or the reactor. Reactor effects
  must match the power category. Reference stats in the draft can differ
  from live balancing values.

These are static checks. They do not simulate play, prove every dialogue
outcome is reachable, or check whether Godot can import an asset.

## Extending the toolkit

Add a schema in `schemas/` and register its file or family in
[validate_data.py](validate_data.py). The offline [schema evaluator](schema.py)
implements only the keywords used here and local `#/$defs/...` references.
Extend it and its coverage test together when adding constraints. Put
cross-file and conditional checks in [rules.py](rules.py). Add a passing
fixture and a failing mutation in [test_validator.py](test_validator.py).
The suite checks literal Godot JSON loader paths, both CLI modes, exit codes,
and stable error ordering across Python hash seeds.

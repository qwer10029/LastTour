"""Regression fixtures are isolated copies of the game's small JSON data tree."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import validate_data as validator
else:
    import validate_data as validator

DEMO = "night_td/waves/night_wave_demo.json"
SENTINEL = "dialogues/sentinel_s09.json"
CATALOG = "night_td/blueprint_catalog.json"


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "game/data"
        shutil.copytree(validator.ROOT / "game/data", self.data)

    def write(self, name, value):
        (self.data / name).write_text(json.dumps(value), encoding="utf-8")

    def change(self, name, path, value):
        doc = validator.read_json(self.data / name)
        parent = doc
        keys = path.strip("/").split("/")
        for key in keys[:-1]:
            parent = parent[int(key)] if isinstance(parent, list) else parent[key]
        key = int(keys[-1]) if isinstance(parent, list) else keys[-1]
        if value is DELETE:
            del parent[key]
        else:
            parent[key] = value
        self.write(name, doc)

    def assertIssue(self, name, path, code):
        result = validator.validate(self.root)
        self.assertFalse(result["ok"])
        self.assertIn(("game/data/" + name, path, code),
                      [(e["file"], e["path"], e["code"]) for e in result["errors"]])

    def cli(self, *flags, seed="1"):
        return subprocess.run(
            [sys.executable, "-BS", validator.__file__, "--root", str(self.root), *flags],
            env=dict(os.environ, PYTHONHASHSEED=seed), cwd=self.root,
            capture_output=True, text=True, check=False,
        )

    def test_project_and_cli_pass_without_site_packages(self):
        run = self.cli("--json")
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        count = len(list(self.data.rglob("*.json")))
        self.assertEqual(json.loads(run.stdout), {"ok": True, "errors": [], "files": count})
        self.assertEqual(self.cli().returncode, 0)

    def test_valid_extra_plan_and_generated_item(self):
        self.write("night_td/waves/extra.json", {
            "name": "Extra", "spawn_points": {"east_gate": ["A1", "R28"]},
            "routes": {"lane": {"waypoints": [{"cell": "B3", "standby": 5}]}},
            "waves": [{"id": 1, "entries": [{
                "enemy": "drone", "count": 1, "spawn_interval": 0.05,
                "route_id": "lane", "spawn_point": "east_gate",
            }]}],
        })
        self.change("armory_sites.json", "/blueprint_roll_pool/0", "blueprint:bp_global_hp_120")
        self.change("run_config.json", "/starting_items/squad_overrides", {"logistics": {"parts": 0}})
        self.assertEqual(validator.validate(self.root)["errors"], [])

    def test_cli_failure_determinism_and_pointer_escaping(self):
        self.change("survival_config.json", "/stamina_max", -1)
        self.write("night_td/energy.json", {"oops~/x": None})
        first = self.cli("--json")
        self.assertEqual(first.returncode, 1)
        self.assertEqual(first.stderr, "")
        self.assertEqual(first.stdout, self.cli("--json", seed="777").stdout)
        result = json.loads(first.stdout)
        self.assertFalse(result["ok"])
        self.assertIn("/oops~0~1x", [e["path"] for e in result["errors"]])
        plain = self.cli()
        self.assertEqual(plain.returncode, 1)
        self.assertIn("game/data/survival_config.json#/stamina_max", plain.stdout)

    def test_invalid_input_is_reported(self):
        for raw in (b'{"x":', b'{"x":1,"x":2}', b'{"x":NaN}', b'1e999', b'\xff'):
            with self.subTest(raw=raw):
                (self.data / DEMO).write_bytes(raw)
                self.assertIssue(DEMO, "", "parse")

    def test_missing_and_unrecognized_files(self):
        (self.data / DEMO).unlink()
        self.write("new.json", {})
        self.assertIssue(DEMO, "", "missing")
        self.assertIssue("new.json", "", "unknown")

    def test_missing_dialogue_resource(self):
        (self.data / SENTINEL).unlink()
        self.assertIssue("stories.json", "/stories/0/dialogue_path", "resource")

    def test_resource_paths_in_variable_values(self):
        path = "/nodes/give_two/actions/set_variable/icon"
        self.change(SENTINEL, path, "res://assets/icon.png")
        self.assertIssue(SENTINEL, path, "resource")
        assets = self.root / "game/assets"
        assets.mkdir()
        (assets / "icon.png").touch()
        self.assertTrue(validator.validate(self.root)["ok"])
        self.change(SENTINEL, path, "res://assets/../assets/icon.png")
        self.assertIssue(SENTINEL, path, "resource")

    def test_schema_rejections(self):
        self.cases("schema", [
            ("survival_config.json", "/stamina_decay_per_sec", DELETE),
            ("survival_config.json", "/stamina_max", False),
            ("run_config.json", "/squads/scavenger/fuel_multiplier", "2"),
            ("item_defs.json", "/items/scrap/color", "#nope00"),
            ("item_defs.json", "/items/fuel/stack_max", 1.5),
            ("item_defs.json", "/craft_parts/scrap_cost", 0),
            ("item_defs.json", "/loot_by_building/default", []),
            ("armory_sites.json", "/sites/0/blueprint_count", 3),
            ("stories.json", "/stories/0/quest/interior_offsets/0/1", 280),
            ("stories.json", "/stories/0/dialogue_path", "res://data/dialogues/../stories.json"),
            ("stories.json", "/stories/2/spawn_layer", 4),
            ("journal_encounters.json", "/encounters/0/title", "  "),
            (SENTINEL, "/nodes/gate_choice/options", []),
            (SENTINEL, "/nodes/give_two/actions/count", -1),
            ("night_td/energy.json", "/reactor/capacity", 0),
            ("night_td/enemy_defs.json", "/enemies/drone/hp", -1),
            ("night_td/enemy_defs.json", "/enemies/armored/armor", 1.1),
            ("night_td/enemy_defs.json", "/enemies/thunder_leiting/summon_interval_sec", DELETE),
            ("night_td/tower_defs.json", "/towers/barrier/fire_interval", -1),
            ("night_td/tower_defs.json", "/towers/jammer/power_curve/typo", 1),
            ("night_td/tower_upgrades.json", "/upgrades/auto_turret_auth/deltas", {}),
            (CATALOG, "/roll_pool_suggestion/weights/tower_buff", 0),
            ("night_td/blueprint_catalog_draft.json", "/blueprints/0/effects/hp_mult", -1),
            (DEMO, "/waves/0/entries", []),
            (DEMO, "/waves/0/entries/0/count", True),
            (DEMO, "/waves/0/entries/0/spawn_side", "up"),
            (DEMO, "/waves/0/entries/0/spawn_interval", 0.01),
        ])

    def test_lookup_failures(self):
        self.cases("reference", [
            ("run_config.json", "/starting_items/default/unknown", 1),
            ("run_config.json", "/starting_items/squad_overrides/bad", {"parts": 2}),
            ("armory_sites.json", "/sites/0/extra_loot", ["missing"], "/sites/0/extra_loot/0"),
            ("item_defs.json", "/loot_fallback_item", "missing"),
            ("item_defs.json", "/loot_by_building/garage/0", "missing"),
            ("stories.json", "/stories/0/quest/collect_item_id", "missing"),
            ("stories.json", "/stories/0/reward_loot/parts/pickups/0/item_id", "missing"),
            ("stories.json", "/required_for_truth/0", "missing"),
            ("journal_encounters.json", "/required_stories_for_truth/1", "missing"),
            ("journal_encounters.json", "/encounters/0/npc_id", "missing"),
            (SENTINEL, "/start_node", "missing"),
            (SENTINEL, "/nodes/gate_01/next", "missing"),
            (SENTINEL, "/nodes/return_start/options/0/next", "missing"),
            (SENTINEL, "/nodes/return_start/options/0/condition_check/has_item", "missing"),
            (SENTINEL, "/nodes/reward_parts/actions/spawn_reward_loot", "missing"),
            (SENTINEL, "/nodes/reward_parts/actions/unlock_journal_entry", "missing"),
            (SENTINEL, "/nodes/give_two/actions/remove_item", "missing"),
            (SENTINEL, "/item_aliases/battery", "missing"),
            (SENTINEL, "/journal_map/END_PARTS/1", "missing"),
            ("dialogues/thunder_leiting.json", "/nodes/recognition_branch/condition/if_true", "missing"),
            (DEMO, "/waves/0/entries/0/enemy", "missing"),
            (DEMO, "/waves/0/entries/0/route_id", "missing"),
            ("night_td/enemy_defs.json", "/enemies/thunder_leiting/summon_enemy", "missing"),
            ("night_td/tower_defs.json", "/towers/jammer/build_cost/bad", 1),
            ("night_td/tower_upgrades.json", "/upgrades/bad",
             {"name": "x", "effect_text": "x", "deltas": {"range_mult": 1}}),
            (CATALOG, "/starter_unlocked_towers/0", "missing"),
            (CATALOG, "/blueprints/8/target", "missing"),
        ])

    def test_relational_constraints(self):
        self.cases("domain", [
            ("armory_sites.json", "/layer_count_range/1", [2, 1]),
            ("stories.json", "/stories/0/quest/collect_count", 3, "/stories/0/quest/interior_offsets"),
            ("stories.json", "/stories/1/story_id", "sentinel_s09"),
            (SENTINEL, "/journal_map/END_PARTS/1", DELETE, "/journal_map/END_PARTS"),
            (SENTINEL, "/story_id", "furnace_qc"),
            ("night_td/energy.json", "/reactor/starting", 61),
            ("night_td/tower_defs.json", "/towers/jammer/fire_interval", 0),
            (CATALOG, "/blueprints/1/id", "bp_global_damage_125"),
            (DEMO, "/waves/1/id", 1),
        ])

    def cases(self, code, cases):
        for name, path, value, *expected in cases:
            with self.subTest(name=name, path=path):
                try:
                    self.change(name, path, value)
                    self.assertIssue(name, expected[0] if expected else path, code)
                finally:
                    shutil.copyfile(validator.ROOT / "game/data" / name, self.data / name)


class CoverageTests(unittest.TestCase):
    def test_literal_loader_targets_are_required(self):
        game = validator.ROOT / "game"
        paths = set()
        for script in (game / "scripts").rglob("*.gd"):
            paths.update(re.findall(r'"res://data/([a-zA-Z0-9_/-]+[.]json)"',
                                    script.read_text(encoding="utf-8")))
        self.assertIn("stories.json", paths)
        self.assertEqual(paths - validator.FIXED - validator.WAVES, set())

    def test_offline_schema_keyword_coverage(self):
        # New schema constraints must also work on machines without jsonschema.
        supported = {
            "$schema", "$defs", "$ref", "title", "description", "type", "enum", "pattern",
            "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "anyOf", "oneOf",
            "required", "properties", "dependentRequired", "additionalProperties", "propertyNames",
            "minProperties", "maxProperties", "minItems", "maxItems", "uniqueItems", "items",
            "prefixItems",
        }

        def inspect(node):
            self.assertEqual(node.keys() - supported, set())
            for key in ("properties", "$defs"):
                for sub in node.get(key, {}).values():
                    inspect(sub)
            for key in ("anyOf", "oneOf", "prefixItems"):
                for sub in node.get(key, []):
                    inspect(sub)
            for key in ("additionalProperties", "items", "propertyNames"):
                if isinstance(node.get(key), dict):
                    inspect(node[key])

        for schema in validator.SCHEMAS.glob("*.schema.json"):
            with self.subTest(schema=schema.name):
                inspect(validator.read_json(schema))


DELETE = object()

if __name__ == "__main__":
    unittest.main()

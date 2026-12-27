"""Game-specific checks on structurally valid LastTour documents."""

import re


ITEMS = "item_defs.json"
STORIES = "stories.json"
JOURNAL = "journal_encounters.json"
CATALOG = "night_td/blueprint_catalog.json"
TOWERS = "night_td/tower_defs.json"
ENEMIES = "night_td/enemy_defs.json"


class Checks:
    """Report relative to one file. None means a prerequisite failed validation."""

    def __init__(self, name, report, items):
        self.name = name
        self.report = report
        self.items = items

    def require(self, condition, path, message):
        if not condition:
            self.report(self.name, path, "domain", message)

    def ref(self, path, value, keys, kind):
        if keys is not None and value not in keys:
            self.report(self.name, path, "reference", f"unknown {kind} {value!r}")

    def item(self, path, value):
        self.ref(path, value, self.items, "item")

    def index(self, doc, field, key):
        result = {}
        for i, row in enumerate(doc[field]):
            if key in row:
                value = row[key]
                self.require(value not in result, f"/{field}/{i}/{key}", f"duplicate {key} {value!r}")
                result[value] = row
        return result


def check(docs, report):
    definitions = docs.get(ITEMS, {}).get("items")
    items = set(definitions) if definitions else None
    if items is not None and CATALOG in docs:
        # ItemDefs.get_def resolves generated blueprint items via the live catalog.
        items.update("blueprint:" + b["id"] for b in docs[CATALOG]["blueprints"])
    towers = docs.get(TOWERS, {}).get("towers")
    enemies = docs.get(ENEMIES, {}).get("enemies")

    stories = encounters = None
    if STORIES in docs:
        c = Checks(STORIES, report, items)
        stories = c.index(docs[STORIES], "stories", "story_id")
        c.index(docs[STORIES], "stories", "district_tag")
        c.index(docs[STORIES], "stories", "npc_id")
        check_stories(c, docs[STORIES])
    if JOURNAL in docs:
        c = Checks(JOURNAL, report, items)
        encounters = c.index(docs[JOURNAL], "encounters", "encounter_id")
        if stories:
            npcs = {s["npc_id"] for s in stories.values()}
            for i, entry in enumerate(docs[JOURNAL]["encounters"]):
                c.ref(f"/encounters/{i}/npc_id", entry["npc_id"], npcs, "story NPC")

    for name, doc in docs.items():
        c = Checks(name, report, items)
        if name in (STORIES, JOURNAL):
            for i, key in enumerate(doc["required_stories_for_truth"]):
                c.ref(f"/required_stories_for_truth/{i}", key, stories, "story")
            for i, key in enumerate(doc["required_for_truth"]):
                c.ref(f"/required_for_truth/{i}", key, encounters, "encounter")
        elif name.startswith("dialogues/"):
            check_dialogue(c, doc, stories, encounters)
        elif name.startswith("night_td/waves/"):
            check_wave(c, doc, enemies)
        elif name.startswith("night_td/blueprint_catalog"):
            check_catalog(c, doc, towers)
        elif name == ITEMS:
            c.item("/loot_fallback_item", doc["loot_fallback_item"])
            for building, pool in doc["loot_by_building"].items():
                for i, key in enumerate(pool):
                    c.item(f"/loot_by_building/{building}/{i}", key)
            for key, item in definitions.items():
                if "restore_stamina" in item or "restore_fuel" in item:
                    c.require(item["usable"], f"/items/{key}/usable", "restorative item must be usable")
        elif name == "run_config.json":
            start = doc["starting_items"]
            for squad in start["squad_overrides"]:
                c.ref(f"/starting_items/squad_overrides/{squad}", squad, doc["squads"], "squad")
            for group in ("squad_overrides", "difficulty_adjustments"):
                for label, amounts in start[group].items():
                    for key in amounts:
                        c.item(f"/starting_items/{group}/{label}/{key}", key)
            for key in start["default"]:
                c.item(f"/starting_items/default/{key}", key)
        elif name == "armory_sites.json":
            check_armories(c, doc)
        elif name == "night_td/energy.json":
            reactor = doc["reactor"]
            c.require(reactor["starting"] <= reactor["capacity"], "/reactor/starting",
                      "starting energy exceeds capacity")
        elif name == "night_td/tower_upgrades.json":
            for key in doc["upgrades"]:
                c.ref(f"/upgrades/{key}", key, definitions, "upgrade item")
                if definitions and key in definitions:
                    c.require(definitions[key]["usable"], f"/upgrades/{key}", "upgrade item must be usable")
        elif name == TOWERS:
            check_towers(c, towers)
        elif name == ENEMIES:
            for key, enemy in enemies.items():
                if "summon_enemy" in enemy:
                    path = f"/enemies/{key}/summon_enemy"
                    c.ref(path, enemy["summon_enemy"], enemies, "enemy")
                    c.require(enemy["summon_enemy"] != key, path, "enemy cannot summon itself")


def check_armories(c, doc):
    sites = c.index(doc, "sites", "site_id")
    for layer, (low, high) in doc["layer_count_range"].items():
        c.require(low <= high <= len(sites), f"/layer_count_range/{layer}",
                  "expected minimum <= maximum <= number of sites")
    for i, key in enumerate(doc["blueprint_roll_pool"]):
        path = f"/blueprint_roll_pool/{i}"
        c.item(path, key)
        c.require(key.startswith("blueprint:"), path, "expected blueprint pickup")
    for i, site in enumerate(doc["sites"]):
        extra = site.get("extra_loot", [])
        c.require(1 <= site["blueprint_count"] + len(extra) <= 2, f"/sites/{i}",
                  "expected one or two base pickups including extra loot")
        for j, key in enumerate(extra):
            c.item(f"/sites/{i}/extra_loot/{j}", key)


def check_towers(c, towers):
    for key, tower in towers.items():
        path = f"/towers/{key}"
        for group in ("build_cost", "salvage"):
            for item in tower[group]:
                c.item(f"{path}/{group}/{item}", item)
        if tower["damage"] > 0 and not tower.get("one_shot"):
            c.require(tower["fire_interval"] > 0, path + "/fire_interval", "attack interval must be positive")
            c.require(tower["range"] > 0, path + "/range", "attacking tower needs range")
        if tower["is_hack_tower"]:
            c.require("hack_rate" in tower, path + "/hack_rate", "hacking tower needs hack_rate")
        if tower.get("applies_slow"):
            c.require(0 < tower.get("slow_factor", 0) < 1, path + "/slow_factor",
                      "area slow requires a factor strictly between zero and one")


def check_wave(c, doc, enemies):
    ids = c.index(doc, "waves", "id")
    for i, wave in enumerate(doc["waves"]):
        for j, entry in enumerate(wave["entries"]):
            path = f"/waves/{i}/entries/{j}"
            c.ref(path + "/enemy", entry["enemy"], enemies, "enemy")
            if "wave_id" in entry:
                c.ref(path + "/wave_id", entry["wave_id"], ids, "wave")
            if "route_id" in entry:
                c.ref(path + "/route_id", entry["route_id"], doc.get("routes", {}), "route")
            point = entry.get("spawn_point")
            if point and not re.fullmatch(r"[A-R]([1-9]|1[0-9]|2[0-8])", point):
                c.ref(path + "/spawn_point", point, doc.get("spawn_points", {}), "spawn point")


def check_catalog(c, doc, towers):
    roster = c.index(doc, "tower_roster", "id")
    c.index(doc, "blueprints", "id")
    for i, key in enumerate(doc["starter_unlocked_towers"]):
        c.ref(f"/starter_unlocked_towers/{i}", key, roster, "roster tower")
    for i, tower in enumerate(doc["tower_roster"]):
        key = tower["id"]
        c.ref(f"/tower_roster/{i}/id", key, towers, "tower")
        c.require(tower["starter"] == (key in doc["starter_unlocked_towers"]),
                  f"/tower_roster/{i}/starter", "starter flag disagrees with initial tower list")
    for i, bp in enumerate(doc["blueprints"]):
        path = f"/blueprints/{i}"
        target, category = bp["target"], bp["category"]
        if category == "tower_buff":
            c.ref(path + "/target", target, roster, "tower")
        elif category == "global_buff":
            scopes = (doc["target_scopes"].keys() - {"single_tower"}) | {"reactor"}
            c.ref(path + "/target", target, scopes, "global scope")
        else:
            c.require(target == "reactor", path + "/target", "power upgrades must target reactor")
        if category.startswith("power_"):
            expected = {
                "power_capacity": {"capacity"},
                "power_generation": {"production"},
                "power_bundle": {"capacity", "production"},
            }
            actual = {stat.split("_")[1] for stat in bp["effects"] if stat.startswith("reactor_")}
            c.require(actual == expected[category], path + "/effects",
                      f"reactor stats disagree with category {category!r}")
        for key in bp["effects"]:
            c.require(key.startswith("reactor_") == (target == "reactor"), path + "/effects/" + key,
                      "effect does not apply to this target")


def check_stories(c, doc):
    for i, story in enumerate(doc["stories"]):
        path = f"/stories/{i}"
        if story.get("lock_exit_until_resolved"):
            c.require(story.get("interior_encounter"), path + "/lock_exit_until_resolved",
                      "exit locking requires an interior encounter")
        if "quest" in story:
            quest = story["quest"]
            c.item(path + "/quest/collect_item_id", quest["collect_item_id"])
            c.require(quest["collect_count"] == len(quest["interior_offsets"]),
                      path + "/quest/interior_offsets", "expected one position per required pickup")
            if quest.get("interact_to_collect"):
                for key in ("pickup_prop", "interact_hint"):
                    c.require(key in quest, path + "/quest/" + key, "required for interaction")
        for j, pickup in enumerate(story.get("interior_ambient_loot", [])):
            c.item(f"{path}/interior_ambient_loot/{j}/item_id", pickup["item_id"])
        for key, bucket in story.get("reward_loot", {}).items():
            for j, pickup in enumerate(bucket["pickups"]):
                c.item(f"{path}/reward_loot/{key}/pickups/{j}/item_id", pickup["item_id"])


def check_dialogue(c, doc, stories, encounters):
    c.ref("/story_id", doc["story_id"], stories, "story")
    story = (stories or {}).get(doc["story_id"])
    nodes = doc["nodes"]
    aliases = doc.get("item_aliases", {})
    mappings = doc.get("journal_map", {})
    c.ref("/start_node", doc["start_node"], nodes, "node")
    if story:
        c.require(story["dialogue_path"] == "res://data/" + c.name, "/story_id",
                  "story points to a different dialogue file")
        if "quest" in story:
            for key in ("quest_remind", "return_start"):
                c.ref("/nodes", key, nodes, "quest entry node")
    for key, value in aliases.items():
        c.item("/item_aliases/" + key, value)

    def encounter(path, value):
        c.ref(path, value, encounters, "encounter")
        if story and encounters and value in encounters:
            c.require(encounters[value]["npc_id"] == story["npc_id"], path,
                      f"encounter {value!r} belongs to a different NPC")

    variables = {}
    for key, node in nodes.items():
        path = "/nodes/" + key
        if node.get("next"):
            c.ref(path + "/next", node["next"], nodes, "node")
        if "options" in node:
            c.require("next" not in node, path, "choose either options or next")
        for i, opt in enumerate(node.get("options", [])):
            option = f"{path}/options/{i}"
            c.ref(option + "/next", opt["next"], nodes, "node")
            if "condition_check" in opt:
                item = opt["condition_check"]["has_item"]
                c.item(option + "/condition_check/has_item", aliases.get(item, item))
        if "condition" in node:
            cond = node["condition"]
            for branch in ("if_true", "if_false"):
                c.ref(path + "/condition/" + branch, cond[branch], nodes, "node")
            if "has_item" in cond:
                item = cond["has_item"]
                c.item(path + "/condition/has_item", aliases.get(item, item))

        action = node.get("actions", {})
        path += "/actions"
        for field in ("give_item", "remove_item"):
            if field in action:
                item = action[field]
                c.item(path + "/" + field, aliases.get(item, item))
        if "count" in action:
            c.require("give_item" in action or "remove_item" in action, path + "/count",
                      "item count needs a grant or removal")
        if story and "spawn_reward_loot" in action:
            c.ref(path + "/spawn_reward_loot", action["spawn_reward_loot"],
                  story.get("reward_loot", {}), "story reward bucket")
        if story and (action.get("open_gate") or "trigger_quest" in action):
            c.require("quest" in story, path, "quest action requires a story quest")
        entry = action.get("unlock_journal_entry")
        if entry and entry not in mappings:
            encounter(path + "/unlock_journal_entry", entry)
        for variable, value in action.get("set_variable", {}).items():
            # NpcDialogueRunner converts JSON numbers to integer strings.
            token = str(int(value)) if type(value) in (int, float) else str(value)
            if isinstance(value, bool):
                token = token.lower()
            variables.setdefault(variable, set()).add(token)

    for alias, mapping in mappings.items():
        path = "/journal_map/" + alias
        variable = mapping["variable"]
        c.ref(path + "/variable", variable, variables, "dialogue variable")
        for token in variables.get(variable, ()):
            c.require(token in mapping, path, f"missing branch for {variable}={token}")
        for token, value in mapping.items():
            if token != "variable":
                encounter(path + "/" + token, value)

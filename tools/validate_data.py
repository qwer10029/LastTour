"""Validate game/data without importing Godot or installing dependencies."""

import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "game" / "data"


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def invalid_number(value):
    raise ValueError(f"invalid JSON number {value}")


def load_data(root):
    files = {}
    for path in sorted(root.rglob("*.json")):
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"),
                object_pairs_hook=unique_keys,
                parse_constant=invalid_number,
            )
            if not isinstance(data, dict) or not data:
                raise ValueError("expected a non-empty JSON object")
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        files["res://data/" + path.relative_to(root).as_posix()] = data
    if not files:
        raise ValueError(f"{root}: no JSON files found")
    return files


def check_stories(data, files):
    stories = data.get("stories")
    if not isinstance(stories, list) or not stories:
        raise ValueError("expected a non-empty stories array")
    seen = set()
    for story in stories:
        story_id = story["story_id"]
        if not story_id or story_id in seen:
            raise ValueError(f"empty or duplicate story_id {story_id!r}")
        seen.add(story_id)
        path = story["dialogue_path"]
        if path not in files:
            raise ValueError(f"{story_id}: missing dialogue {path!r}")
        if files[path]["story_id"] != story_id:
            raise ValueError(f"dialogue mismatch for {story_id!r} in {path}")


def check_dialogue(data):
    nodes = data["nodes"]
    if not isinstance(nodes, dict) or data["start_node"] not in nodes:
        raise ValueError(f"unknown start_node {data['start_node']!r}")
    for name, node in nodes.items():
        for link in [node, *node.get("options", [])]:
            target = link.get("next", "")
            if target != "" and target not in nodes:
                raise ValueError(f"node {name!r}: unknown next node {target!r}")


def check_waves(data, enemies):
    if not isinstance(data["waves"], list) or not data["waves"]:
        raise ValueError("expected a non-empty waves array")
    for wave in data["waves"]:
        if not isinstance(wave["entries"], list) or not wave["entries"]:
            raise ValueError(f"wave {wave['id']}: expected a non-empty entries array")
        for entry in wave["entries"]:
            if entry["enemy"] not in enemies:
                raise ValueError(f"wave {wave['id']}: unknown enemy {entry['enemy']!r}")
            if type(entry["count"]) is not int or entry["count"] <= 0:
                raise ValueError(f"wave {wave['id']}: count must be a positive integer")


def validate(files):
    enemies = files["res://data/night_td/enemy_defs.json"].get("enemies")
    if not isinstance(enemies, dict) or not enemies:
        raise ValueError("enemy_defs.json: expected a non-empty enemies object")
    if "res://data/stories.json" not in files:
        raise ValueError("missing stories.json")
    if not any(path.startswith("res://data/night_td/waves/") for path in files):
        raise ValueError("no wave plans found")
    for path, data in files.items():
        try:
            if path == "res://data/stories.json":
                check_stories(data, files)
            elif path.startswith("res://data/dialogues/"):
                check_dialogue(data)
            elif path.startswith("res://data/night_td/waves/"):
                check_waves(data, enemies)
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            raise ValueError(f"{path}: {error}") from error


if __name__ == "__main__":
    try:
        files = load_data(DATA)
        validate(files)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Data validation failed: {error}") from error
    print(f"Validated {len(files)} JSON files in game/data")

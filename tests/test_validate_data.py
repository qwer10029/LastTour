import pytest

from tools.validate_data import DATA, check_dialogue, check_stories, check_waves, load_data


def test_starting_items_and_towers_are_defined():
    files = load_data(DATA)
    items = files["res://data/item_defs.json"]["items"]
    starting_items = files["res://data/run_config.json"]["starting_items"]["default"]
    assert starting_items.keys() <= items.keys()

    towers = files["res://data/night_td/tower_defs.json"]["towers"]
    catalog = files["res://data/night_td/blueprint_catalog.json"]
    assert set(catalog["starter_unlocked_towers"]) <= towers.keys()


@pytest.mark.parametrize("text", ['{"id":', '{"id":1,"id":2}', '{"hp":NaN}', '[]'])
def test_invalid_json_reports_filename(tmp_path, text):
    (tmp_path / "bad.json").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="bad.json"):
        load_data(tmp_path)


def test_dialogue_allows_empty_next_at_end():
    check_dialogue({"start_node": "end", "nodes": {"end": {"next": ""}}})


@pytest.mark.parametrize("node", [{"next": "missing"}, {"options": [{"next": "missing"}]}])
def test_broken_dialogue_link(node):
    with pytest.raises(ValueError, match="missing"):
        check_dialogue({"start_node": "intro", "nodes": {"intro": node}})


@pytest.mark.parametrize("files", [{}, {"res://data/dialogues/example.json": {"story_id": "b"}}])
def test_broken_story_reference(files):
    path = "res://data/dialogues/example.json"
    with pytest.raises(ValueError, match="dialogue"):
        check_stories({"stories": [{"story_id": "a", "dialogue_path": path}]}, files)


@pytest.mark.parametrize("enemy, count", [("missing", 1), ("drone", 0), ("drone", True)])
def test_invalid_wave_entry(enemy, count):
    wave = {"id": 3, "entries": [{"enemy": enemy, "count": count}]}
    with pytest.raises(ValueError, match="wave 3"):
        check_waves({"waves": [wave]}, {"drone": {}})

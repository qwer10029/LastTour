import tempfile
import unittest
from pathlib import Path

from lasttour_mcp.scene import inspect_scene_tree, parse_scene

SCENE = """[gd_scene load_steps=3 format=3]
[ext_resource id="1_a" type="Script" path="res://scripts/a b.gd"]
[ext_resource type="PackedScene" path="res://panel.tscn" id="2_b"]
[node name="Root" type="Node"]
script = ExtResource("1_a")
[node name="Panel" parent="." instance=ExtResource("2_b")]
visible = false
[node name="Title" parent="Panel" type="Label" groups=["one", "two"]]
text = "终末; [node] = title" ; ignored comment
theme_override_constants/spacing = 4
metadata/config = {
"offset": Vector2(1, 2),
"values": [true, false]
}
[connection signal="pressed" from="Panel" to="." method="go"]
"""


class SceneTests(unittest.TestCase):
    def test_hierarchy_and_expressions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.tscn"
            path.write_text(SCENE, encoding="utf-8")
            root, panel, title = inspect_scene_tree(path).nodes
        self.assertEqual((root.path, root.parent, root.script), (".", None, "res://scripts/a b.gd"))
        self.assertEqual((panel.parent, panel.instance), (".", "res://panel.tscn"))
        self.assertEqual(panel.properties["visible"], "false")
        self.assertEqual((title.path, title.parent, title.type), ("Panel/Title", "Panel", "Label"))
        self.assertEqual(title.properties["text"], '"终末; [node] = title"')
        self.assertEqual(title.properties["theme_override_constants/spacing"], "4")
        self.assertIn('"offset": Vector2(1, 2)', title.properties["metadata/config"])

    def test_resource_with_subresource_and_numeric_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.tres"
            path.write_text("""[gd_resource type="Resource" format=2]
[ext_resource path="res://enemy.gd" type="Script" id=1]
[sub_resource type="Curve" id=2]
max_value = 15.0
[resource]
script = ExtResource( 1 )
curve = SubResource( 2 )
""", encoding="utf-8")
            tree = inspect_scene_tree(path)
        self.assertEqual(tree.nodes, [])
        self.assertEqual(tree.resource.type, "Resource")
        self.assertEqual(tree.resource.script, "res://enemy.gd")
        self.assertEqual(tree.resource.properties["curve"], "SubResource( 2 )")
        self.assertEqual(tree.sub_resources["2"].properties, {"max_value": "15.0"})

    def test_malformed_input(self):
        for text in ["", "[node name=Root]", SCENE + 'text = "unfinished', SCENE + "values = [1"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_scene(text)

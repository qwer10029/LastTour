"""Read local declarations in Godot text scenes and resources without executing them."""

import json
import re
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, Field


class Resource(BaseModel):
    type: str | None = None
    script: str | None = None
    properties: dict[str, str] = Field(default_factory=dict)


class Node(Resource):
    name: str
    path: str
    parent: str | None
    instance: str | None = None


class SceneTree(BaseModel):
    nodes: list[Node] = Field(default_factory=list)
    external_resources: dict[str, str] = Field(default_factory=dict)
    sub_resources: dict[str, Resource] = Field(default_factory=dict)
    resource: Resource | None = None


def _records(text: str) -> Iterator[str]:
    """Split on newlines outside strings and balanced Variant expressions."""
    buf = []
    closing = []
    pairs = {"[": "]", "(": ")", "{": "}"}
    quoted = escaped = comment = False
    for char in text + "\n":
        if comment and char != "\n":
            continue
        comment = False
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
        elif char == ";":
            comment = True
            continue
        elif char == '"':
            quoted = True
        elif char in pairs:
            closing.append(pairs[char])
        elif char in "])}":
            if not closing or closing.pop() != char:
                raise ValueError("Unmatched closing delimiter")
        elif char == "\n" and not closing:
            record = "".join(buf).strip()
            if record:
                yield record
            buf.clear()
            continue
        buf.append(char)
    if quoted or closing:
        raise ValueError("Unterminated string or expression")


_ATTRIBUTE = re.compile(r'(\w+)\s*=\s*("(?:\\.|[^"\\])*"|\w+\s*\([^)]*\)|\S+)')
_EXTERNAL = re.compile(r'ExtResource\s*\(\s*(?:"([^"]+)"|(\d+))\s*\)')


_REQUIRED = {"ext_resource": ("id", "path"), "sub_resource": ("id",), "node": ("name",)}


def _resolve(value: str, external: dict[str, str]) -> str:
    match = _EXTERNAL.fullmatch(value)
    if match:
        return external.get(match[1] or match[2], value)
    return value


def parse_scene(text: str) -> SceneTree:
    """Parse one file, preserving property expressions verbatim and root-relative paths."""
    tree = SceneTree()
    current = None
    kind = resource_type = None
    for record in _records(text):
        if record.startswith("["):
            current = None
            header = record[1:-1].strip()
            if not header:
                raise ValueError("Empty section header")
            section = header.split(maxsplit=1)[0]
            attrs = {
                key: json.loads(value) if value.startswith('"') else value
                for key, value in _ATTRIBUTE.findall(header)
            }
            for key in _REQUIRED.get(section, ()):
                if key not in attrs:
                    raise ValueError(f"Missing {key} in {section} header")
            if kind is None:
                if section not in ("gd_scene", "gd_resource"):
                    raise ValueError("Expected a Godot scene or resource header")
                kind = section
                resource_type = attrs.get("type")
            elif section == "ext_resource":
                tree.external_resources[attrs["id"]] = attrs["path"]
            elif section == "sub_resource":
                current = Resource(type=attrs.get("type"))
                tree.sub_resources[attrs["id"]] = current
            elif section == "resource":
                current = tree.resource = Resource(type=resource_type)
            elif section == "node":
                name, parent = attrs["name"], attrs.get("parent")
                path = "." if parent is None else (PurePosixPath(parent) / name).as_posix()
                current = Node(
                    name=name, type=attrs.get("type"), path=path, parent=parent,
                    instance=_resolve(attrs["instance"], tree.external_resources)
                    if "instance" in attrs else None,
                )
                tree.nodes.append(current)
        elif current is not None:
            key, sep, value = record.partition("=")
            if not sep or not value.strip():
                raise ValueError(f"Invalid property: {record[:80]}")
            key, value = key.strip(), value.strip()
            current.properties[key] = value
            if key == "script" and value != "null":
                current.script = _resolve(value, tree.external_resources)
    if not (tree.nodes or tree.resource):
        raise ValueError("Missing node or resource section")
    return tree


def inspect_scene_tree(path: Path) -> SceneTree:
    """Read a UTF-8 .tscn or .tres without loading external resources."""
    if path.suffix.lower() not in {".tscn", ".tres"}:
        raise ValueError("Expected a .tscn or .tres file")
    return parse_scene(path.read_text(encoding="utf-8-sig"))
